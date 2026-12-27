package service

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

// lastToFirst makes the handlers of one wave reply from its last query to
// its first: each waits until the reply after its own is written and
// flushed. A sleep per query stated the same order, and a busy runner woke
// the handlers in another one.
type lastToFirst struct {
	sent []chan struct{}
}

func newLastToFirst(queries int) lastToFirst {
	o := lastToFirst{sent: make([]chan struct{}, queries)}
	for i := range o.sent {
		o.sent[i] = make(chan struct{})
	}
	return o
}

// reply runs send, which writes the reply to the query at idx, in its turn.
// A query after the wave has no turn, and a caller that is gone ends the
// wait.
func (o lastToFirst) reply(w http.ResponseWriter, r *http.Request, idx int, send func()) {
	if idx+1 < len(o.sent) {
		select {
		case <-o.sent[idx+1]:
		case <-r.Context().Done():
		}
	}
	send()
	if f, ok := w.(http.Flusher); ok {
		f.Flush()
	}
	if idx < len(o.sent) {
		close(o.sent[idx])
	}
}

func TestPinnedBatchForwardsFindParameters(t *testing.T) {
	pin := strings.Repeat("a", 64)
	matchesReply := []byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`)
	// The handler runs on the server's own goroutines while the test
	// goroutine reads gotBodies after FindBatch returns: guard every
	// append (and copy the slice out under the same lock) so the race
	// detector can prove the two sides never touch it disjointly. FindBatch
	// awaits each response before the next dispatch, so requests never
	// overlap today, but nothing in the type states that; the lock keeps
	// the proof from depending on it.
	var mu sync.Mutex
	var gotBodies []map[string]any
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// UseNumber keeps each number's source spelling: decoding
		// into any would fold 5 and 5.0 (and 0.9 and 0.90) into one
		// float64, so a forwarding path that re-spelled top_n as
		// 5.0 -- which the Python side's integer validator refuses
		// -- passed the float64 compares below. FindBatch forwards
		// the caller's parameter bytes verbatim (json.RawMessage),
		// so the exact spellings are the contract this pins.
		var body map[string]any
		dec := json.NewDecoder(r.Body)
		dec.UseNumber()
		if err := dec.Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
		}
		mu.Lock()
		gotBodies = append(gotBodies, body)
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write(matchesReply)
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	_, err = engine.FindBatch(context.Background(), json.RawMessage(`{"queries":["ret","nop"],"top_n":5,"threshold":0.9,"normalize":false}`))
	if err != nil {
		t.Fatal(err)
	}
	mu.Lock()
	bodies := append([]map[string]any(nil), gotBodies...)
	mu.Unlock()
	if len(bodies) != 2 {
		t.Fatalf("backend calls %d, want 2", len(bodies))
	}
	for i, body := range bodies {
		// Exact json.Number spellings (see UseNumber above), never
		// a float64 == compare: float64 equality cannot tell the
		// integer 5 from the float spelling 5.0.
		if v, ok := body["top_n"]; !ok || v != json.Number("5") {
			t.Errorf("call %d top_n=%v, want 5 (find parameters must reach /find-pinned)", i, body["top_n"])
		}
		if v, ok := body["threshold"]; !ok || v != json.Number("0.9") {
			t.Errorf("call %d threshold=%v, want 0.9", i, body["threshold"])
		}
		if v, ok := body["normalize"]; !ok || v != false {
			t.Errorf("call %d normalize=%v, want false", i, body["normalize"])
		}
	}
}

// TestPinnedBatchResultsFollowQueryOrder pins the fan-out order contract:
// FindBatch runs queries in input order and must return every entry
// exactly once, byte for byte. The backend answers each query with a
// distinct result keyed by the query text, so a reordered, duplicated
// or dropped entry cannot hide behind identical payloads (the params
// test above returns the same result for every query). Expected bytes
// are built independently of FindBatch; the single-query Find path is
// the scalar reference for one fan-out entry.
func TestPinnedBatchResultsFollowQueryOrder(t *testing.T) {
	pin := strings.Repeat("a", 64)
	queries := []string{"ret", "nop", "xor eax, eax"}
	// Handler goroutines report via t.Error*: serialize on mu so
	// concurrent fan-out handlers cannot race testing.T state.
	var mu sync.Mutex
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		query, _ := body["query"].(string)
		quoted, _ := json.Marshal(query)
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
		t.Fatalf("batch results out of order or duplicated: got %s want %s", got, want)
	}
	single, err := engine.Find(context.Background(), json.RawMessage(`{"query":"nop"}`))
	if err != nil {
		t.Fatal(err)
	}
	var batch struct {
		Results []map[string]json.RawMessage `json:"results"`
	}
	if err := json.Unmarshal(got, &batch); err != nil || len(batch.Results) != len(queries) {
		t.Fatalf("batch shape: %s (%v)", got, err)
	}
	if string(batch.Results[1]["echo"]) != `"nop"` || string(single) != `{"echo":"nop"}` {
		t.Fatalf("batch entry 1 echo=%s single=%s, want both nop", batch.Results[1]["echo"], single)
	}
}

// TestPinnedBatchShortFinalWaveFatalAndTailRejection pins the banded
// fan-out's short final wave against the one-thread (serial) order:
// a fatal error in the tail wave must be returned (first such error in
// query order, as the serial loop returned) with no bytes and every
// job of the tail wave dispatched exactly once -- the multi-wave
// all-valid test cannot see a tail-wave fault (a wave[i] index, a
// dropped short band, or errs checked per entry after appending), nor
// that a non-fatal rejection in the short tail still suppresses no
// later entry. Expected bytes are built independently; the
// single-query serial reference is Find for one entry.
func TestPinnedBatchShortFinalWaveFatalAndTailRejection(t *testing.T) {
	pin := strings.Repeat("a", 64)
	queryStringErr := []byte(`{"error":"bad request: query must be a string"}`)
	boomTailErr := []byte(`{"error":"engine exploded in tail"}`)
	boomProofReply := []byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"wrong-generation","result":{"echo":"boom-proof"}}`)
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query json.RawMessage `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var queryText string
		if json.Unmarshal(body.Query, &queryText) != nil {
			mu.Lock()
			perQuery["<nonstring>"]++
			mu.Unlock()
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write(queryStringErr)
			return
		}
		mu.Lock()
		perQuery[queryText]++
		mu.Unlock()
		if queryText == "boom-tail" {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusInternalServerError)
			_, _ = w.Write(boomTailErr)
			return
		}
		if queryText == "boom-proof" {
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write(boomProofReply)
			return
		}
		quoted, _ := json.Marshal(queryText)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	countFor := func(keys ...string) int {
		mu.Lock()
		defer mu.Unlock()
		n := 0
		for _, k := range keys {
			n += perQuery[k]
		}
		return n
	}
	resetCounts := func() {
		mu.Lock()
		perQuery = make(map[string]int)
		mu.Unlock()
	}
	totalCalls := func() int {
		mu.Lock()
		defer mu.Unlock()
		n := 0
		for _, c := range perQuery {
			n += c
		}
		return n
	}
	queries := make([]string, 0, maxBatchFanOut+3)
	for i := 0; i < maxBatchFanOut; i++ {
		queries = append(queries, "head-"+string(rune('a'+i%26)))
	}
	queries = append(queries, "tail-ok", "boom-tail", "tail-after")
	rawQueries, err := json.Marshal(queries)
	if err != nil {
		t.Fatal(err)
	}
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if err == nil || len(got) != 0 {
		t.Fatalf("fatal tail batch: bytes=%d err=%v, want 0 bytes and fatal error", len(got), err)
	}
	if !strings.Contains(err.Error(), "engine exploded in tail") {
		t.Fatalf("fatal tail error = %v, want the first tail error in query order", err)
	}
	if total := totalCalls(); total != len(queries) {
		t.Fatalf("fatal tail dispatch total=%d, want %d (every job exactly once)", total, len(queries))
	}
	if n := countFor("tail-ok", "boom-tail", "tail-after"); n != 3 {
		t.Fatalf("tail wave dispatched %d, want 3 (short final band ran once each)", n)
	}
	resetCounts()
	queries2 := make([]string, 0, maxBatchFanOut+2)
	for i := 0; i < maxBatchFanOut; i++ {
		queries2 = append(queries2, "head2")
	}
	queries2 = append(queries2, "boom-proof", "boom-tail")
	raw2, err := json.Marshal(queries2)
	if err != nil {
		t.Fatal(err)
	}
	got2, err2 := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(raw2)+`}`))
	if err2 == nil || len(got2) != 0 || !strings.Contains(err2.Error(), "invalid snapshot proof") {
		t.Fatalf("proof tail batch: bytes=%d err=%v, want invalid snapshot proof first", len(got2), err2)
	}
	resetCounts()
	fullQueries := make([]json.RawMessage, 0, maxBatchFanOut+3)
	for i := 0; i < maxBatchFanOut; i++ {
		fullQueries = append(fullQueries, json.RawMessage(`"fill"`))
	}
	fullQueries = append(fullQueries, json.RawMessage(`"tail-a"`), json.RawMessage(`7`), json.RawMessage(`"tail-b"`))
	fullRaw, err := json.Marshal(fullQueries)
	if err != nil {
		t.Fatal(err)
	}
	got3, err3 := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(fullRaw)+`}`))
	if err3 != nil {
		t.Fatalf("tail rejection batch: %v", err3)
	}
	entries3 := make([]json.RawMessage, 0, maxBatchFanOut+3)
	for i := 0; i < maxBatchFanOut; i++ {
		entries3 = append(entries3, json.RawMessage(`{"echo":"fill","query":"fill"}`))
	}
	entries3 = append(entries3,
		json.RawMessage(`{"echo":"tail-a","query":"tail-a"}`),
		json.RawMessage(`{"error":"query must be a string","query":7}`),
		json.RawMessage(`{"echo":"tail-b","query":"tail-b"}`),
	)
	want3, err := json.Marshal(map[string]any{"results": entries3})
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(got3, want3) {
		t.Fatalf("tail rejection bytes differ:\n got %s\nwant %s", got3, want3)
	}
	singleTail, err := engine.Find(context.Background(), json.RawMessage(`{"query":"tail-b"}`))
	if err != nil {
		t.Fatal(err)
	}
	if string(singleTail) != `{"echo":"tail-b"}` {
		t.Fatalf("serial reference single=%s, want tail-b echo", singleTail)
	}
}

// TestPinnedBatchMixedRejectionsPreserveOrderAndBytes pins the banded
// fan-out against the one-thread order when some entries are rejected:
// valid, empty, non-string and valid queries interleaved must come back
// exactly once, in input order, byte-for-byte against an independently
// built envelope. A fan-out that reordered, dropped or duplicated an
// entry at a rejection boundary (or substituted a generic error for one
// of the per-query reasons) would pass the all-valid order test above
// and the all-identical concurrent test below.
func TestPinnedBatchMixedRejectionsPreserveOrderAndBytes(t *testing.T) {
	pin := strings.Repeat("a", 64)
	queryStringErr2 := []byte(`{"error":"bad request: query must be a string"}`)
	queryEmptyErr := []byte(`{"error":"bad request: query must not be empty"}`)
	utf8Err := []byte(`{"error":"bad request: query input is not valid UTF-8"}`)
	var mu sync.Mutex
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query json.RawMessage `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var queryText string
		if json.Unmarshal(body.Query, &queryText) != nil {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write(queryStringErr2)
			return
		}
		if queryText == "" {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write(queryEmptyErr)
			return
		}
		quoted, _ := json.Marshal(queryText)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":["ret","",7,"nop"]}`))
	if err != nil {
		t.Fatal(err)
	}
	want := `{"results":[{"echo":"ret","query":"ret"},{"error":"query must not be empty","query":""},{"error":"query must be a string","query":7},{"echo":"nop","query":"nop"}]}`
	if string(got) != want {
		t.Fatalf("mixed batch bytes differ:\n got %s\nwant %s", got, want)
	}
	utf8Backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write(utf8Err)
	}))
	defer utf8Backend.Close()
	utf8Engine, err := NewPinnedSQLiteEngine(utf8Backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer utf8Engine.CloseIdleConnections()
	gotUTF8, err := utf8Engine.FindBatch(context.Background(), json.RawMessage(`{"queries":["ok","bad"]}`))
	if err != nil {
		t.Fatal(err)
	}
	wantUTF8 := `{"results":[{"error":"query input is not valid UTF-8","query":"ok"},{"error":"query input is not valid UTF-8","query":"bad"}]}`
	if string(gotUTF8) != wantUTF8 {
		t.Fatalf("utf8-rejection batch bytes differ:\n got %s\nwant %s", gotUTF8, wantUTF8)
	}
}

