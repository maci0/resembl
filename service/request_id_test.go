package service

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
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
	s := requestIDService(t, nil)
	for _, bad := range []string{strings.Repeat("x", 65), "bad\x7fid", "bad\nid", "bad\u0085id", "bad\u2028id", "bad\u2029id"} {
		req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
		req.Header.Set("X-Request-Id", bad)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != 200 {
			t.Fatalf("status %d, want 200", w.Code)
		}
		if got := w.Header().Get("X-Request-Id"); got == "" || got == bad || strings.Contains(got, "\n") {
			t.Fatalf("response X-Request-Id %q for bad id %q", got, bad)
		}
	}
}
