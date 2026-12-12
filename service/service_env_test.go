package service

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestNewRejectsInvalidNow(t *testing.T) {
	t.Setenv("RESEMBL_NOW", "not-a-date")
	_, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err == nil {
		t.Fatal("expected error for invalid RESEMBL_NOW")
	}
	if !strings.Contains(err.Error(), "RESEMBL_NOW") {
		t.Fatalf("error should name RESEMBL_NOW: %v", err)
	}
}

func TestNewAcceptsValidNow(t *testing.T) {
	t.Setenv("RESEMBL_NOW", "2024-06-01T12:00:00+00:00")
	if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err != nil {
		t.Fatalf("valid RESEMBL_NOW rejected: %v", err)
	}
}

func TestNewAcceptsValidNowForms(t *testing.T) {
	// Stateless allow-all authorizer, hoisted out of the loop: New only
	// nil-checks it, so one value serves every spelling.
	authority := authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil })
	judged := 0
	for _, v := range []string{
		"2024-06-01T12:00:00+0000",
		"2024-06-01T12:00:00+000000",
		"2024-06-01T12:00:00+00",
		"2024-06-01T12:00:00+23:59",
		"2024-06-01T12:00:00+00:00:00",
		"2024-06-01T12:00:00+02:00:30",
		"2024-06-01T12:00:00+23:59:59",
		"2024-06-01T12:00:00+235959",
		"2024-06-01T12:00:00Z",
		"2024-06-01T12:00:00.123456789+00:00",
		"2024-06-01T12:00:00",
		"2024-06-01t12:00:00z",
		"2024-06-01 12:00:00Z",
	} {
		judged++
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authority, okEngine{}, "index", 1, time.Second); err != nil {
			t.Fatalf("RESEMBL_NOW=%q rejected: %v", v, err)
		}
	}
	if judged != 13 {
		t.Fatalf("judged %d valid now forms, want 13 (table truncated?)", judged)
	}
}

func TestNewRejectsOutOfRangeOffsetNow(t *testing.T) {
	authority := authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil })
	judged := 0
	for _, v := range []string{
		"2024-06-01T12:00:00+24:00",
		"2024-06-01T12:00:00+24",
		"2024-06-01T12:00:00+2400",
		"2024-06-01T12:00:00+23:60",
		"2024-06-01T12:00:00+2360",
		"2024-06-01T12:00:00+00:00:60",
		"2024-06-01T12:00:00+235960",
		"2024-06-01T12:00:00+000060",
	} {
		judged++
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authority, okEngine{}, "index", 1, time.Second); err == nil {
			t.Fatalf("RESEMBL_NOW=%q accepted, want rejection", v)
		}
	}
	if judged != 8 {
		t.Fatalf("judged %d out-of-range now forms, want 8 (table truncated?)", judged)
	}
}

func TestNewRejectsUnknownOffsetNow(t *testing.T) {
	authority := authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil })
	judged := 0
	for _, v := range []string{
		"2024-06-01T12:00:00-00:00",
		"2024-06-01T12:00:00-0000",
		"2024-06-01T12:00:00-00",
		"2024-06-01T12:00:00-00:00:00",
	} {
		judged++
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authority, okEngine{}, "index", 1, time.Second); err == nil {
			t.Fatalf("RESEMBL_NOW=%q accepted, want rejection", v)
		}
	}
	if judged != 4 {
		t.Fatalf("judged %d unknown-offset now forms, want 4 (table truncated?)", judged)
	}
}

func TestNewRequestIDRejectsInvalidSeed(t *testing.T) {
	t.Setenv("RESEMBL_SEED", "abc")
	defer func() {
		if r := recover(); r == nil {
			t.Fatal("expected panic for invalid RESEMBL_SEED")
		}
	}()
	_ = newRequestID()
}

