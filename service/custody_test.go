package service

import (
	"bytes"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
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
	// One backend and one engine for every subtest: the handler reads
	// the status to answer from a per-request variable, never from
	// per-subtest server state, so nine listeners plus nine clients
	// (each with its own transport) bought nothing over one shared pair.
	// Subtests stay sequential (no t.Parallel), so the variable is
	// written before its request and read during it, with no race.
	var backendStatus atomic.Int64
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(int(backendStatus.Load()))
		_, _ = w.Write([]byte(`{"error":"rejected"}`))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	for _, tc := range cases {
		status, want := tc.status, tc.want
		t.Run(strconv.Itoa(status), func(t *testing.T) {
			backendStatus.Store(int64(status))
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

// TestPinnedBatchMultiWaveBytesFollowQueryOrder pins the wave boundary
// of the banded fan-out: every existing order pin uses fewer queries
// than one wave (maxBatchFanOut = 16) with distinct payloads, and the
// 1000-query boundary pin uses identical payloads, so a wave-indexing
// fault at the boundary (wave[i-start] off by one wave, a dropped or
// duplicated 17th entry, completion-order assembly past the first
// wave) passes all of them. Here 18 distinct queries span two waves;
// the backend echoes each query, the envelope is built independently
// in query order, and a per-query counter proves every job ran
// exactly once. The destination bytes are compared whole, so an
// unwritten or doubled entry shows.
func TestPinnedBatchMultiWaveBytesFollowQueryOrder(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const n = 18 // one full wave of 16 plus a short second wave of 2
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("q%02d", i)
	}
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		perQuery[body.Query]++
		mu.Unlock()
		quoted, _ := json.Marshal(body.Query)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	rawQueries, err := json.Marshal(queries)
	if err != nil {
		t.Fatal(err)
	}
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if err != nil {
		t.Fatal(err)
	}
	entries := make([]json.RawMessage, 0, n)
	for _, q := range queries {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		entry, mErr := json.Marshal(map[string]json.RawMessage{"echo": quoted, "query": quoted})
		if mErr != nil {
			t.Fatal(mErr)
		}
		entries = append(entries, entry)
	}
	want, err := json.Marshal(map[string]any{"results": entries})
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("multi-wave batch bytes differ (wave-boundary reorder/drop?):\n got %s\nwant %s", got, want)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(perQuery) != n {
		t.Fatalf("distinct queries dispatched %d, want %d: %v", len(perQuery), n, perQuery)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once: %v", q, perQuery[q], perQuery)
		}
	}
}

// TestPinnedBatchLaterWaveReversedCompletionKeepsQueryOrder pins the
// banded fan-out against completion order past the first wave. The
// reversed-delivery gate in zz_pinned_batch_params_test.go covers one
// full wave plus a size-1 tail, and the multi-wave pin here uses an
// immediate backend whose scheduling may still deliver in order: a
// fan-out that assembled entries (or picked the first fatal error) in
// completion order only after wave 1 -- e.g. a wave-reuse fault where
// wave[i-start] is read after the next wave overwrites the shared
// buffers -- passes both while reordering wave 2. Here 34 distinct
// queries span three waves (16+16+2); wave 2 is held until all 16
// arrive, then released last-to-first (earlier queries sleep longest),
// so wave-2 goroutines finish in reverse query order deterministically.
// Every job must run exactly once, the bytes must equal the
// independently built query-order envelope, and wave-2 completions
// must really be out of order (else the test compared in-order
// delivery with itself).
func TestPinnedBatchLaterWaveReversedCompletionKeepsQueryOrder(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const n = 2*maxBatchFanOut + 2 // waves: 16, 16, 2
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("w%02d", i)
	}
	indexOf := make(map[string]int, n)
	for i, q := range queries {
		indexOf[q] = i
	}
	var mu sync.Mutex
	perQuery := make(map[string]int, n)
	var completionOrder []int
	wave2Arrived := 0
	wave2Gate := make(chan struct{})
	wave2GateClosed := false
	// wave2Turn[idx] is closed when idx may record its completion:
	// the last wave-2 query first, each completion releasing the next
	// lower idx. A sleep-based reverse order only usually reverses
	// under load (a late-scheduled goroutine can still record early),
	// letting the disorder assertion pass or flake on timing instead
	// of proving the fan-out. Closing per-query channels cannot lose
	// a token the way a shared token channel can.
	wave2Turn := make(map[int]chan struct{}, maxBatchFanOut)
	for idx := maxBatchFanOut; idx < 2*maxBatchFanOut; idx++ {
		wave2Turn[idx] = make(chan struct{})
	}
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		idx, ok := indexOf[body.Query]
		if !ok {
			t.Errorf("unexpected query %q", body.Query)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		inWave2 := idx >= maxBatchFanOut && idx < 2*maxBatchFanOut
		if inWave2 {
			mu.Lock()
			perQuery[body.Query]++
			wave2Arrived++
			if wave2Arrived == maxBatchFanOut && !wave2GateClosed {
				wave2GateClosed = true
				close(wave2Gate)
				// Seed the reverse chain: the last wave-2 query goes first.
				close(wave2Turn[2*maxBatchFanOut-1])
			}
			mu.Unlock()
			// Bounded waits: an unbounded <-wave2Gate deadlocks the
			// whole test binary (backend handlers never return, so
			// Close blocks) if the fan-out stops dispatching a wave
			// it already counted, and a deadlock reports no failure.
			select {
			case <-wave2Gate:
			case <-time.After(30 * time.Second):
				mu.Lock()
				arrived := wave2Arrived
				mu.Unlock()
				t.Errorf("wave-2 gate never opened after %d arrivals", arrived)
				w.WriteHeader(http.StatusInternalServerError)
				return
			}
			select {
			case <-wave2Turn[idx]:
			case <-time.After(30 * time.Second):
				t.Errorf("wave-2 turn for idx %d never opened", idx)
				w.WriteHeader(http.StatusInternalServerError)
				return
			}
		} else {
			mu.Lock()
			perQuery[body.Query]++
			mu.Unlock()
		}
		mu.Lock()
		completionOrder = append(completionOrder, idx)
		if inWave2 && idx > maxBatchFanOut {
			// Release the next lower wave-2 query now that this
			// completion is recorded, keeping completionOrder
			// strictly reverse within wave 2.
			close(wave2Turn[idx-1])
		}
		mu.Unlock()
		quoted, _ := json.Marshal(body.Query)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	rawQueries, err := json.Marshal(queries)
	if err != nil {
		t.Fatal(err)
	}
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if err != nil {
		t.Fatal(err)
	}
	entries := make([]json.RawMessage, 0, n)
	for _, q := range queries {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		entry, mErr := json.Marshal(map[string]json.RawMessage{"echo": quoted, "query": quoted})
		if mErr != nil {
			t.Fatal(mErr)
		}
		entries = append(entries, entry)
	}
	want, err := json.Marshal(map[string]any{"results": entries})
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("later-wave reversed batch bytes differ from query order:\n got %s\nwant %s", got, want)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(perQuery) != n {
		t.Fatalf("distinct queries dispatched %d, want %d: %v", len(perQuery), n, perQuery)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once: %v", q, perQuery[q], perQuery)
		}
	}
	// The disorder must be real in wave 2 specifically: its
	// completions are not in query order, else this test never
	// exercised out-of-order delivery past the first wave.
	var wave2 []int
	for _, idx := range completionOrder {
		if idx >= maxBatchFanOut && idx < 2*maxBatchFanOut {
			wave2 = append(wave2, idx)
		}
	}
	if len(wave2) != maxBatchFanOut {
		t.Fatalf("wave-2 completions = %v, want %d entries", wave2, maxBatchFanOut)
	}
	sorted := true
	for i := 1; i < len(wave2); i++ {
		if wave2[i] < wave2[i-1] {
			sorted = false
		}
	}
	if sorted {
		t.Fatalf("wave-2 completions arrived in query order %v; reverse delivery never exercised", wave2)
	}
}

// TestPinnedBatchFirstWaveFatalStopsLaterWaves pins the banded fan-out
// against the one-thread (serial) order when a fatal error lands in an
// early wave: the serial loop returns at the fatal query and never
// dispatches the rest, so the banded form must stop dispatching after
// the first wave holding a fatal error (first such error in query
// order, no bytes), exactly as pinned_engine.go documents. The tail-
// wave fatal pin cannot see a fault here: its fatal sits in the last
// wave, where every query is already dispatched, so removing the
// early return after the joined errs (or checking errs only after
// appending entries) passes it while wave 2+ jobs still run -- waste
// the serial form never spends, and a side-effecting backend sees
// queries the one-thread contract says were never sent. Distinct
// queries span two waves; the fatal is mid-wave-1 with another fatal
// later in the same wave, so the returned error must be the first in
// query order, all 16 wave-1 jobs must run exactly once, and no
// wave-2 query may be dispatched at all.
func TestPinnedBatchFirstWaveFatalStopsLaterWaves(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const n = maxBatchFanOut + 2 // one full wave before wave 2, plus a short wave 2
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("q%02d", i)
	}
	queries[3] = "boom-first"
	queries[10] = "boom-second"
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		perQuery[body.Query]++
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		if body.Query == "boom-first" || body.Query == "boom-second" {
			w.WriteHeader(http.StatusInternalServerError)
			_, _ = w.Write([]byte(`{"error":"engine exploded on ` + body.Query + `"}`))
			return
		}
		quoted, _ := json.Marshal(body.Query)
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	rawQueries, err := json.Marshal(queries)
	if err != nil {
		t.Fatal(err)
	}
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if err == nil || len(got) != 0 {
		t.Fatalf("first-wave fatal batch: bytes=%s err=%v, want 0 bytes and fatal error", got, err)
	}
	if !strings.Contains(err.Error(), "engine exploded on boom-first") {
		t.Fatalf("fatal error = %v, want the first fatal in query order (boom-first)", err)
	}
	mu.Lock()
	defer mu.Unlock()
	for i, q := range queries {
		want := 0
		if i < maxBatchFanOut {
			want = 1 // every wave-1 job runs exactly once, fatal or not
		}
		if perQuery[q] != want {
			t.Fatalf("query %q (index %d) dispatched %d times, want %d: %v", q, i, perQuery[q], want, perQuery)
		}
	}
	if len(perQuery) != maxBatchFanOut {
		t.Fatalf("distinct queries dispatched %d, want %d (wave 1 only): %v", len(perQuery), maxBatchFanOut, perQuery)
	}
}

