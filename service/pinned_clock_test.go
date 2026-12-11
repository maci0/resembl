package service

import (
	"context"
	"math"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestPinnedClockZeroesLatency(t *testing.T) {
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
		// Under RESEMBL_NOW the request latency must be 0, like Python
		// monotonic_now; a wall-clock elapsed would be >0 and non-reproducible.
		// Read through snapshot() (the maps are written under mu by
		// record()) and require a recording: ranging an empty sums map
		// passes vacuously if the latency record ever vanished, so the
		// old loop could pass on zero items. Count must grow with i.
		key := [2]string{"/v1/find", "2xx"}
		sum, n, recorded := s.metrics.snapshot(key)
		if !recorded {
			t.Fatal("no /v1/find 2xx latency recorded: pinned-clock record vanished instead of zeroing")
		}
		if n != int64(i+1) {
			t.Fatalf("/v1/find 2xx count = %d, want %d", n, i+1)
		}
		// == would also pass -0.0 (equal to 0) and fail NaN only by
		// accident of NaN != everything; require positive zero so a
		// "-0.000000" sum line cannot render from a negative elapsed
		// a backwards pinned step produced.
		if sum != 0 || math.Signbit(sum) {
			t.Fatalf("pinned latency for %v = %v (signbit=%v), want +0", key, sum, math.Signbit(sum))
		}
	}
	out := s.metrics.render()
	if !strings.Contains(out, "resembl_service_uptime_seconds 0.000") {
		t.Fatalf("uptime not pinned: %s", out)
	}
}
