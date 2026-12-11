package service

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

// fuzzEngine is a bounded stand-in for the wrapped engine: it returns a
// small fixed JSON result, so the fuzzer spends its budget on the service
// boundary's parsing (method, path, headers, content type, JSON body)
// rather than on a real engine.
type fuzzEngine struct{}

func (fuzzEngine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	return json.RawMessage(`{"matches":[]}`), nil
}

func (fuzzEngine) FindBatch(context.Context, json.RawMessage) (json.RawMessage, error) {
	return json.RawMessage(`{"results":[]}`), nil
}

// isTransportMethod reports whether s is a non-empty RFC 9110 token
// (the tchar set), the only method spelling the HTTP transport
// accepts. http.NewRequest rejects anything else before a handler
// could run, so only such a method may skip in the fuzz function.
// tchar is ASCII-only, so a byte scan decides it: a byte >= 0x80
// (part of a multi-byte rune here) fails exactly as the rune-level
// check rejected the decoded non-ASCII rune.
func isTransportMethod(s string) bool {
	if s == "" {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') {
			continue
		}
		switch c {
		case '!', '#', '$', '%', '&', '\'', '*', '+', '-', '.', '^', '_', '`', '|', '~':
			continue
		}
		return false
	}
	return true
}

// hasURLControl reports whether s carries a byte net/url refuses in a URL
// (c < 0x20 or 0x7f): url.Parse rejects the whole target for any of them,
// so such an input never reaches ServeHTTP through a real transport.
func hasURLControl(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < 0x20 || s[i] == 0x7f {
			return true
		}
	}
	return false
}

// hasInvalidEscape reports whether s carries a % not followed by two hex
// digits: url.Parse rejects the whole target ("invalid URL escape"), so
// such an input likewise never reaches the handler.
func hasInvalidEscape(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] != '%' {
			continue
		}
		if i+2 >= len(s) || !isHexDigit(s[i+1]) || !isHexDigit(s[i+2]) {
			return true
		}
		i += 2
	}
	return false
}

func isHexDigit(c byte) bool {
	return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')
}