// TestPinnedBatchShortSingleWaveMatchesSerialFindBytes pins the
// short-batch shape of the banded fan-out against the one-thread
// (serial) reference: one and two distinct queries (a single short
// wave, fewer rows than bands) must produce the same envelope bytes
// as joining the serial Find entries in query order. A short-wave
// fault (a spare wave slot appended from a stale entry, the sole
// entry dropped, or entries assembled in completion order inside
// the only wave) passes the full-wave pins above, whose faults are
// wave-boundary shaped, and the duplicate-occurrence pin in
// service_test.go, whose batch spans a full wave plus a tail.
// Expected entries come from the scalar Find path, never from
// FindBatch, with the envelope built independently in query order.
func TestPinnedBatchShortSingleWaveMatchesSerialFindBytes(t *testing.T) {
	pin := strings.Repeat("a", 64)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		quoted, _ := json.Marshal(body.Query)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	for _, queries := range [][]string{{"only-one"}, {"short-a", "short-b"}} {
		entries := make([]json.RawMessage, 0, len(queries))
		for _, q := range queries {
			quoted, mErr := json.Marshal(q)
			if mErr != nil {
				t.Fatal(mErr)
			}
			single, mErr := engine.Find(context.Background(), json.RawMessage(`{"query":`+string(quoted)+`}`))
			if mErr != nil {
				t.Fatalf("serial Find for %q: %v", q, mErr)
			}
			var result map[string]json.RawMessage
			if mErr := json.Unmarshal(single, &result); mErr != nil {
				t.Fatalf("serial Find result for %q: %v", q, mErr)
			}
			if string(result["echo"]) != string(quoted) {
				t.Fatalf("serial reference for %q returned %s (fixture does not echo)", q, single)
			}
			result["query"] = quoted
			entry, mErr := json.Marshal(result)
			if mErr != nil {
				t.Fatal(mErr)
			}
			entries = append(entries, entry)
		}
		want, err := json.Marshal(map[string]any{"results": entries})
		if err != nil {
			t.Fatal(err)
		}
		rawQueries, err := json.Marshal(queries)
		if err != nil {
			t.Fatal(err)
		}
		got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
		if err != nil {
			t.Fatalf("short batch %v: %v", queries, err)
		}
		if !bytes.Equal(got, want) {
			t.Fatalf("short batch %v bytes differ from serial Find order:\n got %s\nwant %s", queries, got, want)
		}
	}
}

