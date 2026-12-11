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
	"sync"
	"testing"
	"time"
)

type uncertainEngine struct{}

func (uncertainEngine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	return nil, errors.New("lost response")
}

// TestConcurrentServeAndSetCustody pins the handler's concurrency
// contract end to end: net/http dispatches ServeHTTP on many goroutines
// against one handler while a publisher goroutine keeps re-installing
// custody through SetCustody (the atomic holder). Under -race any plain
// field rebind of authority/engine/resource or custody would be flagged;
// every request must still be admitted and dispatched exactly once.
func TestConcurrentServeAndSetCustody(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 8, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	var wg sync.WaitGroup
	const workers, perWorker = 8, 25
	statuses := make([][]int, workers)
	for i := range workers {
		wg.Add(1)
		go func(slot int) {
			defer wg.Done()
			codes := make([]int, 0, perWorker)
			for range perWorker {
				w := httptest.NewRecorder()
				s.ServeHTTP(w, httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)))
				codes = append(codes, w.Code)
			}
			statuses[slot] = codes
		}(i)
	}
	wg.Add(1)
	go func() {
		defer wg.Done()
		for range workers * perWorker {
			if err := s.SetCustody(testCustody{}); err != nil {
				t.Error(err)
				return
			}
		}
	}()
	wg.Wait()
	for _, codes := range statuses {
		if len(codes) != perWorker {
			t.Fatalf("worker recorded %d responses, want %d", len(codes), perWorker)
		}
		for _, code := range codes {
			if code != http.StatusOK {
				t.Fatalf("concurrent find status = %d, want 200", code)
			}
		}
	}
}

// TestNilCollaboratorsFailClosed pins the guards for a handler whose
// authority or engine was never bound: /v1/find must answer the 503
// envelope (never panic on a nil interface call, never serve
// unauthenticated), /healthz with a nil authority likewise, and a nil
// *Service answers 503 rather than crashing the first field read.
func TestNilCollaboratorsFailClosed(t *testing.T) {
	bare := &Service{slots: make(chan struct{}, 1), timeout: time.Second, metrics: &serviceMetrics{requests: map[[2]string]int64{}, buckets: map[[3]interface{}]int64{}, sums: map[[2]string]float64{}, counts: map[[2]string]int64{}, started: time.Now(), now: time.Now}}
	noAuthority := &Service{engine: okEngine{}, resource: "index", slots: make(chan struct{}, 1), timeout: time.Second, metrics: bare.metrics}
	if err := noAuthority.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	noEngine := &Service{authority: authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), resource: "index", slots: make(chan struct{}, 1), timeout: time.Second, metrics: bare.metrics}
	if err := noEngine.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		handler *Service
		path    string
		body    string
		want    int
	}{
		{bare, "/v1/find", `{"query":"ret"}`, http.StatusServiceUnavailable},
		{noAuthority, "/v1/find", `{"query":"ret"}`, http.StatusServiceUnavailable},
		{noAuthority, "/metrics", ``, http.StatusMethodNotAllowed},
		{noEngine, "/v1/find", `{"query":"ret"}`, http.StatusServiceUnavailable},
	} {
		w := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodPost, tc.path, strings.NewReader(tc.body))
		tc.handler.ServeHTTP(w, req)
		if w.Code != tc.want {
			t.Fatalf("%s status = %d body = %s, want %d", tc.path, w.Code, w.Body.String(), tc.want)
		}
		var env map[string]string
		if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil || env["error"] == "" {
			t.Fatalf("%s body %q is not the error envelope", tc.path, w.Body.String())
		}
	}
	var nilService *Service
	w := httptest.NewRecorder()
	nilService.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if w.Code != http.StatusServiceUnavailable {
		t.Fatalf("nil service status = %d, want 503", w.Code)
	}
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
