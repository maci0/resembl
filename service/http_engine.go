package service

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"net"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"
)

const maxEngineResponseBytes = 8 << 20

// engineDrainBufPool recycles the post-response drain's copy buffer.
// io.Copy allocates a 32 KiB buffer per call even when the body is
// already at EOF (every success reply the reads above consumed, every
// small error reply); the pool pays that allocation once, not per
// request -- the same drainBufPool pattern service.go uses for its
// cleanup drain.
var engineDrainBufPool = sync.Pool{
	New: func() any {
		b := make([]byte, 32*1024)
		return &b
	},
}

// LocalEngine talks to an already provisioned local warm engine. This adapter
// is optional; other runtimes supply Engine without a process or socket.
type LocalEngine struct {
	endpoint string
	// findURL and findBatchURL are endpoint+"/find" and
	// endpoint+"/find-batch" computed once at construction -- the same
	// strings find() concatenated per request. find() takes the
	// precomputed URL so the per-request path does no concatenation.
	// (/find-pinned is dispatched by PinnedSQLiteEngine, which still
	// passes its path literal; the concat there belongs to that file.)
	findURL      string
	findBatchURL string
	client       *http.Client
	// transport is kept so CloseIdleConnections can retire pooled
	// connections when the engine is discarded.
	transport *http.Transport
}

// EngineError is a non-200 answer from the warm engine. Status is its HTTP
// status and Message its JSON error envelope text, so Service can relay a
// client-caused rejection (400/409/...) instead of masking every rejection
// as 503 "engine unavailable".
type EngineError struct {
	Status  int
	Message string
}

func (e *EngineError) Error() string {
	if e.Message != "" {
		return fmt.Sprintf("engine rejected request: %s", e.Message)
	}
	return fmt.Sprintf("engine rejected request: status %d", e.Status)
}

// NewLocalEngineWithTimeout is NewLocalEngine with a caller-chosen
// per-request timeout.  The default (30s) matches the shipped
// resembl-service timeout; callers that already bound the request with a
// shorter context deadline (Service) should construct with that deadline
// so the client never outlives the handler that owns the custody claim.
func NewLocalEngineWithTimeout(endpoint string, timeout time.Duration) (*LocalEngine, error) {
	if timeout <= 0 {
		timeout = 30 * time.Second
	}
	return newLocalEngine(endpoint, timeout)
}

func NewLocalEngine(endpoint string) (*LocalEngine, error) {
	return newLocalEngine(endpoint, 30*time.Second)
}

func newLocalEngine(endpoint string, timeout time.Duration) (*LocalEngine, error) {
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "http" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Path != "" && u.Path != "/") {
		return nil, errors.New("invalid engine endpoint")
	}
	// Hoist the hostname verbatim: the loopback gate below reads it
	// three times (parse, ASCII scan, fold) and URL.Hostname() is a
	// pure function of u, so one call gives the same bits to each.
	hostname := u.Hostname()
	// ASCII-only fold: "LOCALHOST" is the same name, but a Unicode spelling
	// that folds into ASCII (long s) must not pass as the loopback name
	// — the same rule the Python side applies to its host comparisons.
	// asciiEqualFold discharges the isASCII gate and the case fold in
	// one scan, exactly as isASCII(hostname) && strings.EqualFold
	// (hostname, "localhost") -- including the exact-lowercase fast
	// path the old pair took first. ParseIP runs only on the
	// non-localhost arm: it is the gate's most expensive scan
	// (IPv6 parse + canonicalisation), and the common loopback
	// spellings ("localhost" case variants, 127.0.0.1 as arrived
	// from httptest URLs) previously paid it even when the fold
	// already admitted them -- construction is cold, but
	// service-bench and test suites construct engines per case.
	if !asciiEqualFold(hostname, "localhost") {
		ip := net.ParseIP(hostname)
		if ip == nil || !ip.IsLoopback() {
			return nil, errors.New("engine must be loopback")
		}
	}
	// Bound idle connections separately from the in-flight request timeout.
	transport := &http.Transport{
		MaxIdleConns:        16,
		MaxIdleConnsPerHost: 8,
		IdleConnTimeout:     30 * time.Second,
	}
	base := strings.TrimRight(u.String(), "/")
	return &LocalEngine{
		endpoint:     base,
		findURL:      base + "/find",
		findBatchURL: base + "/find-batch",
		client:       &http.Client{Timeout: timeout, Transport: transport, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }},
		transport:    transport,
	}, nil
}

// CloseIdleConnections retires pooled connections held by this engine.
// Callers that discard an engine (shutdown, tests) should call it so the
// underlying sockets are released instead of held until the transport is
// collected.
func (e *LocalEngine) CloseIdleConnections() {
	if e.transport != nil {
		e.transport.CloseIdleConnections()
	}
}
func (e *LocalEngine) Find(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	return e.post(ctx, e.findURL, body)
}

func (e *LocalEngine) FindBatch(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	return e.post(ctx, e.findBatchURL, body)
}