// TestPinnedEngineConcurrentBatchBytesAreDistinctPerQuery pins the
// banded fan-out under concurrency against the one-thread bytes: the
// identical-payload concurrent test below proves only call counts, so
// a batch whose entries were duplicated, reordered or cross-contaminated
// between handler goroutines (a params map or result entry shared
// across calls instead of per call) would pass it. Here every query
// echoes itself, every worker's batch bytes must equal the envelope
// built independently for that worker's queries, and the backend
// counts calls per distinct query so a duplicated dispatch beside a
// dropped one cannot hide behind the total.
func TestPinnedEngineConcurrentBatchBytesAreDistinctPerQuery(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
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
	const workers = 8
	const rounds = 5
	var wg sync.WaitGroup
	for wi := 0; wi < workers; wi++ {
		wg.Add(1)
		go func(wi int) {
			defer wg.Done()
			prefix := "w" + string(rune('0'+wi)) + "-"
			queries := []string{prefix + "ret", prefix + "nop", prefix + "xor eax, eax"}
			entries := make([]json.RawMessage, 0, len(queries))
			for _, q := range queries {
				quoted, mErr := json.Marshal(q)
				if mErr != nil {
					t.Error(mErr)
					return
				}
				entry, mErr := json.Marshal(map[string]json.RawMessage{"echo": quoted, "query": quoted})
				if mErr != nil {
					t.Error(mErr)
					return
				}
				entries = append(entries, entry)
			}
			want, mErr := json.Marshal(map[string]any{"results": entries})
			if mErr != nil {
				t.Error(mErr)
				return
			}
			for j := 0; j < rounds; j++ {
				got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":["`+queries[0]+`","`+queries[1]+`","`+queries[2]+`"],"top_n":5}`))
				if err != nil {
					t.Errorf("worker %d round %d: %v", wi, j, err)
					return
				}
				if !bytes.Equal(got, want) {
					t.Errorf("worker %d round %d batch bytes differ:\n got %s\nwant %s", wi, j, got, want)
					return
				}
			}
		}(wi)
	}
	wg.Wait()
	mu.Lock()
	defer mu.Unlock()
	if len(perQuery) != workers*3 {
		t.Fatalf("distinct queries dispatched %d, want %d: %v", len(perQuery), workers*3, perQuery)
	}
	for query, n := range perQuery {
		if n != rounds {
			t.Fatalf("query %q dispatched %d times, want %d (every job exactly once per round)", query, n, rounds)
		}
	}
}

