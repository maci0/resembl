package service

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"reflect"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type authFunc func(context.Context, string, string, string) (bool, error)

func (f authFunc) Allow(c context.Context, a, r, v string) (bool, error) { return f(c, a, r, v) }

type testCustody struct{}

func (testCustody) Claim() (func() error, error) { return func() error { return nil }, nil }

func TestBusyAnswers429WithRetryAfter(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	// Exhaust the single slot, then a second concurrent request is refused
	// as overloaded (429 + Retry-After), not as an unavailable service.
	s.slots <- struct{}{}
	defer func() { <-s.slots }()
	w := httptest.NewRecorder()
	s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if w.Code != http.StatusTooManyRequests {
		t.Fatalf("busy gave %d, want 429", w.Code)
	}
	if got := w.Header().Get("Retry-After"); got != "1" {
		t.Fatalf("Retry-After %q, want 1", got)
	}
	var env map[string]string
	if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil || env["error"] != "busy" {
		t.Fatalf("busy envelope differs: %s", w.Body.String())
	}
}

func TestBoundaryAndLocalAdapter(t *testing.T) {
	var calls atomic.Int32
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		if r.URL.Path != "/find" {
			t.Errorf("path %s", r.URL.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"lsh_candidates":1,"matches":[]}`))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	auth := authFunc(func(_ context.Context, token, resource, verb string) (bool, error) {
		if token == "unavailable" {
			return false, errors.New("down")
		}
		return token == "Bearer valid" && resource == "tenant/project/index" && verb == "query", nil
	})
	s, err := New(auth, engine, "tenant/project/index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		token, body string
		want        int
	}{{"", `{"query":"ret"}`, 403}, {"unavailable", `{"query":"ret"}`, 503}, {"Bearer valid", `{"query":" "}`, 400}, {"Bearer valid", `{"query":"ret"}`, 200}} {
		req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(tc.body))
		req.Header.Set("Authorization", tc.token)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != tc.want {
			t.Fatalf("got %d want %d", w.Code, tc.want)
		}
		if tc.want == 200 && !json.Valid(w.Body.Bytes()) {
			t.Fatal("invalid result")
		}
	}
	if got := calls.Load(); got != 1 {
		t.Fatalf("backend calls %d", got)
	}
	if _, err = NewLocalEngine("https://example.test"); err == nil {
		t.Fatal("accepted remote engine")
	}
}

func TestActualWarmEngine(t *testing.T) {
	endpoint := os.Getenv("RESEMBL_TEST_ENGINE_URL")
	if endpoint == "" {
		t.Skip("set RESEMBL_TEST_ENGINE_URL to a disposable warm engine")
	}
	engine, err := NewLocalEngine(endpoint)
	if err != nil {
		t.Fatal(err)
	}
	result, err := engine.Find(context.Background(), json.RawMessage(`{"query":"mov eax, 1; ret"}`))
	if err != nil {
		t.Fatal(err)
	}
	var body struct {
		Matches []json.RawMessage `json:"matches"`
	}
	if json.Unmarshal(result, &body) != nil || body.Matches == nil {
		t.Fatalf("unexpected real engine response: %s", result)
	}
	batch, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":["mov eax, 1; ret"]}`))
	if err != nil {
		t.Fatal(err)
	}
	var grouped struct {
		Results []json.RawMessage `json:"results"`
	}
	if json.Unmarshal(batch, &grouped) != nil || len(grouped.Results) != 1 {
		t.Fatalf("unexpected batch response: %s", batch)
	}
}

type timedEngine struct{}

