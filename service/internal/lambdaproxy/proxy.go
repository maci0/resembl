// Package lambdaproxy adapts API Gateway HTTP API v2 events to an existing handler.
package lambdaproxy

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"sync"

	"github.com/aws/aws-lambda-go/events"
)

const (
	maxBody     = 8 << 20
	maxResponse = 4 << 20

	// maxEncodedBody is base64.StdEncoding.EncodedLen(maxBody), written
	// as its defining expression ((n+2)/3*4 for n>0) so it tracks
	// maxBody. Computing it per invocation was repeat work for a pair
	// of constants; a body longer than this cannot decode within
	// maxBody.
	maxEncodedBody = (maxBody + 2) / 3 * 4
)

// Pre-marshalled error envelopes: the three messages are fixed, so
// re-marshalling (and re-base64-encoding) them on every rejected
// request is pure repeat work on the per-invocation path. The HEAD
// Content-Length strings are strconv.Itoa(len(body)) computed once
// here at init from the bodies themselves, never hand-written
// literals: a hand-copied "23" beside a body keeps passing review
// after the envelope text changes and then silently sends a HEAD
// Content-Length that does not match the body it names.
var (
	errBadRequestBody      = []byte(`{"error":"bad request"}`)
	errRequestTooLarge     = []byte(`{"error":"request too large"}`)
	errResponseTooLarge    = []byte(`{"error":"response too large"}`)
	errBadRequestB64       = base64.StdEncoding.EncodeToString(errBadRequestBody)
	errRequestTooLargeB64  = base64.StdEncoding.EncodeToString(errRequestTooLarge)
	errResponseTooLargeB64 = base64.StdEncoding.EncodeToString(errResponseTooLarge)

	contentLengthBadRequest       = strconv.Itoa(len(errBadRequestBody))
	contentLengthRequestTooLarge  = strconv.Itoa(len(errRequestTooLarge))
	contentLengthResponseTooLarge = strconv.Itoa(len(errResponseTooLarge))
)

// response records one handler invocation's reply. net/http handlers
// are called on one goroutine, but a handler may itself write from
// helper goroutines (e.g. fan-out writes drained before returning)
// and may probe optional interfaces (Flusher) concurrently with a
// write. mu serializes status/body writes so such a handler cannot
// tear the recorder under -race or lose the overflow flag; it is
// held only for the in-memory append, never across handler code
// (Handle calls ServeHTTP outside mu). Header() returns a guarded
// clone (live); the recorder-owned map (header) is the only map
// Handle reads, refreshed from the clone at every WriteHeader,
// Write and Flush while ServeHTTP runs (see mergeLiveLocked) —
// the points net/http sends headers — so headers set before those
// calls ship exactly as they did when the live map was handed out.
// Once the final status latches, the clone is dropped and never
// read again, and the seal takes no merge: a handler that retained
// the clone (or left a goroutine mutating it) past that point
// writes a map Handle no longer reads. That matters because
// handing out the recorder's own map raced Handle's post-ServeHTTP
// snapshot with unsynchronized map writes no lock of ours could
// serialize (go test -race: concurrent map iteration and
// mapassign), and a retained-clone orphan that never quiesces
// cannot be merged safely at seal at all. The one seal merge that
// remains — a handler that never latched a status, so its headers
// were never published — runs in the handler-contract window the
// merge-at-latch reads already run in (handler goroutines must
// synchronize their clone writes, as with httptest.ResponseRecorder);
// an orphan spinning on a retained clone through a never-latching
// handler breaches that contract and races the seal merge exactly
// as it races a concurrent handler's own merge. A post-seal
// Header() returns a throwaway.
// Concurrent mutation of the clone itself while ServeHTTP runs
// stays the handler's duty (as with httptest.ResponseRecorder):
// merges read it. Seal also refuses late Write/WriteHeader/Flush,
// so neither path can tear Handle's snapshot under -race nor grow
// the body the snapshot length names. Flush is a no-op beyond the
// merge and status latch (headers cannot be sent early in API
// Gateway), and Unwrap is deliberately absent: there is no
// underlying writer to flush.
type response struct {
	mu          sync.Mutex
	header      http.Header
	live        http.Header
	status      int
	body        bytes.Buffer
	overflow    bool
	wroteHeader bool
	interim     bool
	sealed      bool
}