// TestPinnedBatchWaveReversedCompletionKeepsQueryOrder pins the wave
// fan-out against completion order, not only wave boundaries: the
// backend holds every query in a wave until all of them have arrived,
// then releases them so earlier queries reply last, so goroutines
// finish last-to-first deterministically. The multi-wave order pins
// use an immediate backend, whose scheduling may still deliver in
// order; a fan-out that assembled entries (or picked the first fatal
// error) in completion order would pass those and reorder here. Every
// job must still run exactly once, the bytes must equal the
// independently built query-order envelope, and the observed
// completion order must really be reversed (else the test compared
// in-order delivery with itself). A short final wave (one query)
// rides along: holding it alone must not deadlock or drop it.
func TestPinnedBatchWaveReversedCompletionKeepsQueryOrder(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const n = maxBatchFanOut + 1 // one full wave plus a short final wave
	queries := make([]string, n)
	for i := range queries {
		queries[i] = "rev-" + string(rune('a'+i))
	}
	indexOf := make(map[string]int, n)
	for i, q := range queries {
		indexOf[q] = i
	}
	var mu sync.Mutex
	arrived := make(map[string]bool, n)
	perQuery := make(map[string]int, n)
	var completionOrder []int
	// firstWaveDone is closed when the first wave's last completion
	// lands, so the tail-arming wait below blocks on a channel instead
	// of polling len(completionOrder) every millisecond under mu.
	firstWaveDone := make(chan struct{})
	firstWaveOnce := sync.Once{}
	order := newLastToFirst(maxBatchFanOut)
	type gate struct {
		arrivals int
		want     int
		ch       chan struct{}
		released bool
	}
	g := &gate{want: maxBatchFanOut, ch: make(chan struct{})}
	// releaseGate unsticks handlers still waiting on the current
	// gate so a failed timeout below can join the engine goroutine
	// before Fatal instead of leaving it writing gotBytes/batchErr
	// after this test returns (and hanging deferred backend.Close,
	// which blocks until outstanding handlers complete -- handlers
	// parked on a gate that never trips never complete).
	releaseGate := func() {
		mu.Lock()
		defer mu.Unlock()
		if !g.released {
			close(g.ch)
			g.released = true
		}
	}
	handler := func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		idx, ok := indexOf[body.Query]
		if !ok {
			mu.Lock()
			t.Errorf("unexpected query %q", body.Query)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		perQuery[body.Query]++
		if arrived[body.Query] {
			mu.Unlock()
			mu.Lock()
			t.Errorf("query %q dispatched twice", body.Query)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		arrived[body.Query] = true
		g.arrivals++
		if g.arrivals == g.want && !g.released {
			close(g.ch)
			g.released = true
		}
		ch := g.ch
		mu.Unlock()
		<-ch
		// Completion is recorded in the reply's turn, immediately
		// before the reply is written.
		order.reply(w, r, idx, func() {
			mu.Lock()
			completionOrder = append(completionOrder, idx)
			if len(completionOrder) >= maxBatchFanOut {
				firstWaveOnce.Do(func() { close(firstWaveDone) })
			}
			mu.Unlock()
			quoted, _ := json.Marshal(body.Query)
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
		})
	}
	backend := httptest.NewServer(http.HandlerFunc(handler))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	done := make(chan struct{})
	var gotBytes []byte
	var batchErr error
	go func() {
		defer close(done)
		rawQueries, mErr := json.Marshal(queries)
		if mErr != nil {
			batchErr = mErr
			return
		}
		gotBytes, batchErr = engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	}()
	// Arm the size-1 gate for the short tail once the first wave has
	// completed: waves are sequential, so the tail cannot arrive
	// before this swap (FindBatch joins wave 1 first). Block on the
	// completion signal the handler closes instead of polling every
	// millisecond; the timeout keeps a deadlocked fan-out a named
	// failure rather than a hang.
	select {
	case <-firstWaveDone:
	case <-time.After(30 * time.Second):
		releaseGate()
		<-done
		t.Fatal("first wave never completed under the reverse gate (fan-out deadlocked or fell back?)")
	}
	mu.Lock()
	g = &gate{want: 1, ch: make(chan struct{})}
	mu.Unlock()
	select {
	case <-done:
	case <-time.After(30 * time.Second):
		releaseGate()
		<-done
		t.Fatal("reversed-completion batch never finished after the first wave (fan-out deadlocked on the short tail?)")
	}
	if batchErr != nil {
		t.Fatal(batchErr)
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
	if !bytes.Equal(gotBytes, want) {
		t.Fatalf("reversed-completion batch bytes differ from query order:\n got %s\nwant %s", gotBytes, want)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(perQuery) != n {
		t.Fatalf("distinct queries dispatched %d, want %d: %v", len(perQuery), n, perQuery)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once", q, perQuery[q])
		}
	}
	// The disorder must be real: the first wave completed from its last
	// query to its first, else this test never exercised out-of-order
	// delivery.
	for i, idx := range completionOrder[:maxBatchFanOut] {
		if idx != maxBatchFanOut-1-i {
			t.Fatalf("first-wave completions %v are not last to first; reverse delivery never exercised", completionOrder[:maxBatchFanOut])
		}
	}
}

// TestPinnedEngineConcurrentFindAndBatch pins that one PinnedSQLiteEngine
// serves concurrent Find/FindBatch calls without corrupting the shared
// pre-marshalled pin encodings: the Service dispatches handler goroutines
// onto the one engine, and FindBatch reuses a per-call params map, so the
// only shared state is read-only after construction. Under -race any write
// to those slices (or a params map shared across calls) would report here.
func TestPinnedEngineConcurrentFindAndBatch(t *testing.T) {
	pin := strings.Repeat("a", 64)
	matchesReply := []byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`)
	var callsMu sync.Mutex
	var calls int
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		callsMu.Lock()
		calls++
		callsMu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write(matchesReply)
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	const workers = 8
	const rounds = 10
	var wg sync.WaitGroup
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < rounds; j++ {
				if _, err := engine.Find(context.Background(), json.RawMessage(`{"query":"ret"}`)); err != nil {
					t.Errorf("Find: %v", err)
					return
				}
				if _, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":["ret","nop"],"top_n":5}`)); err != nil {
					t.Errorf("FindBatch: %v", err)
					return
				}
			}
		}()
	}
	wg.Wait()
	callsMu.Lock()
	defer callsMu.Unlock()
	if want := workers * rounds * 3; calls != want {
		t.Fatalf("backend calls %d, want %d", calls, want)
	}
}

