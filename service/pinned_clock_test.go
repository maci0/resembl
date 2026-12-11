package service

import (
	"context"
	"math"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

// TestPinnedClockLatenciesDecideNothing pins the refusal rule the
// Python server already applies in record_request: under
// RESEMBL_NOW every elapsed is 0 by construction, so bucketing it
// would read as measured instant success (a percentile at 0 that
// passes any regression). Pinned answers count in requests_total
// and in latency_unknown only — no duration bucket, sum, or count —
// and the exposition names the pin beside the (absent) figures.
// Uptime still renders 0.000 (a pinned instant is not a duration).
func TestPinnedClockLatenciesDecideNothing(t *testing.T) {
	t.Setenv("RESEMBL_NOW", "2024-06-01T12:00:00+00:00")
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 2; i++ {
		w := httptest.NewRecorder()
		s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
		if w.Code != 200 {
			t.Fatalf("status %d, want 200", w.Code)
		}
	}
	key := [2]string{"/v1/find", "2xx"}
	if sum, n, recorded := s.metrics.snapshot(key); recorded || n != 0 || sum != 0 {
		t.Fatalf("pinned latency recorded sum=%v count=%d recorded=%v, want no duration series", sum, n, recorded)
	}
	out := s.metrics.render()
	for _, want := range []string{
		"resembl_service_request_latency_unknown_total 2\n",
		"resembl_service_clock_pinned 1\n",
		"resembl_service_uptime_seconds 0.000",
		`resembl_service_requests_total{path="/v1/find",status="200"} 2`,
	} {
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	for _, absent := range []string{
		"resembl_service_request_duration_seconds_count{",
		"resembl_service_request_duration_seconds_sum{",
		"resembl_service_request_duration_seconds_bucket{",
	} {
		if strings.Contains(out, absent) {
			t.Fatalf("pinned render carries duration series %q (decides as measured):\n%s", absent, out)
		}
	}
	// Planted-fault guard: an unpinned service over the same handler
	// must still record a duration series, or the assertions above
	// would pass on a record() that dropped every latency.
	t.Setenv("RESEMBL_NOW", "")
	live, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := live.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	live.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if w.Code != 200 {
		t.Fatalf("live status %d, want 200", w.Code)
	}
	if _, n, recorded := live.metrics.snapshot(key); !recorded || n != 1 {
		t.Fatalf("live latency count=%d recorded=%v, want 1/true", n, recorded)
	}
	liveOut := live.metrics.render()
	if !strings.Contains(liveOut, "resembl_service_request_latency_unknown_total 0\n") || strings.Contains(liveOut, "resembl_service_clock_pinned") {
		t.Fatalf("live render mislabels pin/unknown:\n%s", liveOut)
	}
}

// TestSnapshotReportsNonFiniteOnlySeriesRecorded pins the triple
// snapshot() returns after a non-finite sample: record() refuses it
// as unknown (like Python), so no duration series exists --
// (0, 0, false) -- and the request counts only in
// latency_unknown. Counting it in +Inf with sum untouched shipped
// a fake huge latency beside genuine measurements.
func TestSnapshotReportsNonFiniteOnlySeriesRecorded(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, math.NaN())
	key := [2]string{"/v1/find", "2xx"}
	if sum, n, recorded := m.snapshot(key); sum != 0 || n != 0 || recorded {
		t.Fatalf("NaN-only snapshot = (%v, %d, %v), want (0, 0, false)", sum, n, recorded)
	}
	if out := m.render(); !strings.Contains(out, "resembl_service_request_latency_unknown_total 1\n") {
		t.Fatalf("NaN sample not counted unknown:\n%s", out)
	}
}

// TestSeedParsingMatchesPythonInt pins RESEMBL_SEED parsing to
// Python's int(seed, 10): arbitrary magnitude, single underscores
// between digits, modulo-2**64 folding into int64.
func TestSeedParsingMatchesPythonInt(t *testing.T) {
	valid := []struct {
		seed string
		want int64
	}{
		{"42", 42},
		{"+42", 42},
		{"-42", -42},
		{"0042", 42},
		{"4_2", 42},
		{"1_000_000", 1000000},
		{"9223372036854775807", math.MaxInt64},
		{"9223372036854775808", math.MinInt64},
		{"-9223372036854775808", math.MinInt64},
		{"-9223372036854775809", math.MaxInt64},
		{"18446744073709551616", 0},
		{"18446744073709551617", 1},
		{"99999999999999999999999999", -2537764290115403777},
	}
	for _, tc := range valid {
		got, err := parseSeed(tc.seed)
		if err != nil {
			t.Fatalf("parseSeed(%q) error: %v, want %d", tc.seed, err, tc.want)
		}
		if got != tc.want {
			t.Fatalf("parseSeed(%q) = %d, want %d", tc.seed, got, tc.want)
		}
	}
	for _, bad := range []string{"", "+", "-", "abc", "0x10", "0o17", "4__2", "_42", "42_", "4.2", "4 2"} {
		if _, err := parseSeed(bad); err == nil {
			t.Fatalf("parseSeed(%q) accepted, want error (Python int rejects)", bad)
		}
	}
	for _, seed := range []string{"9223372036854775808", "99999999999999999999999999", "4_2"} {
		t.Setenv("RESEMBL_SEED", seed)
		if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err != nil {
			t.Fatalf("New with RESEMBL_SEED=%q rejected: %v", seed, err)
		}
	}
	defer t.Setenv("RESEMBL_SEED", "")
	t.Setenv("RESEMBL_SEED", "0x10")
	if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err == nil {
		t.Fatal("New with RESEMBL_SEED=0x10 accepted, want rejection")
	}
}