// errResponseOverflow is the sentinel Write returns once a response
// body would pass maxResponse (and for a write to the sealed recorder
// after ServeHTTP returned). A fresh errors.New per refused write
// allocated on a path a handler may hit repeatedly (discard-and-retry
// loops), and only the verdict matters -- Handle answers
// errResponseTooLarge either way.
var errResponseOverflow = errors.New("response too large")

// Header returns the live header map, as net/http requires: handlers
// mutate it directly between WriteHeader calls, without going through
// Write. The returned map is a guarded clone (see response): the
// recorder's own map is never handed out, so no retained map can race
// Handle's snapshot. Writes to the clone publish into the recorder
// at each WriteHeader/Write/Flush while ServeHTTP runs; once the
// final status latches the clone is dropped, and a handler retaining
// it past ServeHTTP mutates a map Handle never reads again. Callers
// must still not retain it past ServeHTTP, and concurrent mutation
// of the clone by the handler's own goroutines is the handler's
// synchronization duty (httptest.ResponseRecorder has the same
// contract): publishes read it. After ServeHTTP returns, Handle
// seals the recorder and Header() returns a throwaway map, so a
// goroutine the handler forgot to join can neither tear the snapshot
// nor race it — through a fresh Header() call or through a map
// retained from before the seal.
func (r *response) Header() http.Header {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.sealed {
		return make(http.Header)
	}
	if r.live == nil {
		r.live = r.header.Clone()
	}
	return r.live
}

// mergeLiveLocked publishes the guarded clone Header() handed out
// into the recorder-owned map and drops the clone, so the next
// Header() clones fresh from published state. Caller holds mu and
// calls it only while ServeHTTP runs (WriteHeader/Write/Flush),
// plus once at seal for a handler that never latched (its headers
// were never published — see Handle): the merge reads the clone
// the handler may still hold, which is the handler's own
// synchronization duty while it runs (as with
// httptest.ResponseRecorder). Once the final status latches the
// clone is dropped here and never read again — Handle's seal takes
// no merge on that path — so a retained-clone orphan, however
// long it spins, can neither race nor leak into the snapshot; it
// writes a dropped map. Handle reads only r.header thereafter.
func (r *response) mergeLiveLocked() {
	if r.live == nil {
		return
	}
	for k, vs := range r.live {
		r.header[k] = append([]string(nil), vs...)
	}
	r.live = nil
}

// Flush implements http.Flusher as a no-op so a handler that probes
// `w.(http.Flusher)` and flushes (retry loops, streaming helpers)
// does not fall back to a type-assert failure path. It takes mu so
// it serializes with a concurrent Write: a flush racing a write
// must not be read as a torn status/body by a later reader. The
// status latch mirrors WriteHeader(200) semantics.
func (r *response) Flush() {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.sealed {
		return
	}
	// Merge the guarded clone first: headers set before a flush must
	// be in the recorder map when Handle snapshots, exactly as
	// writes to the live map were before the clone guarded it.
	r.mergeLiveLocked()
	// An interim 1xx does not finalize the response in net/http, so a
	// Flush after one must not latch the implicit 200 over the final
	// status the handler writes next. Flush with nothing written at
	// all still latches 200, mirroring a server's implicit headers.
	if !r.wroteHeader && !r.interim {
		r.wroteHeader = true
		r.status = http.StatusOK
	}
}

