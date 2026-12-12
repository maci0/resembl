package service

import (
	"context"
	"io"
	"math"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// stepClock advances by step on every read: each now() call is a
// tick, so a record that reads the clock after the drain sees a
// strictly larger elapsed than one captured at handler return.
type stepClock struct {
	mu   sync.Mutex
	t    time.Time
	base time.Time
	step time.Duration
}

func (c *stepClock) now() time.Time {
	c.mu.Lock()
	defer c.mu.Unlock()
	r := c.t
	c.t = c.t.Add(c.step)
	return r
}

// advance moves the clock by one step without a read, so work that
// happens between clock reads (the post-return body drain) still
// shows up in the next read's elapsed.
func (c *stepClock) advance() {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.t = c.t.Add(c.step)
}

func (c *stepClock) ticks() int64 {
	c.mu.Lock()
	defer c.mu.Unlock()
	// Floor division, not Go's truncating Duration division: a
	// backwards step (negative elapsed) must read negative, not
	// collapse toward zero (e.g. -1ns/5s truncates to 0, hiding a
	// clock that moved backwards by less than one step). A zero
	// step would panic the division below; read as 0 ticks instead,
	// so a misconfigured clock fails the verdict, not the runner.
	if c.step == 0 {
		return 0
	}
	elapsed := c.t.Sub(c.base)
	// The one quotient outside int64: MinInt64 / -1 is 2^63, which Go
	// wraps to MinInt64 -- the opposite sign, reading as a huge
	// backwards tick count. Saturate to MaxInt64 (the floor is
	// unrepresentable) instead of wrapping.
	if elapsed == time.Duration(math.MinInt64) && c.step == -1 {
		return math.MaxInt64
	}
	q := elapsed / c.step
	if elapsed%c.step != 0 && (elapsed < 0) != (c.step < 0) {
		q--
	}
	return int64(q)
}

// slowDrainBody advances the step clock a full step per drained
// chunk, so the handler's bounded body-drain cleanup (after handler
// return) is visible to a post-drain clock read. The advance is what
// the step clock alone cannot give: its ticks happen only on reads
// and the drain never reads the clock, so a clock that only ticks on
// reads let a post-drain record pass with the same figure as the
// handler-return capture (planting that fault stayed green).
// Advancing inside Read makes drain time visible to any later read,
// whatever the wall time -- no sleep needed: the verdict is in step
// units, and the sleep only added ~100ms of real time per run.
type slowDrainBody struct {
	r       io.Reader
	clock   *stepClock
	drained *atomic.Int64
}

func (b *slowDrainBody) Read(p []byte) (int, error) {
	n, err := b.r.Read(p)
	// Advance only on a data-bearing read: the drain's terminating
	// EOF read moves no bytes, and charging it a step made the tick
	// verdict count io.Copy's read pattern (one data read plus one
	// EOF read for an 11-byte body) instead of drained work. A chunk
	// is bytes drained; EOF is the absence of one.
	if n > 0 && b.clock != nil {
		b.clock.advance()
	}
	if b.drained != nil {
		b.drained.Add(int64(n))
	}
	return n, err
}

func (b *slowDrainBody) Close() error { return nil }

// TestLatencyExcludesBodyDrainCleanup pins the timed region: the
// latency recorded for a request must be the handler's work, not the
// post-return drain of an unread body. Every drained chunk advances
// the clock a full step, so a record that reads the clock only after
// the drain records at least one extra step over the capture at
// handler return; the recorded sum must stay below two steps, the
// handler-return figure (started + capture). The drained count and final tick prove the
// drain (and its clock advance) actually ran before the verdict, so
// the test cannot pass over a never-drained path.
func TestLatencyExcludesBodyDrainCleanup(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	base := time.Date(2024, 6, 1, 12, 0, 0, 0, time.UTC)
	clock := &stepClock{t: base, base: base, step: 5 * time.Second}
	s.metrics.now = clock.now // started already read the real clock at New; re-pin for the request
	// Re-pin started to the clock's base without a now() read: seeding
	// via clock.now() spends a tick the tick-count verdict below then
	// has to include, so the arithmetic counts this test's own read
	// alongside the handler's. With started at base, the request's
	// started read returns base, the handler-return capture returns
	// base+step (elapsed exactly one step), and the drain's advance
	// lands the clock at base+3*step (capture read + drain advance).
	s.metrics.started = clock.base
	var drained atomic.Int64
	req := httptest.NewRequest("GET", "/healthz", &slowDrainBody{r: strings.NewReader("left-unread"), clock: clock, drained: &drained})
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 204 {
		t.Fatalf("status %d, want 204", w.Code)
	}
	key := [2]string{"/healthz", "2xx"}
	sum, n, ok := s.metrics.snapshot(key)
	if !ok {
		t.Fatal("no /healthz latency recorded: the region vanished instead of being bounded")
	}
	// The drain must have run for this verdict to mean anything:
	// every byte of the unread body consumed, and the clock advanced
	// exactly past the handler-return capture: started read (1 tick),
	// capture read (1 tick) and one drain advance per chunk (the
	// 11-byte body drains in one chunk at io.Copy's buffer size) land
	// at 3 ticks. Exactly, not at least: a further tick means an
	// extra clock read in the record path after the capture, which
	// is the drain-charged shape this gate exists to refuse.
	if got := drained.Load(); got != int64(len("left-unread")) {
		t.Fatalf("cleanup drain consumed %d bytes, want %d (work never reached the drain)", got, len("left-unread"))
	}
	if got := clock.ticks(); got != 3 {
		t.Fatalf("step clock advanced %d ticks, want exactly 3 (started + capture reads, one drain advance); drain advance or capture order changed", got)
	}
	// Bound in the clock's own units, not a hand-inlined 10: the
	// handler-return capture is started+step (one step), and one
	// extra step from a drain-charged read makes exactly two steps.
	// A literal 10 here silently stops testing the exclusion if the
	// step size above ever changes (step 6s: a drain-charged record
	// sums 12s and this literal still passes it).
	// Assert the integer ns lane (sumsNs, via snapshotNs) exactly:
	// converting the float sum back with int64(sum*1e9) truncates
	// toward zero (a sum 1ns short of one step reads as in-bounds),
	// loses low bits above 2^53 ns through binary float, and is
	// implementation-defined for NaN/Inf/huge sums (Go yields
	// MinInt64, aliasing the same verdict) -- the shipped render
	// lane is integer ns, so the bound belongs there. The float
	// lane gets a negated containment (true for NaN; a plain
	// disjunction passes NaN vacuously) with bounds converted
	// once from the step.
	loNs := int64(clock.step)
	hiNs := 2 * loNs
	sumNs, hasNs := s.metrics.snapshotNs(key)
	lo := float64(clock.step) / float64(time.Second)
	hi := float64(2*clock.step) / float64(time.Second)
	if !hasNs || sumNs < loNs || sumNs >= hiNs || !(sum >= lo && sum < hi) {
		t.Fatalf("recorded latency %v (%dns, recorded=%v) includes post-return drain cleanup, want handler-return capture (>=%s, <%s)", sum, sumNs, hasNs, clock.step, 2*clock.step)
	}
	if n != 1 {
		t.Fatalf("/healthz count %d, want 1", n)
	}
}

// TestStepClockZeroStepDoesNotPanic pins ticks() on a zero step:
// the division by step must not panic the runner. A zero-step clock
// reads 0 ticks, so a misconfigured fixture fails the verdict it
// feeds rather than crashing the test binary.
func TestStepClockZeroStepDoesNotPanic(t *testing.T) {
	clock := &stepClock{step: 0}
	if got := clock.ticks(); got != 0 {
		t.Fatalf("zero-step ticks = %d, want 0", got)
	}
}

// TestStepClockTicksFloorsNegativeElapsed pins ticks() as floor
// division in both signs: Go's truncating Duration division collapses
// a backwards step toward zero (elapsed -6s / step 5s truncates to -1,
// floor is -2; -1ns/5s truncates to 0), hiding a clock that moved
// backwards. Every other scoped ticks verdict has elapsed >= 0, where
// truncating and floor division agree, so a truncating mutant passed
// them all. A negative step mirrors it: elapsed 6s / step -5s floors
// to -2, not the truncating -1. Same-sign remainders are the paired
// lane: floor equals truncation there (6s/5s = 1, -6s/-5s = 1), so a
// ticks() that decremented on every remainder would pass every
// opposite-sign and exact-multiple case above while reading those
// one step low.
func TestStepClockTicksFloorsNegativeElapsed(t *testing.T) {
	base := time.Date(2024, 6, 1, 12, 0, 0, 0, time.UTC)
	for _, tc := range []struct {
		name  string
		step  time.Duration
		delta time.Duration
		want  int64
	}{
		{"backwards past one step", 5 * time.Second, -6 * time.Second, -2},
		{"backwards under one step", 5 * time.Second, -time.Nanosecond, -1},
		{"backwards exact step", 5 * time.Second, -5 * time.Second, -1},
		{"negative step forward", -5 * time.Second, 6 * time.Second, -2},
		{"negative step exact", -5 * time.Second, 5 * time.Second, -1},
		{"forward past one step", 5 * time.Second, 6 * time.Second, 1},
		{"forward under one step", 5 * time.Second, time.Nanosecond, 0},
		{"both negative past one step", -5 * time.Second, -6 * time.Second, 1},
		{"both negative under one step", -5 * time.Second, -time.Nanosecond, 0},
		// The one quotient that does not fit int64: MinInt64 / -1 is
		// 2^63, and Go wraps it to MinInt64 (opposite sign). ticks()
		// saturates it to MaxInt64 instead of reading negative.
		{"minimum duration over negative unit step saturates", -time.Nanosecond, time.Duration(math.MinInt64), math.MaxInt64},
	} {
		t.Run(tc.name, func(t *testing.T) {
			clock := &stepClock{t: base.Add(tc.delta), base: base, step: tc.step}
			if got := clock.ticks(); got != tc.want {
				t.Fatalf("ticks(delta=%s, step=%s) = %d, want floor %d", tc.delta, tc.step, got, tc.want)
			}
		})
	}
}

// TestLatencyStillRecordsHandlerWork guards the other direction (paired floor cases above): the
// capture must not drop or zero real work. Completed finds record
// under their class and count, with a positive recorded sum.
func TestLatencyStillRecordsHandlerWork(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	// Pin a step clock so "real work recorded" is judged in the
	// clock's own units, not wall time under load: each request must
	// contribute exactly one step (started read to handler-return
	// capture), so two finds sum to exactly two steps. The count
	// alone passed a record that zeroed every elapsed (a capture
	// reading started twice, or a record that clamped a positive
	// elapsed to 0): the count read 2 while sum/count rendered 0.
	// A wall-clock run cannot assert the sum: a fast machine could
	// legitimately capture near-zero, and a loaded one would flake
	// against any fixed bound.
	base := time.Date(2024, 6, 1, 12, 0, 0, 0, time.UTC)
	clock := &stepClock{t: base, base: base, step: 5 * time.Second}
	s.metrics.now = clock.now
	s.metrics.started = clock.base
	for i := 0; i < 2; i++ {
		w := httptest.NewRecorder()
		s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
		if w.Code != 200 {
			t.Fatalf("status %d, want 200", w.Code)
		}
	}
	sum, n, _ := s.metrics.snapshot([2]string{"/v1/find", "2xx"})
	if n != 2 {
		t.Fatalf("/v1/find count %d, want 2 (recorded, not dropped)", n)
	}
	// Exact, in step units: two requests x one step each. Assert
	// both shipped lanes directly, never a float round-trip:
	// int64(sum*1e9) is implementation-defined above MaxInt64 ns
	// (and for NaN/Inf), where Go yields MinInt64, so a poisoned
	// or saturated float sum aliases the same verdict as a short
	// sum and a one-ns miss below one float ulp at 5e9 (~9.5e-7s,
	// i.e. ~954ns) passes silently. The integer ns lane (sumsNs,
	// via snapshotNs) carries the exact total; the float lane is
	// pinned bit-exact (5.0+5.0 is exact), with the negated
	// comparison doubling as the NaN guard.
	wantSumNs := int64(2 * clock.step)
	sumNs, hasNs := s.metrics.snapshotNs([2]string{"/v1/find", "2xx"})
	if !hasNs || sumNs != wantSumNs {
		t.Fatalf("/v1/find ns sum %dns (recorded=%v), want exactly %dns (2 requests x one step: work was recorded, not zeroed)", sumNs, hasNs, wantSumNs)
	}
	if !(sum == 10.0) {
		t.Fatalf("/v1/find float sum %v, want exactly 10 (2 x 5s step)", sum)
	}
	// One started read and one capture read per request, and no
	// further reads in the record path: 4 ticks. An extra read here
	// is another elapsed read whose value could silently replace
	// the capture's.
	if got := clock.ticks(); got != 4 {
		t.Fatalf("step clock advanced %d ticks, want exactly 4 (started + capture per request); record path read the clock again", got)
	}
}

// TestFiniteLatencyAboveTopBucketStillSums pins the sum/count contract
// for finite samples past the top bound: 31s requests count only in
// +Inf but must still contribute to _sum, or sum/count renders an
// average of 0 for a series whose every observation is in +Inf.
// Non-finite and negative samples contribute nothing and enter no
// bucket, sum, or count: record() refuses them as unknown
// (latency_unknown), mirroring Python's record_request. They must
// not land in the first finite bucket as if they were 0, nor in
// +Inf as fake huge latencies. The finite negative (-1s, a
// backwards clock step) is the reachable production case: dropping
// record's negative guard bucketed it as the fastest sample with
// a -1 sum, and the NaN/Inf-only loop left that green.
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
	// Exact top-bound edge: 30s is <= the largest bound, so it counts
	// in le="30" (and therefore only there among finite buckets);
	// 31s above counts solely in +Inf. A ">=" for the aboveAll test
	// would push the exact-bound sample to +Inf alone while the
	// 31s probe below still passed. 30.0 and 31.0 are exact in
	// binary floating point, so == and the rendered labels are exact.
	atBound := newMetrics()
	atBound.record("/v1/find", 200, 30.0)
	if got, n, _ := atBound.snapshot(key); got != 30.0 || n != 1 {
		t.Fatalf("at-top-bound sum/count = %v/%d, want 30/1", got, n)
	}
	atBound.mu.Lock()
	// Derived from latencyBuckets, not a literal 8: a bound inserted
	// above 30's predecessor would leave 8 pointing at the old top
	// lane while the rendered le="30" line below still passed via
	// cumulative prefix sums, hiding the mis-bucketed sample.
	atBoundTop := atBound.buckets[[3]interface{}{"/v1/find", "2xx", len(latencyBuckets) - 1}]
	atBound.mu.Unlock()
	if atBoundTop != 1 {
		t.Fatalf("exact top-bound sample in le=30 bucket = %d, want 1", atBoundTop)
	}
	if out := atBound.render(); !strings.Contains(out, "le=\"30\"} 1") {
		t.Fatalf("exact top-bound sample must count in le=30: %s", out)
	}
	m := newMetrics()
	m.record("/v1/find", 200, 31.0)
	m.record("/v1/find", 200, 31.0)
	if got, n, _ := m.snapshot(key); got != 62.0 || n != 2 {
		t.Fatalf("finite above-top sum/count = %v/%d, want 62/2 (31+31)", got, n)
	}
	// Above-top samples count only in +Inf, by exact count: cumulative
	// finite buckets must all read 0 while +Inf reads 2. Scoping to the
	// rendered label set pins the bucket indexes derived from
	// latencyBuckets rather than a literal index that silently
	// re-points when a bound is inserted above 30's predecessor.
	aboveTopOut := m.render()
	// The line prefix is fixed for every label: build it once instead
	// of re-concatenating the same constant per label. Same bytes.
	const bucketPrefix = `resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="`
	// Refuse an empty label table: the loop below is the only proof
	// an above-top sample leaked into no finite bucket, so zero
	// iterations would pass the gate over no cases (a truncated
	// latencyBuckets would shrink the labels with it). Pin the
	// case count, derived from latencyBuckets, not a literal.
	if len(latencyBucketLabels) == 0 || len(latencyBucketLabels) != len(latencyBuckets) {
		t.Fatalf("latency bucket labels = %d, want one per bound (%d): leak loop would run over fewer cases than buckets", len(latencyBucketLabels), len(latencyBuckets))
	}
	for _, label := range latencyBucketLabels {
		wantLine := bucketPrefix + label + `"} 0`
		if !strings.Contains(aboveTopOut, wantLine) {
			t.Fatalf("above-top sample leaked into finite bucket le=%q: %s", label, aboveTopOut)
		}
	}
	if wantLine := `resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="+Inf"} 2`; !strings.Contains(aboveTopOut, wantLine) {
		t.Fatalf("above-top samples must count only in +Inf: %s", aboveTopOut)
	}
	for _, bad := range []float64{math.NaN(), math.Inf(1), math.Inf(-1), -1.0, -0.001, math.Float64frombits(0x8000000000000001)} {
		m := newMetrics()
		m.record("/v1/find", 200, bad)
		if got, n, recorded := m.snapshot(key); got != 0 || n != 0 || recorded {
			t.Fatalf("non-finite or negative sample snapshot = (%v, %d, %v), want (0, 0, false): no bucket/sum/count", got, n, recorded)
		}
		m.mu.Lock()
		firstBucket := m.buckets[[3]interface{}{"/v1/find", "2xx", 0}]
		m.mu.Unlock()
		if firstBucket != 0 {
			t.Fatalf("non-finite or negative sample landed in first finite bucket")
		}
		out := m.render()
		if strings.Contains(out, "NaN") || strings.Contains(out, "resembl_service_request_duration_seconds_bucket{") {
			t.Fatalf("non-finite or negative sample must enter no bucket: %s", out)
		}
		if wantLine := "resembl_service_request_latency_unknown_total 1\n"; !strings.Contains(out, wantLine) {
			t.Fatalf("non-finite or negative sample must count only as unknown (%q): %s", wantLine, out)
		}
	}
	m = newMetrics()
	m.record("/v1/find", 200, math.MaxFloat64)
	m.record("/v1/find", 200, math.MaxFloat64)
	// Saturation means exactly the ceiling: a finiteness-only check
	// also passed a record that saturates to any smaller ceiling (or
	// reset the sum to 0 on overflow) -- pin the value itself.
	if got, _, _ := m.snapshot(key); got != math.MaxFloat64 {
		t.Fatalf("finite overflow sum = %v, want saturation at %v", got, math.MaxFloat64)
	}
}