// TestPinnedBatchEnvelopeCapCountsSeparatorBeforeTailEntry pins the
// banded fan-out's assembled-envelope cap at its exact edge when the
// entry that overflows opens a short final wave: the multi-entry
// limit pin uses three queries in one wave, so a cap check that
// charged the separator after writing, or only within the first
// wave, would admit an envelope one byte past
// maxEngineResponseBytes while the other pins pass. Here
// maxBatchFanOut+1 distinct queries span a full wave and a
// one-entry tail; the tail entry is padded so the joined envelope
// is exactly at the cap (admitted byte-for-byte, every job once)
// and one byte past it (refused, no bytes).
func TestPinnedBatchEnvelopeCapCountsSeparatorBeforeTailEntry(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const limit = 8 << 20
	const n = maxBatchFanOut + 1
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("q%02d", i)
	}
	tail := queries[n-1]
	entryFor := func(q, pad string) json.RawMessage {
		quoted, _ := json.Marshal(q)
		padJSON, _ := json.Marshal(pad)
		entry, _ := json.Marshal(map[string]json.RawMessage{"echo": quoted, "pad": padJSON, "query": quoted})
		return entry
	}
	buildBaseline := func(pad string) []byte {
		var buf bytes.Buffer
		buf.WriteString(`{"results":[`)
		for i, q := range queries {
			p := ""
			if q == tail {
				p = pad
			}
			if i > 0 {
				buf.WriteByte(',')
			}
			buf.Write(entryFor(q, p))
		}
		buf.WriteString(`]}`)
		return buf.Bytes()
	}
	for _, delta := range []int{0, 1} {
		baseline := buildBaseline("")
		headroom := limit + delta - len(baseline)
		if headroom < 0 {
			t.Fatalf("baseline envelope of %d bytes already exceeds limit+delta %d", len(baseline), limit+delta)
		}
		pad := strings.Repeat("x", headroom)
		want := buildBaseline(pad)
		if len(want) != limit+delta {
			t.Fatalf("fixture envelope size=%d want=%d", len(want), limit+delta)
		}
		var mu sync.Mutex
		perQuery := make(map[string]int)
		backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			var body struct {
				Query string `json:"query"`
			}
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
				mu.Lock()
				t.Errorf("decode: %v", err)
				mu.Unlock()
				w.WriteHeader(http.StatusBadRequest)
				return
			}
			mu.Lock()
			perQuery[body.Query]++
			mu.Unlock()
			p := ""
			if body.Query == tail {
				p = pad
			}
			quoted, _ := json.Marshal(body.Query)
			padJSON, _ := json.Marshal(p)
			result, _ := json.Marshal(map[string]json.RawMessage{"echo": quoted, "pad": padJSON})
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":` + string(result) + `}`))
		}))
		engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
		if err != nil {
			backend.Close()
			t.Fatal(err)
		}
		rawQueries, err := json.Marshal(queries)
		if err != nil {
			engine.CloseIdleConnections()
			backend.Close()
			t.Fatal(err)
		}
		got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
		engine.CloseIdleConnections()
		backend.Close()
		if delta > 0 {
			if err == nil || err.Error() != "invalid engine response" || len(got) != 0 {
				t.Fatalf("tail-overflow batch: bytes=%d error=%v, want 0 bytes and invalid engine response", len(got), err)
			}
		} else if err != nil || !bytes.Equal(got, want) {
			t.Fatalf("exact-cap tail batch: bytes=%d want=%d error=%v", len(got), len(want), err)
		}
		mu.Lock()
		if len(perQuery) != n {
			t.Fatalf("delta=%d distinct queries dispatched %d, want %d (every job exactly once): %v", delta, len(perQuery), n, perQuery)
		}
		for _, q := range queries {
			if perQuery[q] != 1 {
				t.Fatalf("delta=%d query %q dispatched %d times, want exactly once: %v", delta, q, perQuery[q], perQuery)
			}
		}
		mu.Unlock()
	}
}