func (timedEngine) Find(ctx context.Context, _ json.RawMessage) (json.RawMessage, error) {
	<-ctx.Done()
	return nil, ctx.Err()
}
func TestUncertainTimeoutQuarantinesCapacity(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), timedEngine{}, "index", 1, 10*time.Millisecond)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	// First request times out mid-dispatch and quarantines the slot (503);
	// the second is refused as overloaded (429) while the slot is held.
	for i, want := range []int{http.StatusServiceUnavailable, http.StatusTooManyRequests} {
		w := httptest.NewRecorder()
		s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
		if w.Code != want {
			t.Fatalf("request %d: got %d, want %d", i, w.Code, want)
		}
	}
	if len(s.slots) != 1 {
		t.Fatal("uncertain execution released capacity")
	}
}

func TestPinnedAdapterRequiresExactSnapshot(t *testing.T) {
	pin := strings.Repeat("a", 64)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/find-pinned" {
			t.Errorf("wrong path %s", r.URL.Path)
		}
		var body map[string]any
		if json.NewDecoder(r.Body).Decode(&body) != nil || body["index_sha256"] != pin {
			t.Error("missing pin")
		}
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	result, err := engine.Find(context.Background(), json.RawMessage(`{"query":"ret"}`))
	if err != nil || !json.Valid(result) {
		t.Fatalf("%s %v", result, err)
	}
	if _, err = NewPinnedSQLiteEngine(backend.URL, "bad", pin, "generation"); err == nil {
		t.Fatal("bad pin accepted")
	}
}

func TestRealPinnedEngineWithAuthorityBoundary(t *testing.T) {
	endpoint, index, artifact, generation := os.Getenv("RESEMBL_TEST_ENGINE_URL"), os.Getenv("RESEMBL_TEST_INDEX"), os.Getenv("RESEMBL_TEST_ARTIFACT"), os.Getenv("RESEMBL_TEST_GENERATION")
	if endpoint == "" || index == "" || artifact == "" || generation == "" {
		t.Skip("real pinned engine fixture not configured")
	}
	engine, err := NewPinnedSQLiteEngine(endpoint, index, artifact, generation)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "fixture", 1, 30*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 200 || !json.Valid(w.Body.Bytes()) {
		t.Fatalf("real pinned query: %d %s", w.Code, w.Body.String())
	}
	local, err := NewLocalEngine(endpoint)
	if err != nil {
		t.Fatal(err)
	}
	defer local.CloseIdleConnections()
	var expected any
	if err := json.Unmarshal([]byte(`{"results":[{"query":"ret","lsh_candidates":0,"matches":[]},{"query":7,"error":"query must be a string"},{"query":"nop","lsh_candidates":0,"matches":[]}]}`), &expected); err != nil {
		t.Fatal(err)
	}
	for _, candidate := range []struct {
		name   string
		engine Engine
	}{{"local", local}, {"pinned", engine}} {
		handler, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), candidate.engine, "fixture", 1, 30*time.Second)
		if err != nil {
			t.Fatal(err)
		}
		if err := handler.SetCustody(testCustody{}); err != nil {
			t.Fatal(err)
		}
		front := httptest.NewServer(handler)
		t.Cleanup(front.Close)
		response, err := http.Post(front.URL+"/v1/find-batch", "application/json", strings.NewReader(`{"queries":["ret",7,"nop"]}`))
		if err != nil {
			t.Fatal(err)
		}
		var actual any
		err = json.NewDecoder(response.Body).Decode(&actual)
		_ = response.Body.Close()
		if err != nil || response.StatusCode != http.StatusOK || !reflect.DeepEqual(actual, expected) {
			t.Fatalf("%s batch: status=%d body=%v err=%v, want %v", candidate.name, response.StatusCode, actual, err, expected)
		}
		response, err = http.Post(front.URL+"/v1/find-batch", "application/json", strings.NewReader(`{"queries":["ret",7,"nop"],"top_n":0}`))
		if err != nil {
			t.Fatal(err)
		}
		var refusal map[string]string
		err = json.NewDecoder(response.Body).Decode(&refusal)
		_ = response.Body.Close()
		if err != nil || response.StatusCode != http.StatusBadRequest || refusal["error"] != "top_n must be at least 1" {
			t.Fatalf("%s parameter refusal: status=%d body=%v err=%v", candidate.name, response.StatusCode, refusal, err)
		}
		for _, noQuery := range []struct{ body, expected string }{
			{`{"queries":[],"top_n":0}`, `{"results":[]}`},
			{`{"queries":[7],"top_n":0}`, `{"results":[{"query":7,"error":"query must be a string"}]}`},
		} {
			response, err = http.Post(front.URL+"/v1/find-batch", "application/json", strings.NewReader(noQuery.body))
			if err != nil {
				t.Fatal(err)
			}
			err = json.NewDecoder(response.Body).Decode(&actual)
			_ = response.Body.Close()
			status := http.StatusOK
			want := noQuery.expected
			if candidate.name == "local" {
				status = http.StatusBadRequest
				want = `{"error":"top_n must be at least 1"}`
			}
			var expectedNoQuery any
			if parseErr := json.Unmarshal([]byte(want), &expectedNoQuery); parseErr != nil {
				t.Fatal(parseErr)
			}
			if err != nil || response.StatusCode != status || !reflect.DeepEqual(actual, expectedNoQuery) {
				t.Fatalf("%s no-query batch: status=%d body=%v err=%v, want %d %v", candidate.name, response.StatusCode, actual, err, status, expectedNoQuery)
			}
		}
	}

	stale, err := NewPinnedSQLiteEngine(endpoint, index, artifact, "stale")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = stale.Find(context.Background(), json.RawMessage(`{"query":"ret"}`)); err == nil {
		t.Fatal("stale generation accepted")
	}
	wrong, err := NewPinnedSQLiteEngine(endpoint, strings.Repeat("0", 64), artifact, generation)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = wrong.Find(context.Background(), json.RawMessage(`{"query":"ret"}`)); err == nil {
		t.Fatal("wrong index accepted")
	}
}