func (r *response) WriteHeader(status int) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.sealed {
		return
	}
	// Merge before the latch (and before the interim return below, so
	// headers set before an interim 1xx are not stranded in the clone
	// if the handler never flushes or writes again): the recorder map
	// is the only map Handle reads, and net/http sends headers with
	// the first final status, so a header set after WriteHeader must
	// not reach it — merging here and dropping the clone pins that.
	r.mergeLiveLocked()
	// Interim 1xx (100-199 except 101) does not latch a final status
	// in net/http: WriteHeader(103) then WriteHeader(201) answers
	// 201 there. 101 is terminal there, so it latches here and the
	// range guard in Handle refuses it (API Gateway cannot carry a
	// protocol switch).
	if status >= 100 && status <= 199 && status != http.StatusSwitchingProtocols {
		r.interim = true
		return
	}
	if !r.wroteHeader {
		r.wroteHeader = true
		r.status = status
	}
}
func (r *response) Write(p []byte) (int, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	// Sealed: ServeHTTP has returned and Handle holds (or held) the
	// snapshot, so a late orphan write must not grow the frozen body
	// whose length the snapshot already named. Refuse like overflow.
	if r.sealed {
		return 0, errResponseOverflow
	}
	// Merge before the implicit-200 latch and the overflow verdict:
	// headers set before the first body write ship with it in
	// net/http, and an overflowing write answers the envelope without
	// reading headers, so merging here loses nothing either way.
	r.mergeLiveLocked()
	if !r.wroteHeader {
		r.wroteHeader = true
		r.status = http.StatusOK
	}
	if len(p) > maxResponse-r.body.Len() {
		r.overflow = true
		return 0, errResponseOverflow
	}
	return r.body.Write(p)
}

