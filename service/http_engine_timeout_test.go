package service

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

// The per-request timeout is what bounds an in-flight engine call; it must
// be the value the caller asked for, not a hardcoded 30s.  A handler with
// a 5s deadline and a 30s client can outlive the custody claim it owns.
func TestLocalEngineTimeoutIsCallerChosen(t *testing.T) {
	e, err := NewLocalEngineWithTimeout("http://127.0.0.1:8081", 5*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if e.client.Timeout != 5*time.Second {
		t.Fatalf("client timeout = %v, want 5s", e.client.Timeout)
	}
}

func TestLocalEngineDefaultTimeoutIs30s(t *testing.T) {
	e, err := NewLocalEngine("http://127.0.0.1:8081")
	if err != nil {
		t.Fatal(err)
	}
	if e.client.Timeout != 30*time.Second {
		t.Fatalf("default client timeout = %v, want 30s", e.client.Timeout)
	}
}

func TestLocalEngineTruncatedRejectionIsTransportFailure(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Length", "100")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"invalid query"}`))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	_, err = engine.Find(context.Background(), json.RawMessage(`{"query":"ret"}`))
	var rejection *EngineError
	if !errors.Is(err, io.ErrUnexpectedEOF) || errors.As(err, &rejection) {
		t.Fatalf("truncated rejection = %v, want transport failure", err)
	}
}

// NewLocalEngineWithTimeout maps a non-positive timeout to the 30s
// default: http.Client treats Timeout==0 as "no timeout", so passing
// the caller's 0 through verbatim would unbound the engine call the
// timeout exists to bound. A negative duration must land on the same
// bound, never on an immediate timeout masking every query as failed.
// The -1ns case pins the boundary: any negative, however small, maps
// to the default rather than to an already-expired client timeout.
func TestLocalEngineNonPositiveTimeoutDefaultsTo30s(t *testing.T) {
	for _, timeout := range []time.Duration{0, -time.Second, -time.Nanosecond} {
		e, err := NewLocalEngineWithTimeout("http://127.0.0.1:8081", timeout)
		if err != nil {
			t.Fatal(err)
		}
		if e.client.Timeout != 30*time.Second {
			t.Fatalf("timeout %v -> client timeout = %v, want 30s", timeout, e.client.Timeout)
		}
	}
}

// A caller-chosen timeout must pass through verbatim even at the
// extremes of time.Duration (int64 nanoseconds): 1ns is an immediate
// deadline, not the 30s default, and the maximum duration must not be
// clamped, truncated, or converted through float seconds (which
// would round 9223372036854775807ns and lose the exact bound).
// Production compares timeout <= 0 on the integer duration, so
// these pins fail if anyone rewrites it via timeout.Seconds()
// (float64, 53-bit mantissa) or a magnitude clamp.
func TestLocalEngineExtremeTimeoutsPassThrough(t *testing.T) {
	for _, timeout := range []time.Duration{time.Nanosecond, time.Hour, time.Duration(1) << 62, time.Duration(9223372036854775807)} {
		e, err := NewLocalEngineWithTimeout("http://127.0.0.1:8081", timeout)
		if err != nil {
			t.Fatal(err)
		}
		if e.client.Timeout != timeout {
			t.Fatalf("timeout %v -> client timeout = %v, want verbatim", timeout, e.client.Timeout)
		}
		// Close now, not deferred to test end: defer in a loop holds
		// every client's transport until the test returns.
		e.CloseIdleConnections()
	}
}
