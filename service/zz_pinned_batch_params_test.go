package service

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

func TestPinnedBatchForwardsFindParameters(t *testing.T) {
	pin := strings.Repeat("a", 64)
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
		var body map[string]any
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
		}
		mu.Lock()
		gotBodies = append(gotBodies, body)
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`))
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
		if v, ok := body["top_n"]; !ok || v != float64(5) {
			t.Errorf("call %d top_n=%v, want 5 (find parameters must reach /find-pinned)", i, body["top_n"])
		}
		if v, ok := body["threshold"]; !ok || v != float64(0.9) {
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
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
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

// TestPinnedEngineConcurrentFindAndBatch pins that one PinnedSQLiteEngine
// serves concurrent Find/FindBatch calls without corrupting the shared
// pre-marshalled pin encodings: the Service dispatches handler goroutines
// onto the one engine, and FindBatch reuses a per-call params map, so the
// only shared state is read-only after construction. Under -race any write
// to those slices (or a params map shared across calls) would report here.
func TestPinnedEngineConcurrentFindAndBatch(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var callsMu sync.Mutex
	var calls int
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		callsMu.Lock()
		calls++
		callsMu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`))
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