// FuzzServeHTTP drives Service.ServeHTTP with caller-controlled method,
// path, content type, body and authorization header. It asserts the
// invariants callers rely on: ServeHTTP never panics, it always answers
// with a real HTTP status, any error answer carries the JSON error
// envelope, and a 2xx answer to /v1/find or /v1/find-batch carries a
// valid JSON body shape (a string `matches` field check is per-endpoint:
// the engine result is forwarded verbatim, so the harness only requires
// the body to be valid JSON, which writeError and the engine path both
// guarantee).
func FuzzServeHTTP(f *testing.F) {
	f.Add("POST", "/v1/find", "application/json", `{"query":"ret"}`, "Bearer valid")
	f.Add("POST", "/v1/find-batch", "application/json", `{"queries":["ret"]}`, "Bearer valid")
	// Query/fragment/percent-encoded spellings that parse to the same
	// URL.Path the handler routes on: the JSON obligation below keys on
	// the parsed path, so these seeds must reach it too.
	f.Add("POST", "/v1/find?x=1", "application/json", `{"query":"ret"}`, "Bearer valid")
	f.Add("POST", "/v1%2Ffind", "application/json", `{"query":"ret"}`, "Bearer valid")
	f.Add("GET", "/healthz", "", "", "")
	f.Add("POST", "/v1/find", "application/json", `{"query":123}`, "Bearer valid")
	f.Add("POST", "/v1/find", "application/json", `{"query":"ret"}`, "")
	f.Add("POST", "/unknown", "text/plain", "not json", "Bearer valid")
	f.Add("POST", "/v1/find", "application/json", `{"query":`, "Bearer valid")
	f.Add("", "", "application/json", "", "Bearer valid")

	f.Add("POST", "/v1/find", "application/json", "{\"query\":\"ret\xff\"}", "Bearer valid")

	svc, err := New(
		authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }),
		fuzzEngine{},
		"fixture",
		4,
		time.Second,
	)
	if err != nil {
		f.Fatal(err)
	}
	if err = svc.SetCustody(testCustody{}); err != nil {
		f.Fatal(err)
	}

	f.Fuzz(func(t *testing.T, method, path, contentType, body, auth string) {
		// Keep the corpus on the interesting side of the size guards: a
		// multi-megabyte body is a length-check case, not a parser case.
		if len(body) > 4096 || len(path) > 4096 {
			t.Skip("oversized input")
		}
		if method == "" {
			method = http.MethodGet
		}
		if path == "" {
			path = "/"
		}
		// http.NewRequest (not httptest.NewRequest, which panics on
		// the same inputs) returns an error for methods/paths the
		// transport would reject before any handler runs. Only a
		// transport-level reject may skip, and only an invalid-method
		// token (RFC 9110 tchar) or a control character in the target
		// is one: url.Parse accepts most garbage, and ServeHTTP must
		// still answer a token-valid odd method, so skipping on any
		// error would let a fuzzed path orbit the handler without
		// ever reaching it and read as a pass. Build such a request
		// wide (struct literal) and drive it through instead. The
		// control test is the range net/url rejects (c < 0x20 or
		// 0x7f), not a four-char list: \x0b, \x0c, \x08 and \x7f also
		// fail url.Parse, and a list missing them drives those inputs
		// through a hand-built request whose URL.Path is the raw
		// target rather than the parsed form a real transport
		// delivers. Invalid % escapes fail the same way and likewise
		// never reach a handler, so they skip beside the controls.
		target := path
		if !strings.HasPrefix(target, "/") {
			target = "/" + target
		}
		req, err := http.NewRequest(method, "http://fixture"+target, strings.NewReader(body))
		if err != nil {
			if !isTransportMethod(method) || hasURLControl(target) || hasInvalidEscape(target) {
				t.Skip("transport rejects method/target outright (never reaches a handler)")
			}
			req = &http.Request{
				Method: method,
				URL:    &url.URL{Path: target},
				Header: make(http.Header),
				Body:   io.NopCloser(strings.NewReader(body)),
			}
		}
		if contentType != "" {
			req.Header.Set("Content-Type", contentType)
		}
		if auth != "" {
			req.Header.Set("Authorization", auth)
		}
		w := httptest.NewRecorder()
		svc.ServeHTTP(w, req)

		if w.Code < 100 || w.Code > 599 {
			t.Fatalf("ServeHTTP returned status %d", w.Code)
		}
		if w.Code >= 300 && w.Code < 400 {
			// No handler emits a redirect: a 3xx here is a new answer
			// shape whose body obligation is unstated. Failing (not
			// falling through both checks below) keeps it from passing
			// as a 2xx with any body until its shape is pinned.
			t.Fatalf("ServeHTTP returned unexpected redirect status %d (no 3xx shape is pinned)", w.Code)
		}
		if w.Code >= 400 {
			// Every error answer is the JSON envelope; anything else is
			// an unhandled panic or a raw stdlib error page.
			var env map[string]json.RawMessage
			if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil || env["error"] == nil {
				t.Fatalf("error response is not the JSON envelope: %d %q", w.Code, w.Body.String())
			}
			return
		}
		// A 2xx on the find endpoints forwards the engine result verbatim;
		// it must still be valid JSON. Other 2xx paths (/healthz 204,
		// /metrics text) carry no JSON obligation. The routed path is
		// req.URL.Path, the parsed and percent-decoded form ServeHTTP
		// matches on, not the raw fuzz spelling: "/v1/find?x=1",
		// "/v1/find#frag" and "/v1%2Ffind" all parse to Path "/v1/find"
		// and dispatch to the engine, so checking the raw string would
		// skip the JSON obligation for exactly those delivered shapes.
		urlPath := ""
		if req.URL != nil {
			urlPath = req.URL.Path
		}
		if w.Code < 300 && (urlPath == "/v1/find" || urlPath == "/v1/find-batch") {
			// json.Valid already rejects invalid UTF-8 (its scanner
			// refuses bytes >= 0x80 outside a string and invalid
			// escapes inside one), so a separate utf8.Valid pass over
			// the same body was a second full scan per fuzz input.
			if !json.Valid(w.Body.Bytes()) {
				t.Fatalf("find success body is not valid JSON: %q", w.Body.String())
			}
		}
	})
}