// TestPinnedBatchMultiEntryTailWaveMatchesScalarFindBytes pins the
// banded fan-out when the short final wave itself holds several
// entries (a full wave plus a four-entry tail, all valid and
// distinct): the multi-wave pins beside this one ride a one-entry
// tail (reversed completion, envelope cap) or a tail whose entries
// are fatal/rejected, and the short-band pin below never crosses a
// wave boundary, so a tail-wave fault that only shows with more than
// one lane in the short wave -- a wave slice sized for one entry, a
// tail index off by the wave width, entries assembled in completion
// order within the tail -- passes every pin while corrupting exactly
// this shape. Expected bytes derive from the scalar Find path per
// query (its result plus the query field the batch adds), never from
// the fixture's echo, and every job runs exactly once per distinct
// query. Forcing more than one concurrent band is pinned by the
// reversed-completion gate test; this test owns the multi-entry tail
// byte contract against the one-thread references.
func TestPinnedBatchMultiEntryTailWaveMatchesScalarFindBytes(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query json.RawMessage `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var queryText string
		if json.Unmarshal(body.Query, &queryText) != nil {
			mu.Lock()
			perQuery["<nonstring>"]++
			mu.Unlock()
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":"bad request: query must be a string"}`))
			return
		}
		mu.Lock()
		perQuery[queryText]++
		mu.Unlock()
		if queryText == "" {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":"bad request: query must not be empty"}`))
			return
		}
		quoted, _ := json.Marshal(queryText)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	const n = maxBatchFanOut + 4
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("tailwave-%02d", i)
	}
	entries := make([]json.RawMessage, 0, n)
	for _, q := range queries {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		single, mErr := engine.Find(context.Background(), json.RawMessage(`{"query":`+string(quoted)+`}`))
		if mErr != nil {
			t.Fatal(mErr)
		}
		var result map[string]json.RawMessage
		if mErr := json.Unmarshal(single, &result); mErr != nil {
			t.Fatalf("scalar Find result for %q: %v", q, mErr)
		}
		if string(result["echo"]) != string(quoted) {
			t.Fatalf("scalar reference for %q returned %s (fixture does not echo)", q, single)
		}
		result["query"] = quoted
		entry, mErr := json.Marshal(result)
		if mErr != nil {
			t.Fatal(mErr)
		}
		entries = append(entries, entry)
	}
	mu.Lock()
	perQuery = make(map[string]int)
	mu.Unlock()
	want, mErr := json.Marshal(map[string]any{"results": entries})
	if mErr != nil {
		t.Fatal(mErr)
	}
	rawQueries, mErr := json.Marshal(queries)
	if mErr != nil {
		t.Fatal(mErr)
	}
	got, mErr := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if mErr != nil {
		t.Fatalf("%d-query multi-entry-tail batch: %v", n, mErr)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("%d-query multi-entry-tail batch bytes differ from scalar Find bytes:\n got %s\nwant %s", n, got, want)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(perQuery) != n {
		t.Fatalf("distinct queries dispatched %d, want %d (every job exactly once): %v", len(perQuery), n, perQuery)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once: %v", q, perQuery[q], perQuery)
		}
	}
}

// TestPinnedBatchShortBandsMatchScalarFindBytes pins the banded fan-out
// when fewer rows than bands arrive (one to three queries -- well under
// maxBatchFanOut): the multi-query pins above span a full wave plus a
// short tail, and the one-entry tail of the reversed-completion pin
// rides along a full first wave, so neither compares a batch whose
// only wave is short against the one-thread bytes. A short-batch fault
// (spare lanes stored or appended, a wave slice leaking a stale entry
// from a prior wave, a dropped sole entry) passes every full-wave pin
// while corrupting exactly this shape. Expected entry bytes are derived
// from the scalar Find path per query (its result plus the query field
// the batch adds) and the envelope is built independently; the backend
// counts dispatches per distinct query so a duplicated dispatch beside
// a dropped one cannot hide behind the total. Forcing more than one
// concurrent band is pinned by the reversed-completion gate test; this
// test owns the short-batch byte contract. Single-entry rejection lanes
// (non-string, empty) are pinned in the same short shape: the scalar
// Find for those is fatal, so the batch entry is the literal per-entry
// error the serial fan-out produced.
// TestPinnedBatchReversedCompletionFatalPicksQueryOrderFirst pins the
// banded fan-out's fatal selection against completion order: two
// fatals in one wave, where the later query's fatal completes first
// (reversed delivery, held at a gate like the order pin above).
// The serial loop returns the first fatal in query order; a fan-out
// that picked the first fatal to complete would return the later
// query's error while every all-valid byte pin and every
// immediate-backend fatal pin (whose scheduling may deliver in
// order) still passes. Every job of the wave must run exactly once,
// no bytes may be returned, and the reversed delivery must be real
// (else this compared in-order delivery with itself).
func TestPinnedBatchReversedCompletionFatalPicksQueryOrderFirst(t *testing.T) {
	pin := strings.Repeat("a", 64)
	const n = maxBatchFanOut
	queries := make([]string, n)
	for i := range queries {
		queries[i] = fmt.Sprintf("rf-%02d", i)
	}
	const firstFatal, laterFatal = "rf-02", "rf-12"
	indexOf := make(map[string]int, n)
	for i, q := range queries {
		indexOf[q] = i
	}
	var mu sync.Mutex
	perQuery := make(map[string]int, n)
	var completionOrder []int
	order := newLastToFirst(n)
	gateCh := make(chan struct{})
	gateClosed := false
	arrivals := 0
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		idx, ok := indexOf[body.Query]
		if !ok {
			mu.Lock()
			t.Errorf("unexpected query %q", body.Query)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		perQuery[body.Query]++
		arrivals++
		if arrivals == n && !gateClosed {
			gateClosed = true
			close(gateCh)
		}
		mu.Unlock()
		<-gateCh
		// Earlier queries reply last: the later fatal completes before
		// the first fatal.
		order.reply(w, r, idx, func() {
			mu.Lock()
			completionOrder = append(completionOrder, idx)
			mu.Unlock()
			w.Header().Set("Content-Type", "application/json")
			if body.Query == firstFatal || body.Query == laterFatal {
				w.WriteHeader(http.StatusInternalServerError)
				_, _ = w.Write([]byte(`{"error":"engine exploded on ` + body.Query + `"}`))
				return
			}
			quoted, _ := json.Marshal(body.Query)
			_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
		})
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
		t.Fatalf("reversed-fatal batch: bytes=%d err=%v, want 0 bytes and fatal error", len(got), err)
	}
	if !strings.Contains(err.Error(), "engine exploded on "+firstFatal) {
		t.Fatalf("fatal error = %v, want first in query order (%s), not first to complete (%s)", err, firstFatal, laterFatal)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(perQuery) != n {
		t.Fatalf("distinct queries dispatched %d, want %d: %v", len(perQuery), n, perQuery)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once", q, perQuery[q])
		}
	}
	// The disorder must be real: the later fatal (index 12) completed
	// before the first fatal (index 2).
	pos := make(map[int]int, n)
	for i, idx := range completionOrder {
		pos[idx] = i
	}
	if !(pos[12] < pos[2]) {
		t.Fatalf("completions %v; later fatal did not complete first (reversed delivery never exercised)", completionOrder)
	}
}

