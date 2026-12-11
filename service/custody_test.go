package service

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"strings"
	"testing"
	"time"
)

type uncertainEngine struct{}

func (uncertainEngine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	return nil, errors.New("lost response")
}
func TestCustodySurvivesRestartAfterUnknownOutcome(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), uncertainEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(c); err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if w.Code != 503 {
		t.Fatal(w.Code)
	}
	recovered, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = recovered.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatalf("unknown execution lost after restart: %v", err)
	}
}

// cancelThenFailEngine cancels the request context and then fails, the
// interleaving a client disconnect racing a completing engine produces:
// the answer is already decided when the cancellation lands.
type cancelThenFailEngine struct {
	cancel context.CancelFunc
	err    error
}

func (e cancelThenFailEngine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	e.cancel()
	return nil, e.err
}

// TestSlotReleaseIsDecidedAtEngineReturn pins the slot quarantine to the
// engine outcome, not to whatever ctx.Err() reads when the handler's
// defers unwind: a definite EngineError answer releases the in-memory
// slot even when cancellation landed first (the 500 still retains its
// custody claim, via completed, exactly as a live-context 500 does),
// while a plain error returned after cancellation is the uncertain case
// whose slot stays quarantined. Reading ctx.Err() in the defer made the
// same 500 release or leak the slot forever depending on whether the
// disconnect beat the error write.
func TestSlotReleaseIsDecidedAtEngineReturn(t *testing.T) {
	cases := []struct {
		name       string
		err        error
		wantSlots  int
		wantSecond int
	}{
		{"definite 500 after cancel releases slot", &EngineError{Status: 500, Message: "boom"}, 0, http.StatusServiceUnavailable},
		{"plain error after cancel quarantines slot", errors.New("lost response"), 1, http.StatusTooManyRequests},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), cancelThenFailEngine{cancel: cancel, err: tc.err}, "index", 1, time.Second)
			if err != nil {
				t.Fatal(err)
			}
			if err := s.SetCustody(testCustody{}); err != nil {
				t.Fatal(err)
			}
			w := httptest.NewRecorder()
			s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)).WithContext(ctx))
			if w.Code != http.StatusServiceUnavailable {
				t.Fatalf("status = %d, want 503", w.Code)
			}
			if len(s.slots) != tc.wantSlots {
				t.Fatalf("in-memory slots held = %d, want %d", len(s.slots), tc.wantSlots)
			}
			second := httptest.NewRecorder()
			s.ServeHTTP(second, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
			if second.Code != tc.wantSecond {
				t.Fatalf("second status = %d, want %d", second.Code, tc.wantSecond)
			}
		})
	}
}

func TestCustodyDefiniteCompletionReleases(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	release, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if _, err = c.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatal("capacity not bounded")
	}
	if err = release(); err != nil {
		t.Fatal(err)
	}
	again, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if err = again(); err != nil {
		t.Fatal(err)
	}
}

// 400 and 413 are fully received validation rejections; 409 is /find-pinned's
// index identity mismatch, answered before any query runs.
//
// The expected wire status is named per case, never derived by a
// “status >= 500“ fold: production relays a 4xx verbatim and masks
// every non-4xx engine answer as 503 (service.go: “>= 400 && < 500“),
// so a 3xx backend answer (redirect refused by the engine client)
// also surfaces as 503 while retaining custody. A “>= 500“ oracle
// would expect the 3xx verbatim, enshrining a wrong status, and would
// pass a production change that masked 599 differently only if the
// fold happened to match. 499/500 straddle the relay boundary.
func TestCustodyValidationRejectionReleasesOnlyKnownStatuses(t *testing.T) {
	cases := []struct {
		status int
		want   int
	}{
		{400, 400},
		{413, 413},
		{401, 401},
		{409, 409},
		{422, 422},
		{499, 499},
		{500, http.StatusServiceUnavailable},
		{503, http.StatusServiceUnavailable},
		{302, http.StatusServiceUnavailable},
	}
	for _, tc := range cases {
		status, want := tc.status, tc.want
		t.Run(strconv.Itoa(status), func(t *testing.T) {
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(status)
				_, _ = w.Write([]byte(`{"error":"rejected"}`))
			}))
			defer backend.Close()
			engine, err := NewLocalEngine(backend.URL)
			if err != nil {
				t.Fatal(err)
			}
			defer engine.CloseIdleConnections()
			dir := t.TempDir()
			if err := os.Chmod(dir, 0700); err != nil {
				t.Fatal(err)
			}
			custody, err := NewFileCustody(dir, 1)
			if err != nil {
				t.Fatal(err)
			}
			s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
			if err != nil {
				t.Fatal(err)
			}
			if err := s.SetCustody(custody); err != nil {
				t.Fatal(err)
			}
			w := httptest.NewRecorder()
			s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
			if w.Code != want {
				t.Fatalf("status = %d, want %d", w.Code, want)
			}
			release, err := custody.Claim()
			if status == 400 || status == 409 || status == 413 {
				if err != nil {
					t.Fatalf("validation rejection retained capacity: %v", err)
				}
				if err := release(); err != nil {
					t.Fatal(err)
				}
			} else if !errors.Is(err, ErrCapacity) {
				t.Fatalf("uncertain rejection released capacity: %v", err)
			}
		})
	}
}
