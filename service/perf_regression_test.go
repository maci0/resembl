package service

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// countingBody records how many bytes ServeHTTP's cleanup drain consumed,
// so the bound on the early-answer drain is pinned instead of assumed.
type countingBody struct {
	r io.Reader
	n *atomic.Int64
}

func (c *countingBody) Read(p []byte) (int, error) {
	n, err := c.r.Read(p)
	c.n.Add(int64(n))
	return n, err
}
func (c *countingBody) Close() error { return nil }

// TestEarlyAnswerDrainIsBounded pins the cleanup drain at 1 MiB: an early
// answer (here a 404 for an unknown path, body never read by the handler)
// must not pull up to the 8 MiB request cap off the wire before returning,
// or a stalled client delays the handler goroutine long past the response
// it already committed.
func TestEarlyAnswerDrainIsBounded(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	// 2 MiB body: above the 1 MiB drain bound, below the 8 MiB cap, so only
	// the drain bound decides how much is consumed. Named in bytes, not
	// 2<<20 hand-inlined: a drain bound that regressed into the read-cap
	// arithmetic (1 MiB + 1) would be invisible as a bare shift.
	const drainBound = 1 << 20 // 1 MiB
	payload := strings.Repeat("x", 2*drainBound)
	var drained atomic.Int64
	req := httptest.NewRequest("POST", "/nope", nil)
	req.Body = &countingBody{r: strings.NewReader(payload), n: &drained}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != http.StatusNotFound {
		t.Fatalf("status %d, want 404", w.Code)
	}
	// Exactly the bound, not merely not above it, not merely nonzero:
	// a range check (0, bound] passed both a drain that read one byte
	// (1 MiB bound regressed toward a token read) and one that read
	// bound-1 (off-by-one in the limit). Over a 2x-bound body the
	// deferred drain must consume precisely the bound.
	if got := drained.Load(); got != drainBound {
		t.Fatalf("cleanup drain consumed %d bytes, want exactly %d (1 MiB)", got, drainBound)
	}
}

// TestUnknownPathEchoStripsControls pins the 404 echo contract the
// safeLogPath fast path must preserve: control runes never reach the JSON
// error envelope, and a clean path echoes verbatim.
func TestUnknownPathEchoStripsControls(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct{ path, want string }{
		{"/nope", "unknown path: /nope"},
		{"/no\x01pe", "unknown path: /nope"},
		{"/no\x7fpe", "unknown path: /nope"},
	} {
		req, nerr := http.NewRequest("GET", "http://x/nope", nil)
		if nerr != nil {
			t.Fatal(nerr)
		}
		req.URL.Path = tc.path
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != http.StatusNotFound {
			t.Fatalf("path %q: status %d, want 404", tc.path, w.Code)
		}
		var env map[string]string
		if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil {
			t.Fatalf("path %q: envelope %q: %v", tc.path, w.Body.String(), err)
		}
		if env["error"] != tc.want {
			t.Fatalf("path %q: error %q, want %q", tc.path, env["error"], tc.want)
		}
	}
}

// TestWriteErrorEnvelopeByteIdentical pins writeError's direct-marshal
// output to the old Encoder shape, including HTML escaping and the
// trailing newline clients and tests already parse.
func TestWriteErrorEnvelopeByteIdentical(t *testing.T) {
	for _, msg := range []string{"busy", "unknown path: /a<b>&c", "quote \" and \n newline", "unicode é"} {
		w := httptest.NewRecorder()
		writeError(w, http.StatusBadRequest, msg, "rid")
		want, _ := json.Marshal(map[string]string{"error": msg})
		want = append(want, '\n')
		if w.Body.String() != string(want) {
			t.Fatalf("message %q: body %q, want %q", msg, w.Body.String(), want)
		}
		if ct := w.Header().Get("Content-Type"); ct != "application/json" {
			t.Fatalf("message %q: Content-Type %q", msg, ct)
		}
	}
}