func TestPinnedBatchShortBandsMatchScalarFindBytes(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var mu sync.Mutex
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query json.RawMessage `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var queryText string
		if json.Unmarshal(body.Query, &queryText) != nil {
			mu.Lock()
			perQuery["<nonstring>"]++
			mu.Unlock()
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":"bad request: query must be a string"}`))
			return
		}
		mu.Lock()
		perQuery[queryText]++
		mu.Unlock()
		if queryText == "" {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":"bad request: query must not be empty"}`))
			return
		}
		quoted, _ := json.Marshal(queryText)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	resetCounts := func() {
		mu.Lock()
		perQuery = make(map[string]int)
		mu.Unlock()
	}
	countFor := func(key string) int {
		mu.Lock()
		defer mu.Unlock()
		return perQuery[key]
	}
	scalarEntry := func(q string) json.RawMessage {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		single, mErr := engine.Find(context.Background(), json.RawMessage(`{"query":`+string(quoted)+`}`))
		if mErr != nil {
			t.Fatal(mErr)
		}
		var result map[string]json.RawMessage
		if mErr := json.Unmarshal(single, &result); mErr != nil {
			t.Fatalf("scalar Find result for %q: %v", q, mErr)
		}
		if string(result["echo"]) != string(quoted) {
			t.Fatalf("scalar reference for %q returned %s (fixture does not echo)", q, single)
		}
		result["query"] = quoted
		entry, mErr := json.Marshal(result)
		if mErr != nil {
			t.Fatal(mErr)
		}
		return entry
	}
	for _, queries := range [][]string{
		{"only-one"},
		{"short-a", "short-b"},
		{"short-a", "short-b", "short-c"},
	} {
		entries := make([]json.RawMessage, 0, len(queries))
		for _, q := range queries {
			entries = append(entries, scalarEntry(q))
		}
		resetCounts()
		want, mErr := json.Marshal(map[string]any{"results": entries})
		if mErr != nil {
			t.Fatal(mErr)
		}
		rawQueries, mErr := json.Marshal(queries)
		if mErr != nil {
			t.Fatal(mErr)
		}
		got, mErr := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
		if mErr != nil {
			t.Fatalf("%d-query short batch: %v", len(queries), mErr)
		}
		if !bytes.Equal(got, want) {
			t.Fatalf("%d-query short batch bytes differ from scalar Find bytes:\n got %s\nwant %s", len(queries), got, want)
		}
		for _, q := range queries {
			if n := countFor(q); n != 1 {
				t.Fatalf("%d-query short batch: query %q dispatched %d times, want exactly once", len(queries), q, n)
			}
		}
	}
	for _, tc := range []struct {
		name string
		body string
		key  string
		want string
	}{
		{"non-string", `{"queries":[7]}`, "<nonstring>", `{"results":[{"error":"query must be a string","query":7}]}`},
		{"empty", `{"queries":[""]}`, "", `{"results":[{"error":"query must not be empty","query":""}]}`},
	} {
		resetCounts()
		got, mErr := engine.FindBatch(context.Background(), json.RawMessage(tc.body))
		if mErr != nil {
			t.Fatalf("single %s batch: %v", tc.name, mErr)
		}
		if string(got) != tc.want {
			t.Fatalf("single %s batch bytes differ:\n got %s\nwant %s", tc.name, got, tc.want)
		}
		if n := countFor(tc.key); n != 1 {
			t.Fatalf("single %s batch dispatched %d times, want exactly once", tc.name, n)
		}
	}
}

// TestPinnedBatchRepeatedQueriesRunEveryJobOnce pins the banded
// fan-out when the same query text repeats within one batch. Every
// other byte pin uses distinct queries and counts dispatches per
// distinct query, so a fan-out that deduplicated identical rows
// (dispatching one job and replaying its entry for the repeats), or
// dispatched a repeat twice while dropping another, could hide
// behind identical bytes while running jobs the wrong number of
// times. Here repeats straddle that trap: the same query appears
// three times across two waves (first wave plus short tail), plus a
// second repeated pair, and the backend must count each occurrence
// exactly once. Bytes must equal the scalar Find envelope built per
// occurrence, in query order.
func TestPinnedBatchRepeatedQueriesRunEveryJobOnce(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var mu sync.Mutex
	var calls int
	perQuery := make(map[string]int)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		calls++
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
	counts := func() (int, map[string]int) {
		mu.Lock()
		defer mu.Unlock()
		snapshot := make(map[string]int, len(perQuery))
		for k, v := range perQuery {
			snapshot[k] = v
		}
		return calls, snapshot
	}
	resetCounts := func() {
		mu.Lock()
		calls = 0
		perQuery = make(map[string]int)
		mu.Unlock()
	}
	scalarEntry := func(q string) json.RawMessage {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		single, mErr := engine.Find(context.Background(), json.RawMessage(`{"query":`+string(quoted)+`}`))
		if mErr != nil {
			t.Fatal(mErr)
		}
		var result map[string]json.RawMessage
		if mErr := json.Unmarshal(single, &result); mErr != nil {
			t.Fatalf("scalar Find result for %q: %v", q, mErr)
		}
		if string(result["echo"]) != string(quoted) {
			t.Fatalf("scalar reference for %q returned %s (fixture does not echo)", q, single)
		}
		result["query"] = quoted
		entry, mErr := json.Marshal(result)
		if mErr != nil {
			t.Fatal(mErr)
		}
		return entry
	}
	queries := make([]string, 0, maxBatchFanOut+2)
	queries = append(queries, "dup", "pair")
	for i := 2; i < maxBatchFanOut; i++ {
		queries = append(queries, fmt.Sprintf("fill-%02d", i))
	}
	queries = append(queries, "pair", "dup")
	// Fixed tail count, not a bound over len(queries): the growing
	// slice shrinks a len-based bound every iteration (at entry it
	// is already maxBatchFanOut-len+2 <= 0), so the old form added
	// zero tails while reading as filler work.
	for i := 0; i < 2; i++ {
		queries = append(queries, fmt.Sprintf("tail-%02d", i))
	}
	queries = append(queries, "dup")
	wantCounts := map[string]int{"dup": 3, "pair": 2}
	for _, q := range queries {
		if _, ok := wantCounts[q]; !ok {
			wantCounts[q] = 1
		}
	}
	if len(queries) <= maxBatchFanOut {
		t.Fatalf("fixture: %d queries must span two waves (fan-out %d)", len(queries), maxBatchFanOut)
	}
	entries := make([]json.RawMessage, 0, len(queries))
	for _, q := range queries {
		entries = append(entries, scalarEntry(q))
	}
	resetCounts()
	want, mErr := json.Marshal(map[string]any{"results": entries})
	if mErr != nil {
		t.Fatal(mErr)
	}
	rawQueries, mErr := json.Marshal(queries)
	if mErr != nil {
		t.Fatal(mErr)
	}
	got, mErr := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if mErr != nil {
		t.Fatalf("repeated-query batch: %v", mErr)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("repeated-query batch bytes differ from scalar Find bytes:\n got %s\nwant %s", got, want)
	}
	total, gotCounts := counts()
	if total != len(queries) {
		t.Fatalf("repeated-query batch dispatched %d jobs total, want %d (every occurrence exactly once): %v", total, len(queries), gotCounts)
	}
	if len(gotCounts) != len(wantCounts) {
		t.Fatalf("distinct queries dispatched %d, want %d: %v", len(gotCounts), len(wantCounts), gotCounts)
	}
	for q, wantN := range wantCounts {
		if gotCounts[q] != wantN {
			t.Fatalf("query %q dispatched %d times, want %d (every occurrence exactly once): %v", q, gotCounts[q], wantN, gotCounts)
		}
	}
}