// TestSignedZeroLatencyIsAccepted pins the signed-zero lane: -0.0 is
// not < 0, so record accepts it (count 1, first bucket, +0 sum bits);
// a guard regressed to seconds <= 0 would refuse it as unknown while
// the refused-lane loop above (which has no accepted-zero case) stayed
// green. Bit-compare the sum: == cannot tell +0 from -0, and a -0 sum
// renders "-0.000000".
func TestSignedZeroLatencyIsAccepted(t *testing.T) {
	for _, zero := range []float64{0.0, math.Copysign(0, -1)} {
		m := &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
		m.record("/v1/find", 200, zero)
		sum, n, recorded := m.snapshot([2]string{"/v1/find", "2xx"})
		if !recorded || n != 1 || math.Float64bits(sum) != math.Float64bits(0.0) {
			t.Fatalf("zero lane bits %x: sum/count/recorded = %v/%d/%v, want +0 bits/1/true", math.Float64bits(zero), sum, n, recorded)
		}
		if out := m.render(); !strings.Contains(out, `le="0.001"} 1`) || strings.Contains(out, "-0.000000") {
			t.Fatalf("zero lane must land in first bucket with +0 sum:\n%s", out)
		}
	}
}

// TestNegativeUptimeClampsToZero pins that a backwards clock step
// between started and a scrape renders uptime 0.000, not a negative
// duration a rate() would read as a restart (paired signed-zero case above).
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
