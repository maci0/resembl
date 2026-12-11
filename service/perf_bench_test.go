package service

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func benchSvc(b *testing.B) *Service {
	b.Helper()
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 8, time.Second)
	if err != nil {
		b.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		b.Fatal(err)
	}
	return s
}

func BenchmarkServeFind(b *testing.B) {
	s := benchSvc(b)
	body := `{"query":"ret"}`
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer x")
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != 200 {
			b.Fatalf("status %d", w.Code)
		}
	}
}

func BenchmarkServeHealthz(b *testing.B) {
	s := benchSvc(b)
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		req := httptest.NewRequest("GET", "/healthz", nil)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
	}
}

func BenchmarkServeUnknownPath(b *testing.B) {
	s := benchSvc(b)
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		req, _ := http.NewRequest("GET", "http://x/nope", nil)
		req.URL.Path = "/nope\x01evil"
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
	}
}

func BenchmarkNewRequestIDUnseeded(b *testing.B) {
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		_ = newRequestID()
	}
}

func BenchmarkNewRequestIDSeeded(b *testing.B) {
	b.Setenv("RESEMBL_SEED", "42")
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		_ = newRequestID()
	}
}

func BenchmarkMetricsRender(b *testing.B) {
	s := benchSvc(b)
	for i := 0; i < 1000; i++ {
		s.metrics.record("/v1/find", 200, 0.001)
	}
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		_ = s.metrics.render()
	}
}

func BenchmarkMetricsRecord(b *testing.B) {
	s := benchSvc(b)
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		s.metrics.record("/v1/find", 200, 0.001)
	}
}

// BenchmarkFindPinnedSingle measures one pinned dispatch against a stub
// backend. The batch fan-out stays sequential by design: every pinned
// query runs under the engine's BEGIN IMMEDIATE writer fence, so
// concurrent dispatches would serialize (or collide) server-side anyway.
func BenchmarkFindPinnedSingle(b *testing.B) {
	index, artifact, generation := strings.Repeat("a", 64), strings.Repeat("b", 64), "gen"
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"index_sha256": index, "artifact_sha256": artifact, "generation": generation, "result": map[string]any{"matches": []any{}}})
	}))
	defer backend.Close()
	pinned, err := NewPinnedSQLiteEngine(backend.URL, index, artifact, generation)
	if err != nil {
		b.Fatal(err)
	}
	defer pinned.CloseIdleConnections()
	body := json.RawMessage(`{"query":"ret"}`)
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		if _, err := pinned.Find(context.Background(), body); err != nil {
			b.Fatal(err)
		}
	}
}
