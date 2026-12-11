package service

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
	"unicode/utf8"
)

// forwardedRequestID captures the header the httptest handler runs on
// its own goroutine; the test goroutine reads it after ServeHTTP returns.
// The mutex makes that cross-goroutine handoff a synchronization edge
// (the HTTP round trip alone is not one the race detector recognizes),
// and is sound even if a test ever drives requests concurrently.
type forwardedRequestID struct {
	mu    sync.Mutex
	value string
}

func (f *forwardedRequestID) set(v string) {
	f.mu.Lock()
	f.value = v
	f.mu.Unlock()
}

func (f *forwardedRequestID) get() string {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.value
}

func TestRequestIDForwardedToEngine(t *testing.T) {
	var forwarded forwardedRequestID
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		forwarded.set(r.Header.Get("X-Request-Id"))
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"matches":[]}`))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 200 {
		t.Fatalf("status %d, want 200", w.Code)
	}
	// The id the client got back is the id the engine received: one
	// correlation id end to end, not one minted per hop.
	if got := w.Header().Get("X-Request-Id"); got == "" || got != forwarded.get() {
		t.Fatalf("response X-Request-Id %q != engine saw %q", got, forwarded.get())
	}
}

func requestIDService(t *testing.T, forwarded *forwardedRequestID) *Service {
	t.Helper()
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if forwarded != nil {
			forwarded.set(r.Header.Get("X-Request-Id"))
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"matches":[]}`))
	}))
	t.Cleanup(backend.Close)
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	return s
}

func TestSuppliedRequestIDIsAdopted(t *testing.T) {
	var forwarded forwardedRequestID
	s := requestIDService(t, &forwarded)
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
	req.Header.Set("X-Request-Id", "upstream-42")
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 200 {
		t.Fatalf("status %d, want 200", w.Code)
	}
	if got := w.Header().Get("X-Request-Id"); got != "upstream-42" {
		t.Fatalf("response X-Request-Id %q, want upstream-42", got)
	}
	if forwarded.get() != "upstream-42" {
		t.Fatalf("engine saw X-Request-Id %q, want upstream-42", forwarded.get())
	}
}

func TestOversizedOrControlCharRequestIDIsReminted(t *testing.T) {
	var boundaryForwarded forwardedRequestID
	boundaryService := requestIDService(t, &boundaryForwarded)
	// Boundary: exactly 64 bytes is adopted verbatim. The cap is in
	// bytes (Go len), not runes: 32 two-byte runes (64 bytes) adopt,
	// while 33 (66 bytes, in the rejection list below) remints,
	// matching the Python service's len(supplied.encode()). An
	// off-by-one or a rune count would remint the max-length id and
	// break proxy correlation, invisible to the rejection probes.
	for _, boundary := range []string{strings.Repeat("x", 64), strings.Repeat("\u00e9", 32)} {
		reqB := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
		reqB.Header.Set("X-Request-Id", boundary)
		wB := httptest.NewRecorder()
		boundaryService.ServeHTTP(wB, reqB)
		if wB.Code != 200 {
			t.Fatalf("status %d, want 200 for boundary id", wB.Code)
		}
		if got := wB.Header().Get("X-Request-Id"); got != boundary {
			t.Fatalf("response X-Request-Id %q, want boundary %q adopted", got, boundary)
		}
		if boundaryForwarded.get() != boundary {
			t.Fatalf("engine saw X-Request-Id %q, want boundary %q", boundaryForwarded.get(), boundary)
		}
	}
	// Reuse the boundary service/server: its captured forwarded id is
	// overwritten by these requests, which assert only the reminted
	// response id, so a second httptest server adds startup cost only.
	s := boundaryService
	for _, bad := range []string{
		strings.Repeat("x", 65), strings.Repeat("\u00e9", 33),
		"bad\x7fid", "bad\nid", "bad\u0085id", "bad\u2028id", "bad\u2029id",
	} {
		req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
		req.Header.Set("X-Request-Id", bad)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != 200 {
			t.Fatalf("status %d, want 200", w.Code)
		}
		got := w.Header().Get("X-Request-Id")
		// The verdict is the full safeLogPathClean contract, not only
		// non-empty/different/no-newline: production adopts exactly
		// when safeLogPathClean(supplied) holds, so the reminted id
		// must be a clean, bounded id in its own right. A remint that
		// echoed a control rune other than '\n' (0x7f, U+0085,
		// U+2028/U+2029) or invalid UTF-8 passed the earlier checks.
		// Evaluate the two clean verdicts once: the failure line below
		// re-ran both scans on the same bytes. ``got`` is immutable
		// here, so the saved verdicts are the same booleans.
		validUTF8 := utf8.ValidString(got)
		clean := safeLogPathClean(got)
		if got == "" || got == bad || !validUTF8 || !clean || len(got) > 64 {
			t.Fatalf("response X-Request-Id %q for bad id %q: got = %q (valid=%v clean=%v)", got, bad, got, validUTF8, clean)
		}
	}
}
