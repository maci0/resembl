package service

import (
	"context"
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
