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

func TestBatchResponseLimitIncludesTheAssembledEnvelope(t *testing.T) {
	const limit = 8 << 20
	queries := []string{"first", "quoted \"<&>\nquery", "third"}
	index, artifact, generation := strings.Repeat("a", 64), strings.Repeat("b", 64), "fixture"
	for _, delta := range []int{-1, 0, 1} {
		t.Run(map[int]string{-1: "below", 0: "exact", 1: "above"}[delta], func(t *testing.T) {
			rows := make([]map[string]any, len(queries))
			results := make(map[string]map[string]any, len(queries))
			for i, query := range queries {
				result := map[string]any{"lsh_candidates": 1, "matches": []any{map[string]any{"checksum": index, "names": []string{""}, "score": 1}}}
				results[query] = result
				rows[i] = map[string]any{"query": query, "lsh_candidates": result["lsh_candidates"], "matches": result["matches"]}
			}
			baseline, err := json.Marshal(map[string]any{"results": rows})
			if err != nil {
				t.Fatal(err)
			}
			padding := limit + delta - len(baseline)
			// Go division/modulo truncate toward zero: a negative
			// padding (baseline already over the limit) would hand
			// strings.Repeat a negative count and panic, masking the
			// fixture-size bug as a crash. Name it instead.
			if padding < 0 {
				t.Fatalf("baseline response of %d bytes already exceeds limit %d", len(baseline), limit+delta)
			}
			nQueries := len(queries)
			for i, query := range queries {
				size := padding / nQueries
				if i < padding%nQueries {
					size++
				}
				result := results[query]
				result["matches"].([]any)[0].(map[string]any)["names"] = []string{strings.Repeat("x", size)}
			}
			expected, err := json.Marshal(map[string]any{"results": rows})
			if err != nil {
				t.Fatal(err)
			}
			if len(expected) != limit+delta {
				t.Fatalf("fixture response size=%d want=%d", len(expected), limit+delta)
			}
			// The handler runs on the server's own goroutines while the
			// test goroutine reads expected after FindBatch returns: gate
			// every handler read of expected/results and every t.Error*
			// behind mu, and reply with pre-marshalled bytes snapshotted
			// under mu so a handler never encodes the live maps while a
			// disconnected client is still being served. Close joins
			// outstanding handlers, but only at subtest end -- the next
			// delta iteration builds fresh fixtures, so a handler still
			// running when this subtest returns would race them.
			var mu sync.Mutex
			resultsJSON := make(map[string][]byte, len(results))
			for query, result := range results {
				raw, mErr := json.Marshal(map[string]any{"index_sha256": index, "artifact_sha256": artifact, "generation": generation, "result": result})
				if mErr != nil {
					t.Fatal(mErr)
				}
				resultsJSON[query] = raw
			}
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				mu.Lock()
				exp := expected
				resJSON := resultsJSON
				mu.Unlock()
				if r.URL.Path == "/find-batch" {
					_, _ = w.Write(exp)
					return
				}
				if r.URL.Path != "/find-pinned" {
					mu.Lock()
					t.Errorf("unexpected path %s", r.URL.Path)
					mu.Unlock()
					w.WriteHeader(404)
					return
				}
				var request struct {
					Query string `json:"query"`
				}
				if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
					mu.Lock()
					t.Error(err)
					mu.Unlock()
					w.WriteHeader(400)
					return
				}
				_, _ = w.Write(resJSON[request.Query])
			}))
			defer backend.Close()
			local, err := NewLocalEngine(backend.URL)
			if err != nil {
				t.Fatal(err)
			}
			defer local.CloseIdleConnections()
			pinned, err := NewPinnedSQLiteEngine(backend.URL, index, artifact, generation)
			if err != nil {
				t.Fatal(err)
			}
			defer pinned.CloseIdleConnections()
			body, err := json.Marshal(map[string]any{"queries": queries})
			if err != nil {
				t.Fatal(err)
			}
			for _, adapter := range []struct {
				name   string
				engine BatchEngine
			}{{"local", local}, {"pinned", pinned}} {
				t.Run(adapter.name, func(t *testing.T) {
					got, err := adapter.engine.FindBatch(context.Background(), body)
					mu.Lock()
					exp := expected
					mu.Unlock()
					if delta > 0 {
						if err == nil || err.Error() != "invalid engine response" || len(got) != 0 {
							t.Fatalf("oversized batch: bytes=%d error=%v", len(got), err)
						}
					} else if err != nil || !bytes.Equal(got, exp) {
						t.Fatalf("bounded batch: bytes=%d want=%d error=%v", len(got), len(exp), err)
					}
				})
			}
		})
	}
}