// A nil or zero-value TokenAuthority has no credential: it must deny
// (never panic per handler goroutine, never allow the all-zero token
// against an empty resource).
// TestPinnedBatchRepeatedQueryOccurrencesMatchSerialFindBytes pins
// repeated occurrences of one query inside a single wave: the
// distinct-query pins above key their per-query dispatch counts by
// query text, so a fan-out that memoized by text or appended one
// entry per distinct query while crediting every occurrence would
// keep the echoed query -- and the distinct count -- right while
// dropping or sharing later occurrences. Here one query repeats at
// positions 0, 2 and 4 around a different query; expected entries
// come from the scalar Find path per occurrence, the envelope is
// built independently in query order, and the backend counts every
// dispatch occurrence (the repeated query exactly three times per
// batched call).
func TestPinnedBatchRepeatedQueryOccurrencesMatchSerialFindBytes(t *testing.T) {
	pin := strings.Repeat("a", 64)
	queries := []string{"repeat-q", "other-q", "repeat-q", "other-q", "repeat-q"}
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		perQuery[body.Query]++
		mu.Unlock()
		quoted, _ := json.Marshal(body.Query)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	entries := make([]json.RawMessage, 0, len(queries))
	for _, q := range queries {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		single, mErr := engine.Find(context.Background(), json.RawMessage(`{"query":`+string(quoted)+`}`))
		if mErr != nil {
			t.Fatalf("serial Find for %q: %v", q, mErr)
		}
		var result map[string]json.RawMessage
		if mErr := json.Unmarshal(single, &result); mErr != nil {
			t.Fatalf("serial Find result for %q: %v", q, mErr)
		}
		if string(result["echo"]) != string(quoted) {
			t.Fatalf("serial reference for %q returned %s (fixture does not echo)", q, single)
		}
		result["query"] = quoted
		entry, mErr := json.Marshal(result)
		if mErr != nil {
			t.Fatal(mErr)
		}
		entries = append(entries, entry)
	}
	want, err := json.Marshal(map[string]any{"results": entries})
	if err != nil {
		t.Fatal(err)
	}
	mu.Lock()
	for q := range perQuery {
		delete(perQuery, q)
	}
	mu.Unlock()
	rawQueries, err := json.Marshal(queries)
	if err != nil {
		t.Fatal(err)
	}
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if err != nil {
		t.Fatalf("repeated-query batch: %v", err)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("repeated-query batch bytes differ from serial Find order:\n got %s\nwant %s", got, want)
	}
	mu.Lock()
	defer mu.Unlock()
	for q, wantCount := range map[string]int{"repeat-q": 3, "other-q": 2} {
		if perQuery[q] != wantCount {
			t.Fatalf("query %q dispatched %d times, want %d (every occurrence exactly once): %v", q, perQuery[q], wantCount, perQuery)
		}
	}
}