// Handle preserves the handler's authorization and request cancellation. It never
// treats API Gateway identity claims as a grant and does not establish durable stop.
func Handle(ctx context.Context, h http.Handler, event events.APIGatewayV2HTTPRequest) (events.APIGatewayV2HTTPResponse, error) {
	isHead := event.RequestContext.HTTP.Method == http.MethodHead
	bad := func(code int) (events.APIGatewayV2HTTPResponse, error) {
		// Same JSON error envelope as the HTTP service's writeError, so
		// an API Gateway caller parses one shape on every path instead
		// of an empty body here. A HEAD answer carries the headers but
		// no body, as HEAD requires (and as the Python server sends it).
		encoded, contentLength := errBadRequestB64, contentLengthBadRequest
		switch code {
		case http.StatusRequestEntityTooLarge:
			encoded, contentLength = errRequestTooLargeB64, contentLengthRequestTooLarge
		case http.StatusBadGateway:
			encoded, contentLength = errResponseTooLargeB64, contentLengthResponseTooLarge
		}
		if isHead {
			return events.APIGatewayV2HTTPResponse{
				StatusCode:      code,
				Headers:         map[string]string{"Content-Type": "application/json", "Content-Length": contentLength},
				Body:            "",
				IsBase64Encoded: false,
			}, nil
		}
		return events.APIGatewayV2HTTPResponse{
			StatusCode:      code,
			Headers:         map[string]string{"Content-Type": "application/json"},
			Body:            encoded,
			IsBase64Encoded: true,
		}, nil
	}
	if h == nil || event.Version != "2.0" || event.RequestContext.HTTP.Method == "" || !strings.HasPrefix(event.RawPath, "/") || strings.HasPrefix(event.RawPath, "//") || strings.ContainsAny(event.RawPath, "?#\r\n") || strings.ContainsAny(event.RawQueryString, "\r\n#") {
		return bad(http.StatusBadRequest)
	}
	target := event.RawPath
	if event.RawQueryString != "" {
		target += "?" + event.RawQueryString
	}
	parsed, err := url.ParseRequestURI(target)
	if err != nil || parsed.IsAbs() || parsed.Host != "" {
		return bad(http.StatusBadRequest)
	}
	if event.IsBase64Encoded {
		// The size guard counts only the characters the decoder
		// reads: base64.NewDecoder ignores CR/LF, so a wrapped
		// encoding of exactly maxBody (newline every 76 chars, or a
		// trailing newline) is longer than EncodedLen(maxBody) yet
		// decodes within the limit -- rejecting it on raw length
		// refused a body at the boundary. A body whose significant
		// characters exceed EncodedLen(maxBody) cannot decode within
		// maxBody. The decoded-size verdict still comes from the
		// drain-check below.
		// Significant characters never exceed the raw length, so a
		// body within EncodedLen(maxBody) needs no scan at all; past
		// it, the count can stop the moment it crosses the limit
		// instead of walking the whole (potentially far larger)
		// attacker-supplied string.
		if len(event.Body) > maxEncodedBody {
			significant := 0
			for i := 0; i < len(event.Body); i++ {
				if c := event.Body[i]; c != '\r' && c != '\n' {
					significant++
					if significant > maxEncodedBody {
						return bad(http.StatusRequestEntityTooLarge)
					}
				}
			}
		}
	} else if len(event.Body) > maxEncodedBody {
		return bad(http.StatusRequestEntityTooLarge)
	}
	// The encoded branch streams through a base64 decoder over the
	// event string instead of decoding into a DecodedLen buffer plus a
	// []byte(event.Body) copy of the whole encoded body; the verdicts
	// are unchanged (StdEncoding decoder, invalid input still refused
	// as 400 -- see TestBase64BodyBytesAndInvalidRefused), only the
	// allocation and copy are gone. The plain-text branch wraps the
	// event string directly: strings.NewReader needs no copy. Its
	// bound is maxBody, checked just below -- the EncodedLen guard
	// above passes plain bodies up to maxEncodedBody, so a plain
	// body between maxBody+1 and maxEncodedBody passes that guard
	// and is refused only by the maxBody check here.
	var bodyReader io.Reader
	if event.IsBase64Encoded {
		bodyReader = &base64BodyReader{src: event.Body, dec: base64.NewDecoder(base64.StdEncoding, strings.NewReader(event.Body))}
	} else {
		if len(event.Body) > maxBody {
			return bad(http.StatusRequestEntityTooLarge)
		}
		bodyReader = strings.NewReader(event.Body)
	}
	req, err := http.NewRequestWithContext(ctx, event.RequestContext.HTTP.Method, "http://lambda.invalid"+target, bodyReader)
	if err != nil {
		return bad(http.StatusBadRequest)
	}
	// A body read error (invalid base64) is a refused request, not a
	// partial body: drain-check the decoded prefix before dispatch so
	// a corrupt tail cannot reach the handler as a truncated query.
	// The plain-text branch is a strings.Reader and never errors here.
	// The checked bytes replace the rewound decoder on the
	// already-built request instead of rewinding for a second
	// decode: the request is built first exactly as before (a
	// NewRequest error still precedes every body verdict, and the
	// handler still observes ContentLength 0 / no GetBody for an
	// encoded body), and only the second decode is dropped -- the
	// bytes the drain already produced are served from memory.
	// Verdicts are unchanged: a decode error within the limit is
	// 400, decoded length past maxBody is 413, and corruption
	// inside the first maxBody+1 bytes still beats the size verdict.
	if br, ok := bodyReader.(*base64BodyReader); ok {
		// LimitReader bounds the drain-check to maxBody+1 decoded
		// bytes: past the limit the verdict is already 413, and the
		// rest of an over-limit body need not be decoded just to be
		// refused. A decoder error within the limit still surfaces
		// in br.err / the copy error and refuses as 400 below.
		// Pre-size toward the encoded length (capped at maxBody+1)
		// so the single decode lands in one allocation instead of
		// regrowing the buffer per chunk.
		capHint := base64.StdEncoding.DecodedLen(len(event.Body))
		if capHint > maxBody+1 {
			capHint = maxBody + 1
		}
		if capHint < 0 {
			capHint = 0
		}
		buf := bytes.NewBuffer(make([]byte, 0, capHint))
		if _, derr := io.Copy(buf, io.LimitReader(br, maxBody+1)); derr != nil || br.err != nil {
			return bad(http.StatusBadRequest)
		}
		if br.n > maxBody {
			return bad(http.StatusRequestEntityTooLarge)
		}
		// Serve the checked bytes through the same reader type the
		// handler already holds (req.Body wraps bodyReader): refill
		// it with a fresh decoder-free source over buf, so no second
		// decode runs and the request metadata is untouched.
		br.src = ""
		br.dec = bytes.NewReader(buf.Bytes())
		br.n = 0
		br.err = nil
	}
	// Frame-invariant fact for the header guards, read once instead
	// of per header: whether any Cookie entries ride alongside a
	// Cookie header.
	hasCookies := len(event.Cookies) != 0
	// Duplicate canonical names need a second header to occur, so the
	// seen-set is only allocated when more than one header arrives;
	// the common single-header invocation pays no map allocation.
	var seen map[string]bool
	if len(event.Headers) > 1 {
		seen = make(map[string]bool, len(event.Headers))
	}
	for name, value := range event.Headers {
		canonical := http.CanonicalHeaderKey(name)
		if seen != nil {
			if seen[canonical] {
				return bad(http.StatusBadRequest)
			}
			seen[canonical] = true
		}
		if !validHeader(name, value) || canonical == "Authorization" && strings.Contains(value, ",") || canonical == "Cookie" && hasCookies {
			return bad(http.StatusBadRequest)
		}
		// Header.Set stores under CanonicalHeaderKey(name) (verified
		// against net/http for every token name; a non-token name was
		// already refused by validHeader above), so the already-computed
		// canonical key is stored directly instead of canonicalizing a
		// second time per header. Pinned by
		// TestLowercaseHeaderReachesHandlerCanonical.
		req.Header[canonical] = []string{value}
	}
	// Entries validate before any is stored, exactly as the
	// validate-then-store loop did, then store the slice directly
	// under the already-canonical "Cookie" key — Header.Add
	// re-canonicalized it per entry. The single header keeps the
	// entries' order, byte for byte (pinned by
	// TestCookiesStoreHandlerOrder for the stored half and
	// TestGatewayCombinedCredentialsRefused for the refusal half).
	if hasCookies {
		for _, cookie := range event.Cookies {
			// The field name is the constant "Cookie", a token-valid
			// name by construction, so only the value scan can refuse
			// an entry; re-scanning the constant per entry was repeat
			// work. Verdict identical (TestInvalidCookieValueRefused).
			if !validHeaderValue(cookie) {
				return bad(http.StatusBadRequest)
			}
		}
		// Clone: the request header must not alias the caller's event
		// slice. A handler mutating req.Header["Cookie"][0] (or a
		// concurrent invoker reusing the same event) would otherwise
		// corrupt the caller's Cookies and race with concurrent reads
		// of it.
		req.Header["Cookie"] = append([]string(nil), event.Cookies...)
	}
	w := &response{header: make(http.Header)}
	h.ServeHTTP(w, req)
	// Snapshot under mu: a handler that spawned a writer goroutine
	// and returned without joining it (a contract violation, but
	// reachable with fan-out helpers) must not race Handle's reads
	// of status/body/header here. Every WriteHeader/Write/Flush
	// already published the guarded clone while ServeHTTP ran, and
	// once the final status latched the clone was dropped —
	// re-reading a retained clone here would race a never-quiescing
	// orphan (see response). Headers set after the latch were
	// already unreachable on a real net/http server, so the
	// recorder-owned map this snapshot copies (header values copied
	// for the refusals' skip below) carries exactly what shipped.
	// The one exception is a handler that never latched a status
	// (headers only, no Write/WriteHeader/Flush): its clone was
	// never published, so the seal merge below folds it in — in the
	// handler-contract window (orphan clone writes are the handler's
	// synchronization duty, response) — and drops it. The body
	// encodes from the sealed buffer under mu further down (see the
	// no-copy note there). Latching the default status happens
	// inside the lock, replacing the old unlocked `if !wroteHeader`.
	// A refused overflow answers with the pre-marshalled envelope,
	// so no snapshot copy is made for it; a HEAD invocation still
	// needs its body length, but encodes nothing (below).
	w.mu.Lock()
	w.sealed = true
	if !w.wroteHeader {
		w.mergeLiveLocked()
		w.wroteHeader = true
		w.status = http.StatusOK
	} else {
		w.live = nil
	}
	status, overflow := w.status, w.overflow
	// No body snapshot copy: the recorder is sealed above and local
	// to this invocation (never retained or aliased by the caller),
	// so encoding may read w.body directly under mu. The copy the
	// snapshot made here was dropped on the floor for every
	// non-overflow, non-HEAD reply -- up to maxResponse (4 MiB) of
	// memcpy plus allocation per invocation, duplicating the encode
	// buffer's work. Header values still copy below from the
	// recorder-owned map: the copy is what lets overflow and invalid
	// statuses skip it entirely, and that map is Handle's alone
	// (above), unlike the body bytes nothing else references.
	// overflow never reaches the encode: bad() answers it above.
	bodyLen := w.body.Len()
	w.mu.Unlock()
	// Overflow answers with the pre-marshalled envelope and never
	// reads the headers, so no snapshot copy is made for it (the
	// copy below was dropped for every overflow reply -- one map
	// plus one slice per header value, paid only to be discarded).
	// The invalid-status refusal further down takes the same path:
	// it also answers bad() without reading headerCopy, so the copy
	// is deferred until both refusals are past -- and runs outside
	// mu on the sealed recorder-owned map, which no retained clone
	// can reach. A headerless invocation also skips the map: a nil
	// http.Header reads as empty for range and Get, the only uses
	// below.
	var headerCopy http.Header
	if !overflow && status >= 200 && status <= 599 && len(w.header) > 0 {
		headerCopy = make(http.Header, len(w.header))
		for k, vs := range w.header {
			headerCopy[k] = append([]string(nil), vs...)
		}
	}
	if overflow {
		return bad(http.StatusBadGateway)
	}
	// API Gateway carries only final 200-599 statuses; a handler
	// status outside that range (0 from an explicit WriteHeader(0), a
	// negative, 99, 101, 600+) cannot be forwarded verbatim. Interim
	// 1xx never reach here as a latched status (WriteHeader ignores
	// them, as net/http does); 101 latches as terminal in net/http
	// but a protocol switch cannot be carried, so it fails closed
	// too. Fail closed as a bad gateway, like an oversized response,
	// instead of emitting a status no gateway client can parse.
	if status < 200 || status > 599 {
		return bad(http.StatusBadGateway)
	}
	out := events.APIGatewayV2HTTPResponse{StatusCode: status, Headers: map[string]string{}}
	// A HEAD answer carries no body: the Python server sends the
	// headers with a Content-Length for the body it did not write,
	// and net/http does the same on a direct server. The Lambda
	// adapter must not leak the handler's JSON body here, so a HEAD
	// invocation never base64-encodes a body it is about to discard.
	if isHead {
		out.Body = ""
		out.IsBase64Encoded = true
	} else {
		w.mu.Lock()
		out.Body = string(base64.StdEncoding.AppendEncode(
			make([]byte, 0, base64.StdEncoding.EncodedLen(w.body.Len())), w.body.Bytes()))
		w.mu.Unlock()
		out.IsBase64Encoded = true
	}
	for key, values := range headerCopy {
		// Exact match first: Header.Set stores "Set-Cookie" canonically,
		// so the common key needs no fold; EqualFold still catches a
		// handler that wrote the map key directly in another case.
		// Clone the values into the response: out.Cookies must never
		// alias headerCopy's slices, which are Handle locals -- a
		// caller mutating a returned cookie slice would otherwise
		// race a concurrent reader of the same response.
		if key == "Set-Cookie" || strings.EqualFold(key, "Set-Cookie") {
			out.Cookies = append(out.Cookies, append([]string(nil), values...)...)
			continue
		}
		// Most headers carry one value; Join allocates a fresh
		// string even then, so pass the single value through.
		if len(values) == 1 {
			out.Headers[key] = values[0]
		} else {
			out.Headers[key] = strings.Join(values, ", ")
		}
	}
	if isHead && headerCopy.Get("Content-Length") == "" {
		out.Headers["Content-Length"] = strconv.Itoa(bodyLen)
	}
	return out, nil
}
func validHeader(name, value string) bool {
	if name == "" {
		return false
	}
	if !validHeaderValue(value) {
		return false
	}
	for i := 0; i < len(name); i++ {
		if !headerToken(name[i]) {
			return false
		}
	}
	return true
}