// post posts body to url, a precomputed endpoint+path string (see
// LocalEngine).
func (e *LocalEngine) post(ctx context.Context, url string, body json.RawMessage) (json.RawMessage, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	// Forward the caller's correlation id so the engine's logs, metrics
	// and response name the same request the service logged: without it
	// the engine mints a fresh id and the trail breaks at this hop.
	if id := requestIDFromContext(ctx); id != "" {
		req.Header.Set("X-Request-Id", id)
	}
	resp, err := e.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	// Drain to EOF on paths that leave bytes unread (bounded): an
	// unread body keeps the transport from reusing the connection,
	// and the success path below already caps its read — without
	// this, every engine reply leaks a pooled connection until the
	// idle timeout. This single drain is the only one: the
	// oversized-success branch below used to read a second bounded
	// chunk explicitly and then this deferred drain read another,
	// discarding up to 2 MiB of an already-rejected body per
	// oversized reply for the same reuse verdict. Paths whose
	// capped ReadAll returned err == nil with len below the cap
	// reached EOF inside that read (atEOF), so the deferred drain
	// would be a pooled Get + CopyBuffer that reads 0 bytes;
	// skipping it there is byte-exact (nothing remains to discard).
	// Capped/failed reads leave atEOF false and still drain.
	atEOF := false
	defer func() {
		if atEOF {
			return
		}
		bufp := engineDrainBufPool.Get().(*[]byte)
		// Best-effort reuse drain only: the reply verdict above
		// (success bytes or the surfaced error) already decided
		// this request, so a drain error decides nothing further
		// -- it only means the pooled connection is closed instead
		// of reused. The transport already drops the connection
		// on a read error, and the next request dials fresh (the
		// caller's verdict is unchanged either way).
		if _, derr := io.CopyBuffer(io.Discard, io.LimitReader(resp.Body, 1<<20), *bufp); derr != nil {
			_ = derr // connection not reusable; next request dials fresh
		}
		engineDrainBufPool.Put(bufp)
	}()
	if resp.StatusCode != http.StatusOK {
		// Consume the error body (discarding it) so the connection is
		// reusable. Surface its detail: callers and operators relay
		// this error, and a generic message hides bad-request reasons
		// the engine already sent.
		data, branchAtEOF, err := readCappedBody(resp.Body, 1<<20, resp.ContentLength)
		if err != nil {
			return nil, err
		}
		// Under the cap the read hit EOF, not its limit:
		// nothing remains for the deferred drain.
		atEOF = branchAtEOF
		if len(data) > 1<<20 {
			return nil, errors.New("invalid engine response")
		}
		var detail string
		var probe struct {
			Error string `json:"error"`
		}
		if json.Unmarshal(data, &probe) == nil && probe.Error != "" {
			detail = probe.Error
		} else if len(data) > 0 {
			// Trim in place over the bytes (TrimSpace's byte twin):
			// no string copy of the rejected body just to trim it.
			detail = string(bytes.TrimSpace(data))
		}
		if detail != "" {
			return nil, &EngineError{Status: resp.StatusCode, Message: detail}
		}
		return nil, &EngineError{Status: resp.StatusCode, Message: resp.Status}
	}
	// Read up to one byte past the cap so an oversized body is detected
	// without allocating unboundedly; the deferred drain above then
	// discards the remainder so the connection can be reused (exactly
	// one bounded discard, not two).
	data, successAtEOF, err := readCappedBody(resp.Body, maxEngineResponseBytes, resp.ContentLength)
	// Under the success cap the read reached EOF (len <= cap with
	// err == nil implies EOF; len == cap+1 means the cap stopped it,
	// and err != nil means it stopped early — both still drain).
	atEOF = err == nil && successAtEOF
	if err == nil && len(data) > maxEngineResponseBytes {
		err = errors.New("invalid engine response")
	}
	if err != nil {
		return nil, err
	}
	return data, nil
}

// readCappedBody reads up to cap+1 bytes from r -- the same bytes
// io.ReadAll(io.LimitReader(r, cap+1)) would return -- but sizes the
// allocation from the transport's ContentLength when it fits under
// the cap instead of growth-doubling from 512 B. Engine replies are
// ContentLength-framed on this hop (the Python server sets it; Go
// httptest does too), so the common success reply (<=8 MiB) lands in
// one exact allocation with no copy chain, and an oversized or
// chunked/unknown-length body keeps the old bounded ReadAll tail:
// read only cap+1, never more, so allocation stays bounded by cap.
// atEOF reports the read consumed the underlying EOF (len <= cap with
// err == nil on the ReadAll tail, or the exact-fit read completing);
// a capped (cap+1) or failed read returns false so the caller's
// deferred drain still runs. A lying ContentLength that
// over-states the body surfaces as a short read: ReadFull's
// ErrUnexpectedEOF is returned verbatim (the transport failure
// verdict the former ReadAll tail produced on the same truncated
// framed reader), never folded to a seemingly-complete reply.
func readCappedBody(r io.Reader, cap int, contentLength int64) (data []byte, atEOF bool, err error) {
	// cap+1 below is the oversize probe byte: refuse a negative cap
	// (LimitReader would read nothing and report a false EOF) and
	// saturate the probe at MaxInt64 instead of wrapping past it
	// (cap == MaxInt64 would otherwise read 0 bytes as a complete
	// reply). Both shipped callers pass small positive constants.
	if cap < 0 {
		return nil, false, errors.New("invalid engine response")
	}
	if contentLength >= 0 && contentLength <= int64(cap) {
		buf := make([]byte, contentLength)
		n, readErr := io.ReadFull(r, buf)
		if readErr != nil {
			// io.EOF (0 bytes read) and ErrUnexpectedEOF (short)
			// are both incomplete against the promised length:
			// surface them as the transport failure they are.
			return buf[:n], false, readErr
		}
		return buf[:n], true, nil
	}
	// Unknown (chunked, -1), over-cap, or zero-length-with-cap:
	// bounded ReadAll tail, identical verdicts to the former
	// io.ReadAll(io.LimitReader(r, cap+1)) calls.
	limit := int64(cap) + 1
	if int64(cap) == math.MaxInt64 {
		limit = math.MaxInt64
	}
	data, err = io.ReadAll(io.LimitReader(r, limit))
	if err != nil {
		return data, false, err
	}
	return data, len(data) <= cap, nil
}