// TestPinnedBatchMaxQueriesJoinWavesInQueryOrder pins the wave
// join at the admission cap: exactly maxBatchQueries distinct
// queries span 63 waves (62 full waves of maxBatchFanOut plus a
// short final wave), and the assembled envelope must equal the
// one-thread reference -- the per-query entries of scalar Find
// joined in query order -- byte for byte, with every job
// dispatched exactly once. The wave pins above span at most two
// waves, so a join fault that only shows after many waves (a
// reused wave slot leaking a stale entry into a later wave, a
// separator charged against the wrong wave's buffer, an entry
// read back in completion order) passes them all and fails here.
// Distinct queries with distinct echoes make any positional shift
// visible in the byte compare; the call count is the
// every-job-once check at the cap. The backend answers
// concurrently exactly as the fan-out drives it, so a fallback to
// serial dispatch would still pass the bytes but is excluded by
// the wave structure itself (62 full waves must all dispatch).
func TestPinnedBatchMaxQueriesJoinWavesInQueryOrder(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var mu sync.Mutex
	calls := 0
	seen := make(map[string]int, maxBatchQueries)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		calls++
		seen[body.Query]++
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
	queries := make([]string, maxBatchQueries)
	for i := range queries {
		queries[i] = fmt.Sprintf("cap-%04d", i)
	}
	// One-thread reference: scalar Find per query, entries joined
	// in query order under the same envelope the batch assembles.
	entries := make([]json.RawMessage, 0, len(queries))
	for _, q := range queries {
		quoted, mErr := json.Marshal(q)
		if mErr != nil {
			t.Fatal(mErr)
		}
		single, mErr := engine.Find(context.Background(), json.RawMessage(`{"query":`+string(quoted)+`}`))
		if mErr != nil {
			t.Fatalf("scalar reference for %q: %v", q, mErr)
		}
		var result map[string]json.RawMessage
		if mErr := json.Unmarshal(single, &result); mErr != nil {
			t.Fatalf("scalar reference for %q: %v", q, mErr)
		}
		if string(result["echo"]) != string(quoted) {
			t.Fatalf("scalar reference for %q returned %s (fixture does not echo)", q, single)
		}
		result["query"] = quoted
		entry, mErr := json.Marshal(result)
		if mErr != nil {
			t.Fatal(mErr)
		}
		entries = append(entries, entry)
	}
	want, mErr := json.Marshal(map[string]any{"results": entries})
	if mErr != nil {
		t.Fatal(mErr)
	}
	if waves := (len(queries) + maxBatchFanOut - 1) / maxBatchFanOut; waves <= 2 {
		t.Fatalf("fixture: %d queries span only %d waves; multi-wave join check would be vacuous", len(queries), waves)
	}
	mu.Lock()
	calls = 0
	seen = make(map[string]int, maxBatchQueries)
	mu.Unlock()
	rawQueries, mErr := json.Marshal(queries)
	if mErr != nil {
		t.Fatal(mErr)
	}
	got, mErr := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	if mErr != nil {
		t.Fatalf("max-cap batch: %v", mErr)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("max-cap batch bytes differ from one-thread reference (first diff at byte %d of %d):\n got %.200s...\nwant %.200s...", firstDiff(got, want), len(want), got, want)
	}
	mu.Lock()
	total, distinct := calls, len(seen)
	dups := 0
	for q, n := range seen {
		if n != 1 {
			dups++
			t.Errorf("query %q dispatched %d times at the cap, want exactly once", q, n)
		}
	}
	mu.Unlock()
	if total != len(queries) || distinct != len(queries) || dups != 0 {
		t.Fatalf("max-cap batch dispatched %d jobs over %d distinct queries (%d duplicated), want %d over %d",
			total, distinct, dups, len(queries), len(queries))
	}
}

// firstDiff returns the index of the first byte where a and b
// differ, or the shorter length when one is a prefix of the other.
func firstDiff(a, b []byte) int {
	n := min(len(a), len(b))
	for i := range n {
		if a[i] != b[i] {
			return i
		}
	}
	return n
}