// validHeaderValue reports whether no value byte is 127 or below 32
// except tab. Byte scan, verbatim verdict: every byte of a multi-byte
// rune is >= 128. Scanning bytes also stops the per-rune decode the
// range loops paid on every header of every request. Factored out so
// the Cookies loop (constant token-valid name) pays no name re-scan.
func validHeaderValue(value string) bool {
	for i := 0; i < len(value); i++ {
		if c := value[i]; c == 127 || c < 32 && c != 9 {
			return false
		}
	}
	return true
}

// headerToken reports whether c is an ASCII header-name token char.
// The specials are a switch, not strings.IndexByte over the token
// string: IndexByte was a library call per specials byte on the
// per-request path, while the switch compiles to compares in one leaf
// function. No figure is claimed for the switch, and no timing is
// recorded for it: an unrecorded figure with no base, rounds or noise
// floor decides nothing and must not be quoted as a speed-up. The
// verdict is byte-identical -- alphanumerics plus the fifteen
// specials -- pinned for all 256 byte values by
// TestValidHeaderByteVerdicts.
func headerToken(c byte) bool {
	if c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' {
		return true
	}
	switch c {
	case '!', '#', '$', '%', '&', '\'', '*', '+', '-', '.', '^', '_', '`', '|', '~':
		return true
	}
	return false
}