func TestCancelledBeforeDispatchReleasesInMemorySlot(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), timedEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{}`)).WithContext(ctx)
	s.ServeHTTP(httptest.NewRecorder(), req)
	if len(s.slots) != 0 {
		t.Fatal("undispatched request retained in-memory capacity")
	}
}

func TestBatchOnPinnedEngineUsesPinnedPath(t *testing.T) {
	pin := strings.Repeat("a", 64)
	engine, err := NewPinnedSQLiteEngine("http://127.0.0.1:1", pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	handler, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = handler.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	request := httptest.NewRequest(http.MethodPost, "/v1/find-batch", strings.NewReader(`{"queries":["ret"]}`))
	recorder := httptest.NewRecorder()
	handler.ServeHTTP(recorder, request)
	if recorder.Code != http.StatusServiceUnavailable {
		t.Fatalf("status %d, want 503 (engine unreachable)", recorder.Code)
	}
}

// TestPinnedBatchFanOutSpansWavesInQueryOrder pins the banded fan-out
// across a wave boundary: more queries than maxBatchFanOut must come
// back exactly once, in query order, byte-for-byte, with every job
// dispatched exactly once. The single-wave tests (3 queries) cannot
// see a wave-index fault (wave[i] instead of wave[i-start], a second
// wave overwriting the first, an off-by-one end) because one wave
// makes start always 0; 2*maxBatchFanOut+1 queries force three waves
// (full, full, short tail) so a boundary fault changes the bytes.
// Distinct echo payloads keep a reordered, duplicated or dropped
// entry visible; expected bytes are built independently of FindBatch.
// The handler also witnesses the wave bound: the first wave is held
// blocked in the backend while the test observes whether any later
// handler enters -- that entry proves an unbounded fan-out, which
// byte/order equality alone passes.
func TestPinnedBatchFanOutSpansWavesInQueryOrder(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const n = 2*maxBatchFanOut + 1
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("q%02d", i)
	}
	var calls atomic.Int64
	// Wave-bound witness. The first maxBatchFanOut handlers block
	// until the test releases them; a later handler entering while
	// any of those is still blocked proves the dispatcher did not
	// wait for its wave (unbounded fan-out). A correct dispatcher
	// cannot enter a later handler early: it joins the wave before
	// dispatching the next. A peak-in-flight counter cannot show
	// this reliably -- at handler entry it also counts the previous
	// wave's handlers that have responded but not yet returned, so
	// it races around the bound either way.
	var entered atomic.Int64
	// firstWaveEntered fires when the first wave is fully entered;
	// the test goroutine then holds it blocked until the dispatcher
	// has had its chance to (incorrectly) dispatch more, records
	// whether any later handler entered, and only then releases.
	// The release lives in the test, not in a handler, so entrants
	// cannot release each other before a later dispatch is seen.
	// Held handlers must NOT also self-release on a wall timeout:
	// each handler's 2s After started at its own entry, so a wave
	// entered early and observed late (the test waits 2s for a full
	// wave on a loaded GOMAXPROCS=1 runner) self-released before the
	// test's close, letting a correct dispatcher dispatch wave 2
	// into the witness window and fail an unchanged build. The only
	// timeout is the test's own outcome wait below, which is the
	// gate that refuses a never-released wave.
	firstWaveEntered := make(chan struct{})
	releaseFirstWave := make(chan struct{})
	var enteredOnce sync.Once
	// advancedEntered fires when a handler past the first wave
	// enters while the first wave is still held. Signalled from the
	// handler itself (after the peak update) so the test wakes on
	// the event instead of polling the peak after a fixed sleep --
	// a poll after 100ms could read the peak before a slow
	// unbounded dispatcher scheduled its next dispatch and pass it.
	advancedEntered := make(chan struct{})
	var advancedOnce sync.Once
	var maxEntered atomic.Int64
	// advancedWhileHeld records a past-bound entry that observed the
	// first wave still held. The peak sampled after the bounded window
	// misses an entrant that lands between that sample and the release
	// close below (its CAS raises maxEntered after the load, and the
	// stale sampled value is what the verdict reads); this flag, set by
	// the entrant itself from the release state it observes, survives
	// that gap. The test stores releaseSeen before closing
	// releaseFirstWave: a correct dispatcher's wave-2 handlers enter
	// only after the wave-1 handlers return through that close, so
	// their load observes true (happens-before via the channel) and
	// never records; an entrant admitted while the wave is held loads
	// false and records before the verdict can miss it.
	var releaseSeen atomic.Bool
	var advancedWhileHeld atomic.Bool
	// heldPeak is the in-flight count a past-bound entrant itself
	// observed while the first wave was still held (before the test
	// released it). Sampled by the entrant at entry, it survives the
	// gap the peak sampled before release cannot: an entrant that
	// lands after the 100ms bounded window below (a dispatcher whose
	// extra dispatch was merely slow to schedule on a loaded runner)
	// still records the overlap it entered under, and the verdict
	// after the outcome read sees it. Zero means no past-bound
	// entrant observed a held wave.
	var heldPeak atomic.Int64
	var perQueryMu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		nth := entered.Add(1)
		for {
			seen := maxEntered.Load()
			if nth <= seen || maxEntered.CompareAndSwap(seen, nth) {
				break
			}
		}
		if nth > maxBatchFanOut {
			if !releaseSeen.Load() {
				advancedWhileHeld.Store(true)
				for {
					seen := heldPeak.Load()
					if nth <= seen || heldPeak.CompareAndSwap(seen, nth) {
						break
					}
				}
			}
			advancedOnce.Do(func() { close(advancedEntered) })
			// Hold an early entrant on the same release as wave 1.
			// Signalling alone let its handler return, its result
			// join the envelope, and FindBatch complete inside the
			// bounded window below, while the verdict still read
			// the peak/flag sampled around that window: an
			// unbounded dispatcher whose extra dispatch landed
			// just after the window (or raced the flag store)
			// recorded no violation and passed (planted fault:
			// fan-out buffers sized to len(queries) passed green).
			// Blocking here makes the violation itself wait: the
			// entrant cannot complete, and the outcome read below
			// happens-before the peak/flag verdict, so by then
			// every early entrant has published. A correct
			// dispatcher never admits one while held, so this
			// wait never runs on the correct path.
			if !releaseSeen.Load() {
				<-releaseFirstWave
			}
		}
		if nth <= maxBatchFanOut {
			if nth == maxBatchFanOut {
				enteredOnce.Do(func() { close(firstWaveEntered) })
			}
			// Hold the first wave until the test releases it. No
			// per-handler timeout: see the witness comment above --
			// a handler-side After races the test's own release and
			// false-fails a correct dispatcher under load. If the
			// test never releases (first wave never fills), the
			// outcome wait below fails the run instead of hanging.
			<-releaseFirstWave
		}
		perQueryMu.Lock()
		perQuery[body.Query]++
		perQueryMu.Unlock()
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
	// Run the batch in the background: the first wave blocks in the
	// backend until released below, so FindBatch cannot return until
	// then (a correct dispatcher), or returns having dispatched
	// later waves early (an unbounded one).
	type batchOutcome struct {
		got []byte
		err error
	}
	outcome := make(chan batchOutcome, 1)
	go func() {
		got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
		outcome <- batchOutcome{got, err}
	}()
	// Wait for the first wave to be fully entered, then wait to be
	// told a later handler entered (the handler signals
	// advancedEntered itself, after its peak CAS) or a bounded
	// window elapses. Proving the negative ("no later handler
	// enters while the wave is held") inherently needs the bounded
	// window on the correct path; the entry signal makes a
	// violation inside the window wake this goroutine at once with
	// the peak already published, instead of leaving detection to
	// a peak sampled after a fixed sleep that could read before
	// an entrant's CAS loop completed. On a correct dispatcher
	// nothing further enters in the window and maxEntered stays
	// at the bound. The window must provably run with the wave
	// held: if the first wave never fills (a dispatcher that
	// under-dispatches, a starved GOMAXPROCS=1 runner), releasing
	// anyway and letting byte/count checks pass would judge this
	// gate on a wave bound that was never witnessed -- a run
	// that did not do the work, accepted as a pass. Refuse it
	// instead: release so the outcome wait cannot hang, then
	// fail loud. The named skip lane for a runner that cannot
	// fill a wave is a skip, never a pass over an unwitnessed
	// bound.
	select {
	case <-firstWaveEntered:
	case <-time.After(2 * time.Second):
		releaseSeen.Store(true)
		close(releaseFirstWave)
		select {
		case <-outcome:
		case <-time.After(10 * time.Second):
		}
		t.Fatal("first wave never fully entered within 2s: wave-bound witness never ran; refusing a verdict over an unwitnessed bound")
	}
	select {
	case <-advancedEntered:
	case <-time.After(100 * time.Millisecond):
	}
	overlapPeak := maxEntered.Load()
	releaseSeen.Store(true)
	close(releaseFirstWave)
	var got []byte
	select {
	case res := <-outcome:
		got, err = res.got, res.err
	case <-time.After(10 * time.Second):
		t.Fatal("FindBatch did not return after first wave released")
	}
	if err != nil {
		t.Fatal(err)
	}
	entries := make([]json.RawMessage, 0, len(queries))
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
		t.Fatalf("multi-wave batch bytes differ (wave boundary reorder/drop/duplicate):\n got %s\nwant %s", got, want)
	}
	if gotCalls := calls.Load(); gotCalls != int64(n) {
		t.Fatalf("backend calls = %d, want %d (every job exactly once)", gotCalls, n)
	}
	// The wave bound: while the first wave was held blocked, no
	// later handler entered. An entered count below the bound would
	// mean the witness never ran (handler unreachable behind an
	// error path), so it fails rather than passing.
	if entered.Load() != int64(n) {
		t.Fatalf("backend handlers entered %d times, want %d (witness did not run)", entered.Load(), n)
	}
	if overlapPeak > maxBatchFanOut {
		t.Fatalf("fan-out entered %d handlers while first wave blocked, exceeds wave bound %d", overlapPeak, maxBatchFanOut)
	}
	// The sampled peak above can miss an entrant that landed between
	// the sample and the release close; the entrant-recorded flag
	// cannot (it is set from the release state the entrant itself
	// observed, before any verdict read). Either witness failing
	// refuses the pass: a past-bound entry while the wave was held is
	// unbounded fan-out however the peak sampling raced it.
	if advancedWhileHeld.Load() {
		t.Fatalf("handler entered past wave bound %d while first wave was held (entrant-recorded witness)", maxBatchFanOut)
	}
	// Post-outcome re-read: every handler returned before the outcome
	// arrived, so this witness cannot miss a late entrant now. A
	// past-bound entrant still records heldPeak > bound even when it
	// entered after the pre-release peak sample but before release.
	// (The cumulative maxEntered is not re-read here: waves 2-3 after
	// release legitimately raise it past the bound.)
	if held := heldPeak.Load(); held > maxBatchFanOut {
		t.Fatalf("handler entered past wave bound %d while first wave was held (entrant-sampled peak %d)", maxBatchFanOut, held)
	}
	perQueryMu.Lock()
	defer perQueryMu.Unlock()
	if len(perQuery) != n {
		t.Fatalf("distinct queries dispatched %d, want %d", len(perQuery), n)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once", q, perQuery[q])
		}
	}
}

// TestPinnedBatchDuplicateQueriesDispatchEachOccurrence pins the
// banded fan-out's identity contract at a shape the distinct-query
// tests cannot reach: when one query text repeats across bands (and
// across a wave boundary), each occurrence is its own job. The
// envelope must carry one entry per occurrence in query order,
// byte-for-byte, and the backend must see every occurrence exactly
// once -- a fan-out deduped by query text (a map keyed on the query,
// or a wave slot reused for a repeated text) would collapse the
// repeats into fewer backend calls while the distinct-query shapes
// above still pass. The contract is exact bytes, so expected bytes
// are built independently of FindBatch, as in the sibling tests.
func TestPinnedBatchDuplicateQueriesDispatchEachOccurrence(t *testing.T) {
	pin := strings.Repeat("a", 64)
	queries := make([]string, 0, maxBatchFanOut+2)
	queries = append(queries, "dup")
	for i := 1; i < maxBatchFanOut; i++ {
		queries = append(queries, fmt.Sprintf("q%02d", i))
	}
	queries = append(queries, "dup", "dup")
	var mu sync.Mutex
	perQuery := make(map[string]int)
	var calls atomic.Int64
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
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
	entries := make([]json.RawMessage, 0, len(queries))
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
		t.Fatalf("duplicate-query batch bytes differ (occurrence dropped/reordered):\n got %s\nwant %s", got, want)
	}
	// ``len(queries)`` is fixed for this test: read it once for every
	// verdict below instead of per check. Same value, same bytes.
	nQueries := len(queries)
	if gotCalls := calls.Load(); gotCalls != int64(nQueries) {
		t.Fatalf("backend calls = %d, want %d (every occurrence exactly once)", gotCalls, len(queries))
	}
	mu.Lock()
	defer mu.Unlock()
	if got := perQuery["dup"]; got != 3 {
		t.Fatalf("repeated query dispatched %d times, want 3 (one per occurrence)", got)
	}
	for _, q := range queries {
		if q == "dup" {
			continue
		}
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once", q, perQuery[q])
		}
	}
}