// TestPinnedBatchEdgeSizesDispatchNoJobs pins the two banded-batch
// sizes that must never fan out: an empty queries list and a list over
// maxBatchQueries. The empty batch bytes must equal the scalar
// reference envelope; the over-cap batch must fail fatal with no
// bytes -- and neither may dispatch a single backend job. A fan-out
// that treated len==0 as one short wave (dispatching a phantom job)
// or let an over-cap list slip into waves would pass the
// order/every-job-once pins above, which all use in-cap non-empty
// batches, while silently doing backend work the contract forbids or
// returning bytes for a refused batch. Counting every backend call
// is the every-job-once check at n==0.
func TestPinnedBatchEdgeSizesDispatchNoJobs(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var callsMu sync.Mutex
	var calls int
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		callsMu.Lock()
		calls++
		callsMu.Unlock()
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
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}"`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	callCount := func() int {
		callsMu.Lock()
		defer callsMu.Unlock()
		return calls
	}
	got, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":[]}`))
	if err != nil {
		t.Fatalf("empty batch: %v", err)
	}
	if string(got) != `{"results":[]}` {
		t.Fatalf("empty batch bytes = %s, want empty results envelope", got)
	}
	if n := callCount(); n != 0 {
		t.Fatalf("empty batch dispatched %d backend jobs, want 0", n)
	}
	over := make([]string, maxBatchQueries+1)
	for i := range over {
		over[i] = "over-cap"
	}
	rawOver, err := json.Marshal(over)
	if err != nil {
		t.Fatal(err)
	}
	gotOver, errOver := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawOver)+`}`))
	if errOver == nil || len(gotOver) != 0 {
		t.Fatalf("over-cap batch: bytes=%d err=%v, want 0 bytes and a fatal refusal", len(gotOver), errOver)
	}
	if n := callCount(); n != 0 {
		t.Fatalf("over-cap batch dispatched %d backend jobs, want 0", n)
	}
}

// TestPinnedBatchShortBandActuallyRunsConcurrently pins section 7
// for the short shape specifically: fewer rows than bands (2 queries
// against a fan-out of maxBatchFanOut) must run in more than one
// concurrent band, not merely agree with the one-thread bytes. The
// short-band byte pin above (TestPinnedBatchShortBandsMatchScalar-
// FindBytes) compares bytes but cannot fail if FindBatch fell back
// to serial dispatch for a short batch, and the reversed-completion
// gate that forces concurrency uses a full first wave plus a
// one-query tail -- so a short-only-wave serial fallback passes
// both while the banded output would never be exercised in this
// shape. Here the backend holds every job until all short-batch
// jobs have arrived (a barrier): serialized dispatch deadlocks
// against it and surfaces as the timeout, while banded dispatch
// trips the barrier at once. The barrier is observed, not assumed:
// maxOverlap records distinct queries in flight together and the
// test fails when fewer than two overlapped. Bytes still equal
// the scalar Find envelope per query and every job runs exactly
// once, so concurrency cannot hide a wrong lane.
func TestPinnedBatchShortBandActuallyRunsConcurrently(t *testing.T) {
	pin := strings.Repeat("a", 64)
	queries := []string{"short-conc-a", "short-conc-b"}
	if len(queries) >= maxBatchFanOut {
		t.Fatalf("fixture: %d queries must stay below the fan-out %d (short band)", len(queries), maxBatchFanOut)
	}
	var mu sync.Mutex
	perQuery := make(map[string]int, len(queries))
	inFlight := make(map[string]bool, len(queries))
	maxOverlap := 0
	barrier := make(chan struct{})
	barrierOnce := sync.Once{}
	releaseBarrier := func() { barrierOnce.Do(func() { close(barrier) }) }
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			mu.Lock()
			t.Errorf("decode: %v", err)
			mu.Unlock()
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		mu.Lock()
		perQuery[body.Query]++
		inFlight[body.Query] = true
		if len(inFlight) > maxOverlap {
			maxOverlap = len(inFlight)
		}
		overlap := len(inFlight)
		mu.Unlock()
		// Hold every job until all short siblings are in flight.
		// Serial dispatch reaches this wait with overlap == 1 and
		// never trips the barrier, so the test timeout below --
		// not a passed byte compare -- is its verdict.
		if overlap >= len(queries) {
			releaseBarrier()
		}
		select {
		case <-barrier:
		case <-time.After(15 * time.Second):
			mu.Lock()
			t.Errorf("query %q held 15s at the short-band barrier (only %d distinct query in flight); short batch dispatched serially?", body.Query, overlap)
			mu.Unlock()
			w.WriteHeader(http.StatusGatewayTimeout)
			return
		}
		mu.Lock()
		delete(inFlight, body.Query)
		mu.Unlock()
		quoted, _ := json.Marshal(body.Query)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	// Unstick any held handler before httptest Close joins them, so
	// a serial fallback fails by timeout above instead of hanging
	// the suite in Close. Idempotent with the barrier trips.
	defer releaseBarrier()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	// No scalar Find reference is driven through the barrier: it
	// dispatches one query at a time and would deadlock against
	// it. The expected envelope is built directly (echo plus the
	// query field the batch adds), matching the scalar Find bytes
	// the short-band pin above derives per query.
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
	want, mErr := json.Marshal(map[string]any{"results": entries})
	if mErr != nil {
		t.Fatal(mErr)
	}
	rawQueries, mErr := json.Marshal(queries)
	if mErr != nil {
		t.Fatal(mErr)
	}
	done := make(chan struct{})
	var got []byte
	var batchErr error
	go func() {
		defer close(done)
		got, batchErr = engine.FindBatch(context.Background(), json.RawMessage(`{"queries":`+string(rawQueries)+`}`))
	}()
	select {
	case <-done:
	case <-time.After(30 * time.Second):
		releaseBarrier()
		<-done
		t.Fatal("2-query short batch never finished (fan-out deadlocked or fell back to serial dispatch?)")
	}
	if batchErr != nil {
		t.Fatalf("2-query short batch: %v", batchErr)
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("2-query short batch bytes differ from scalar Find bytes:\n got %s\nwant %s", got, want)
	}
	mu.Lock()
	defer mu.Unlock()
	if maxOverlap < 2 {
		t.Fatalf("short batch never overlapped: max %d distinct queries in flight, want %d (banded path fell back to one thread; byte compare is vacuous)", maxOverlap, len(queries))
	}
	if len(perQuery) != len(queries) {
		t.Fatalf("distinct queries dispatched %d, want %d (every job exactly once): %v", len(perQuery), len(queries), perQuery)
	}
	for _, q := range queries {
		if perQuery[q] != 1 {
			t.Fatalf("query %q dispatched %d times, want exactly once: %v", q, perQuery[q], perQuery)
		}
	}
}