// base64BodyReader streams the decoded body for a base64-encoded
// request while counting bytes and remembering the first decode error.
// Handle drain-checks it before dispatch (a corrupt tail must be a
// refused request, never a truncated body reaching the handler), then
// rewinds it to a fresh decoder over the same event string so the
// handler reads the identical bytes from the start.
type base64BodyReader struct {
	src string
	dec io.Reader
	n   int
	err error
}

func (r *base64BodyReader) Read(p []byte) (int, error) {
	if r.err != nil {
		return 0, r.err
	}
	if len(p) == 0 {
		return 0, nil
	}
	// Pass-through: after the pre-dispatch drain-check the decoder is
	// known valid, so bytes stream straight into the caller's buffer,
	// however large it is. A read error here (none can occur on a
	// checked decoder over an in-memory string) is still counted and
	// latched.
	n, err := r.dec.Read(p)
	r.n += n
	if err != nil && err != io.EOF {
		r.err = err
	}
	return n, err
}

// reset rewinds the decoder for a second pass; Handle's checked-bytes
// path no longer calls it, but the method stays so the reader type's
// contract is unchanged for any other caller.
func (r *base64BodyReader) reset() {
	r.dec = base64.NewDecoder(base64.StdEncoding, strings.NewReader(r.src))
	r.n = 0
	r.err = nil
	// Keep src: it is the event's own string (no copy), needed again
	// only until the handler has read the body.
}