// TestDecodeLowerHex32MatchesEncodingHexOracle pins every
// decodeLowerHex32 lane (both nibbles of every byte, all 256 byte
// values) to encoding/hex, the scalar oracle the byte lane must
// match bit-for-bit. The end-to-end Allow/NewTokenAuthority tests
// cannot see a nibble-constant fault (e.g. 'a' decoding to 9 or 11
// instead of 10): constructor and Allow share decodeLowerHex32, so a
// wrong constant collides with itself and the same credential still
// admits while every other spelling of that byte (the oracle's) is
// refused. Only a direct oracle compare catches it. Every byte lane
// is asserted, and every non-lowercase-hex input must refuse: all
// 256 single-byte values in each nibble position outside
// 0-9a-f, wrong lengths, and uppercase spellings.
func TestDecodeLowerHex32MatchesEncodingHexOracle(t *testing.T) {
	for b := 0; b < 256; b++ {
		text := fmt.Sprintf("%02x%02x", b, 255-b) + strings.Repeat("00", 30)
		got, ok := decodeLowerHex32(text)
		if !ok {
			t.Fatalf("decodeLowerHex32(%q) refused, want ok", text)
		}
		want, err := hex.DecodeString(text)
		if err != nil {
			t.Fatal(err)
		}
		if !bytes.Equal(got[:], want) {
			t.Fatalf("decodeLowerHex32(%q) = %x, want hex oracle %x", text, got, want)
		}
		hi, okHi := lowerHexVal(text[0])
		lo, okLo := lowerHexVal(text[1])
		if !okHi || !okLo || got[0] != byte(b) || hi<<4|lo != byte(b) {
			t.Fatalf("byte %02x nibble lanes hi=%d lo=%d decoded=%02x", b, hi, lo, got[0])
		}
	}
	const digits = "0123456789abcdef"
	for i := 0; i < 16; i++ {
		for pos := 0; pos < 32; pos++ {
			buf := []byte(strings.Repeat("0", 64))
			buf[pos] = digits[i]
			got, ok := decodeLowerHex32(string(buf))
			if !ok {
				t.Fatalf("digit %q at pos %d refused", digits[i], pos)
			}
			byteIdx, nibble := pos/2, pos%2
			wantByte := byte(i << 4)
			if nibble == 1 {
				wantByte = byte(i)
			}
			for j := range got {
				want := byte(0)
				if j == byteIdx {
					want = wantByte
				}
				if got[j] != want {
					t.Fatalf("digit %q at pos %d: byte %d = %02x, want %02x", digits[i], pos, j, got[j], want)
				}
			}
		}
		if v, ok := lowerHexVal(digits[i]); !ok || v != byte(i) {
			t.Fatalf("lowerHexVal(%q) = %d,%v, want %d,true", digits[i], v, ok, i)
		}
	}
	for b := 0; b < 256; b++ {
		c := byte(b)
		if ('0' <= c && c <= '9') || ('a' <= c && c <= 'f') {
			continue
		}
		for _, text := range []string{
			string([]byte{c}) + strings.Repeat("0", 63),
			strings.Repeat("0", 63) + string([]byte{c}),
			strings.Repeat("0", 31) + string([]byte{c}) + strings.Repeat("0", 32),
		} {
			if _, ok := decodeLowerHex32(text); ok {
				t.Fatalf("decodeLowerHex32(%q) accepted non-hex byte %02x", text, c)
			}
			if _, ok := lowerHexVal(c); ok {
				t.Fatalf("lowerHexVal(%02x) accepted, want refuse", c)
			}
		}
	}
	for _, bad := range []string{
		"", strings.Repeat("0", 63), strings.Repeat("0", 65),
		strings.Repeat("A", 64), strings.Repeat("F", 64), "AB" + strings.Repeat("0", 62),
	} {
		if _, ok := decodeLowerHex32(bad); ok {
			t.Fatalf("decodeLowerHex32(%q) accepted, want refuse", bad)
		}
	}
	for _, probe := range []string{
		strings.Repeat("a1", 32),
		strings.Repeat("9a", 32),
		"0123456789abcdef" + strings.Repeat("0123456789abcdef", 3),
	} {
		raw, err := hex.DecodeString(probe)
		if err != nil {
			t.Fatal(err)
		}
		auth := &TokenAuthority{resource: "index"}
		copy(auth.token[:], raw)
		if got, err := auth.Allow(context.Background(), "Bearer "+probe, "index", "query"); err != nil || !got {
			t.Fatalf("oracle-stored authority refuses its own credential %q: %v,%v", probe, got, err)
		}
		off := []byte(probe)
		if off[0] == '0' {
			off[0] = '1'
		} else {
			off[0] = '0'
		}
		if got, err := auth.Allow(context.Background(), "Bearer "+string(off), "index", "query"); err != nil || got {
			t.Fatalf("oracle-stored authority admits one-nibble-off credential %q: %v,%v", off, got, err)
		}
	}
}

func TestTokenAuthorityNilAndZeroDeny(t *testing.T) {
	zeroToken := "Bearer " + strings.Repeat("00", 32)
	var nilAuth *TokenAuthority
	if got, err := nilAuth.Allow(context.Background(), zeroToken, "", "query"); err != nil || got {
		t.Fatalf("nil authority Allow = %v, %v; want deny", got, err)
	}
	zero := &TokenAuthority{}
	if got, err := zero.Allow(context.Background(), zeroToken, "", "query"); err != nil || got {
		t.Fatalf("zero authority Allow = %v, %v; want deny", got, err)
	}
}