// TestPinnedBatchQueryCountBoundary pins the batch-size cap at its exact
// edges: 1000 queries (Python MAX_BATCH_QUERIES) fan out, 1001 are refused
// before any dispatch, an empty list is a valid empty batch (Python
// answers []), and a JSON null is not a list (Go unmarshals it to a nil
// slice, which must read as invalid, not as the empty batch). FindBatch
// fans out concurrently (waves of maxBatchFanOut), so the counter is
// atomic: a bare increment raced between handler goroutines and lost
// counts under parallel dispatch.
func TestPinnedBatchQueryCountBoundary(t *testing.T) {
	pin := strings.Repeat("a", 64)
	var calls atomic.Int64
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		calls.Add(1)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	batchOf := func(n int) json.RawMessage {
		queries := make([]string, n)
		for i := range queries {
			queries[i] = "ret"
		}
		raw, mErr := json.Marshal(map[string]any{"queries": queries})
		if mErr != nil {
			t.Fatal(mErr)
		}
		return raw
	}
	// Pin the literal 1000, not just the symbol: a test sized by
	// maxBatchQueries passes if the constant drifts to 999/1001
	// while Python MAX_BATCH_QUERIES and service.go's 1000-entry
	// boundary stay at 1000 (a 1000-query batch the boundary admits
	// would then be refused here, or vice versa).
	if maxBatchQueries != 1000 {
		t.Fatalf("maxBatchQueries = %d, want literal 1000 (mirrors Python MAX_BATCH_QUERIES and service.go)", maxBatchQueries)
	}
	got, err := engine.FindBatch(context.Background(), batchOf(maxBatchQueries))
	if err != nil {
		t.Fatalf("%d queries rejected: %v", maxBatchQueries, err)
	}
	if got := calls.Load(); got != maxBatchQueries {
		t.Fatalf("backend calls = %d, want %d (one fan-out per query)", got, maxBatchQueries)
	}
	var envelope struct {
		Results []json.RawMessage `json:"results"`
	}
	if json.Unmarshal(got, &envelope) != nil || len(envelope.Results) != maxBatchQueries {
		t.Fatalf("max-size batch shape wrong: %s", got[:min(len(got), 120)])
	}
	calls.Store(0)
	if _, err := engine.FindBatch(context.Background(), batchOf(maxBatchQueries+1)); err == nil {
		t.Fatalf("%d queries accepted, want rejection", maxBatchQueries+1)
	}
	if got := calls.Load(); got != 0 {
		t.Fatalf("oversized batch dispatched %d backend calls, want 0", got)
	}
	got, err = engine.FindBatch(context.Background(), json.RawMessage(`{"queries":[]}`))
	if err != nil || string(got) != `{"results":[]}` {
		t.Fatalf("empty batch = %s, %v; want {\"results\":[]}", got, err)
	}
	if _, err := engine.FindBatch(context.Background(), json.RawMessage(`{"queries":null}`)); err == nil {
		t.Fatal("null queries accepted, want rejection " +
			"(null is not a list)")
	}
}

// TestPinnedBatchFanOutRunsEachQueryOnce pins the wave fan-out's
// exactly-once property: every query of every batch size -- empty,
// one, below/above one wave, exact waves, and a short final wave --
// reaches the backend exactly once, and the joined envelope carries
// each entry back in query order. Sizes straddle maxBatchFanOut
// (16) so a wave restarting one row late, a short final wave
// dropping its tail, or a reused-wave slot leaking a stale entry
// all fail here; counts are per query text, so a duplicate dispatch
// cannot hide behind a correct total.
func TestPinnedBatchFanOutRunsEachQueryOnce(t *testing.T) {
	pin := strings.Repeat("b", 64)
	var mu sync.Mutex
	seen := map[string]int{}
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query string `json:"query"`
		}
		defer r.Body.Close()
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("backend decode: %v", err)
		}
		mu.Lock()
		seen[body.Query]++
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"generation","result":{"matches":[]}}`))
	}))
	defer backend.Close()
	engine, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "generation")
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	if maxBatchFanOut != 16 {
		t.Fatalf("maxBatchFanOut = %d, want literal 16 (wave sizes below pin it)", maxBatchFanOut)
	}
	for _, n := range []int{0, 1, 15, 16, 17, 32, 40} {
		mu.Lock()
		seen = map[string]int{}
		mu.Unlock()
		queries := make([]string, n)
		for i := range queries {
			queries[i] = fmt.Sprintf("q%03d", i)
		}
		raw, mErr := json.Marshal(map[string]any{"queries": queries})
		if mErr != nil {
			t.Fatal(mErr)
		}
		got, err := engine.FindBatch(context.Background(), raw)
		if err != nil {
			t.Fatalf("n=%d: %v", n, err)
		}
		mu.Lock()
		counts := make(map[string]int, len(seen))
		for k, v := range seen {
			counts[k] = v
		}
		mu.Unlock()
		if len(counts) != n {
			t.Fatalf("n=%d: backend saw %d distinct queries, want %d (%v)", n, len(counts), n, counts)
		}
		for i, q := range queries {
			if counts[q] != 1 {
				t.Fatalf("n=%d query %d (%s): backend calls = %d, want exactly 1", n, i, q, counts[q])
			}
		}
		var envelope struct {
			Results []struct {
				Query string `json:"query"`
			} `json:"results"`
		}
		if err := json.Unmarshal(got, &envelope); err != nil {
			t.Fatalf("n=%d: envelope decode: %v", n, err)
		}
		if len(envelope.Results) != n {
			t.Fatalf("n=%d: envelope entries = %d, want %d", n, len(envelope.Results), n)
		}
		for i, q := range queries {
			if envelope.Results[i].Query != q {
				t.Fatalf("n=%d entry %d: query = %q, want %q (join must stay in query order)", n, i, envelope.Results[i].Query, q)
			}
		}
	}
}
