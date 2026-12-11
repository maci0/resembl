package service

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"runtime"
	"runtime/debug"
	"strings"
	"testing"
	"time"

	"github.com/maci0/resembl/service/internal/buildinfo"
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

// benchLevel names the instruction-set level this benchmark binary was
// built for, beside the shipped level (GOAMD64=v1 / GOARM64=v8.0, the
// Go defaults the Makefile/Dockerfile builds record). A figure without
// a level reads as the shipped level's; a GOEXPERIMENT=simd or wider
// level build times different code.
func benchLevel() string {
	level := map[string]string{"amd64": "GOAMD64", "arm64": "GOARM64"}[runtime.GOARCH]
	if level == "" {
		return "arch " + runtime.GOARCH + " (no shipped level named); " + buildinfo.String()
	}
	ship := "v1"
	if level == "GOARM64" {
		ship = "v8.0"
	}
	got := "default"
	if info, ok := debug.ReadBuildInfo(); ok {
		for _, s := range info.Settings {
			if s.Key == level && s.Value != "" {
				got = s.Value
			}
			if s.Key == "GOEXPERIMENT" && s.Value != "" {
				got += " GOEXPERIMENT=" + s.Value
			}
		}
	}
	return level + "=" + got + " (shipped " + level + "=" + ship + "); " + buildinfo.String()
}

func benchSvcLog(b *testing.B) *Service {
	b.Helper()
	b.Log("bench level: " + benchLevel())
	return benchSvc(b)
}

func BenchmarkServeFind(b *testing.B) {
	s := benchSvcLog(b)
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
	s := benchSvcLog(b)
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		req := httptest.NewRequest("GET", "/healthz", nil)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != http.StatusNoContent {
			b.Fatalf("status %d, want 204 (timing a refusal, not healthz)", w.Code)
		}
	}
}

func BenchmarkServeUnknownPath(b *testing.B) {
	s := benchSvcLog(b)
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		req, _ := http.NewRequest("GET", "http://x/nope", nil)
		req.URL.Path = "/nope\x01evil"
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != http.StatusNotFound {
			b.Fatalf("status %d, want 404 (timing a wrong path, not the unknown-path echo)", w.Code)
		}
	}
}

// benchSink keeps a benchmarked return value observable so the compiler
// cannot delete the call as dead code. Go has no black_box; a
// package-level sink the loop writes (and a final read keeps) is the
// idiom testing.B sinks use. A bench that decides nothing must still
// not time an empty path.
var benchSink string

func BenchmarkNewRequestIDUnseeded(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	// newRequestID branches on RESEMBL_SEED: an inherited seed in the
	// shell that runs `go test -bench` would time the seeded draw
	// under the unseeded name and the two figures would compare
	// different work. Unset wins over inherited; b.Setenv restores
	// the caller's value after the bench.
	if v, present := os.LookupEnv("RESEMBL_SEED"); present && strings.TrimSpace(v) != "" {
		b.Logf("RESEMBL_SEED inherited; unsetting for the unseeded bench (restored after)")
	}
	b.Setenv("RESEMBL_SEED", "")
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		benchSink = newRequestID()
	}
}

func BenchmarkNewRequestIDSeeded(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	b.Setenv("RESEMBL_SEED", "42")
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		benchSink = newRequestID()
	}
}

func BenchmarkMetricsRender(b *testing.B) {
	s := benchSvcLog(b)
	for i := 0; i < 1000; i++ {
		s.metrics.record("/v1/find", 200, 0.001)
	}
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		benchSink = s.metrics.render()
	}
}

func BenchmarkMetricsRecord(b *testing.B) {
	s := benchSvcLog(b)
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
	b.Log("bench level: " + benchLevel())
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
	// One untimed dispatch warms the pooled connection before the
	// clock: b.N calibration would otherwise fold the first dial
	// into the smallest measured run and the connection setup would
	// sit in whichever figure happened to measure it.
	if _, err := pinned.Find(context.Background(), body); err != nil {
		b.Fatal(err)
	}
	for i := 0; i < b.N; i++ {
		raw, err := pinned.Find(context.Background(), body)
		if err != nil {
			b.Fatal(err)
		}
		benchSink = string(raw)
	}
}
