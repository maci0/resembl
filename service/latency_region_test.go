package service

import (
	"context"
	"io"
	"math"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

// stepClock advances by step on every read: each now() call is a
// tick, so a record that reads the clock after the drain sees a
// strictly larger elapsed than one captured at handler return.
type stepClock struct {
	mu   sync.Mutex
	t    time.Time
	step time.Duration
}

func (c *stepClock) now() time.Time {
	c.mu.Lock()
	defer c.mu.Unlock()
	r := c.t
	c.t = c.t.Add(c.step)
	return r
}

// slowDrainBody sleeps in Read, so the handler's bounded body-drain
// cleanup runs after handler return and a post-drain clock read
// would include it.
type slowDrainBody struct{ r io.Reader }

func (b *slowDrainBody) Read(p []byte) (int, error) {
	time.Sleep(50 * time.Millisecond)
	return b.r.Read(p)
}

func (b *slowDrainBody) Close() error { return nil }

// TestLatencyExcludesBodyDrainCleanup pins the timed region: the
// latency recorded for a request must be the handler's work, not the
// post-return drain of an unread body. The step clock advances 5s
// per read, so a record that reads the clock only after the drain
// records at least two extra steps (>=10s) over the capture at
// handler return; the recorded sum must stay at the handler-return
// figure (<5s identifies exactly one extra step: started + capture).
func TestLatencyExcludesBodyDrainCleanup(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	clock := &stepClock{t: time.Date(2024, 6, 1, 12, 0, 0, 0, time.UTC), step: 5 * time.Second}
	s.metrics.now = clock.now // started already read the real clock at New; re-pin for the request
	// Re-pin started so the request's started and captures share the step clock.
	s.metrics.started = clock.now()
	req := httptest.NewRequest("GET", "/healthz", &slowDrainBody{r: strings.NewReader("left-unread")})
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 204 {
		t.Fatalf("status %d, want 204", w.Code)
	}
	key := [2]string{"/healthz", "2xx"}
	sum, ok := s.metrics.sums[key]
	if !ok {
		t.Fatal("no /healthz latency recorded: the region vanished instead of being bounded")
	}
	if sum >= 10 {
		t.Fatalf("recorded latency %vs includes post-return drain cleanup, want handler-return capture (<10s)", sum)
	}
	if n := s.metrics.counts[key]; n != 1 {
		t.Fatalf("/healthz count %d, want 1", n)
	}
}

// TestLatencyStillRecordsHandlerWork guards the other direction: the
// capture must not drop or zero real work. Completed finds record
// under their class and count.
func TestLatencyStillRecordsHandlerWork(t *testing.T) {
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
	if n := s.metrics.counts[[2]string{"/v1/find", "2xx"}]; n != 2 {
		t.Fatalf("/v1/find count %d, want 2 (recorded, not dropped)", n)
	}
}

// TestFiniteLatencyAboveTopBucketStillSums pins the sum/count contract
// for finite samples past the top bound: 31s requests count only in
// +Inf but must still contribute to _sum, or sum/count renders an
// average of 0 for a series whose every observation is in +Inf.
// Non-finite samples contribute nothing; -Inf must not land in the
// first finite bucket as if it were 0.
func TestFiniteLatencyAboveTopBucketStillSums(t *testing.T) {
	newMetrics := func() *serviceMetrics {
		return &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
	}
	key := [2]string{"/v1/find", "2xx"}
	m := newMetrics()
	m.record("/v1/find", 200, 31.0)
	m.record("/v1/find", 200, 31.0)
	if got := m.sums[key]; got != 62.0 {
		t.Fatalf("finite above-top sum = %v, want 62 (31+31)", got)
	}
	if n := m.counts[key]; n != 2 {
		t.Fatalf("count = %d, want 2", n)
	}
	for _, bad := range []float64{math.NaN(), math.Inf(1), math.Inf(-1)} {
		m := newMetrics()
		m.record("/v1/find", 200, bad)
		if got := m.sums[key]; got != 0 {
			t.Fatalf("non-finite sample contributed %v to sum, want 0", got)
		}
		if m.buckets[[3]interface{}{"/v1/find", "2xx", 0}] != 0 {
			t.Fatalf("non-finite sample landed in first finite bucket")
		}
		out := m.render()
		if strings.Contains(out, "NaN") || !strings.Contains(out, "le=\"+Inf\"} 1") {
			t.Fatalf("non-finite sample must count only in +Inf")
		}
	}
	m = newMetrics()
	m.record("/v1/find", 200, math.MaxFloat64)
	m.record("/v1/find", 200, math.MaxFloat64)
	if got := m.sums[key]; math.IsInf(got, 0) || math.IsNaN(got) {
		t.Fatalf("finite overflow sum = %v, want finite saturation", got)
	}
}

// TestNegativeUptimeClampsToZero pins that a backwards clock step
// between started and a scrape renders uptime 0.000, not a negative
// duration a rate() would read as a restart.
func TestNegativeUptimeClampsToZero(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
		started:  time.Date(2024, 6, 1, 12, 0, 0, 0, time.UTC),
		now:      func() time.Time { return time.Date(2024, 6, 1, 11, 0, 0, 0, time.UTC) },
	}
	if out := m.render(); !strings.Contains(out, "resembl_service_uptime_seconds 0.000") {
		t.Fatalf("negative uptime not clamped")
	}
}
