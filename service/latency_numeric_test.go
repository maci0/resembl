package service

import (
	"math"
	"strconv"
	"strings"
	"testing"
)

// TestNonFiniteAndNegativeLatencyCannotPoisonMetrics pins numeric
// correctness of the latency histogram: a NaN/+Inf/-Inf elapsed
// (a backwards wall-clock step can also make a real elapsed
// negative) must not render as NaN/+Inf/negative in the Prometheus
// exposition, nor poison the running sum for later valid samples.
// record refuses non-finite and negative samples as unknown
// (latency_unknown, no bucket/sum/count), exactly as Python's
// record_request and latency_region_test.go pin: clamping a fake
// sample to 0 or +Inf would ship a false instant/huge latency.
// MaxFloat64 is finite and saturates instead. The follow-up sample
// still lands, so the sum bits stay exact after the bad lane.
func TestNonFiniteAndNegativeLatencyCannotPoisonMetrics(t *testing.T) {
	for _, tc := range []struct {
		name    string
		seconds float64
		// wantSum is the exact sum after the bad sample plus the
		// 0.001 follow-up; wantFirstBucket is the cumulative le=0.001
		// count; wantCount/wantUnknown pin the histogram count and
		// the unknown counter separately, so a refused lane that
		// silently entered the histogram (the old clamp/+Inf form)
		// fails on both axes. Max finite saturates the sum at
		// MaxFloat64 (Max+0.001 rounds back) and lands above the top
		// bound; every refused case leaves sum/count at the
		// follow-up alone with one unknown.
		wantSum         float64
		wantFirstBucket int64
		wantCount       int64
		wantUnknown     int64
	}{
		{"NaN", math.NaN(), 0.001, 1, 1, 1},
		{"+Inf", math.Inf(1), 0.001, 1, 1, 1},
		{"-Inf", math.Inf(-1), 0.001, 1, 1, 1},
		{"negative", -3, 0.001, 1, 1, 1},
		{"max finite", math.MaxFloat64, math.MaxFloat64, 1, 2, 0},
		// Negative zero is not < 0, so record accepts it; adding it
		// to the zero sum must still render "0.000000", never
		// "-0.000000".
		{"negative zero", math.Copysign(0, -1), 0.001, 2, 2, 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			m := &serviceMetrics{
				requests: make(map[[2]string]int64),
				buckets:  make(map[[3]interface{}]int64),
				sums:     make(map[[2]string]float64),
				counts:   make(map[[2]string]int64),
			}
			m.record("/v1/find", 200, tc.seconds)
			m.record("/v1/find", 200, 0.001)
			out := m.render()
			key := [2]string{"/v1/find", "2xx"}
			// snapshot takes mu: record writes these maps under mu from
			// handler goroutines, so a direct map read races with a
			// concurrent record (and can tear the sum/count pair).
			sum, n, _ := m.snapshot(key)
			if math.IsNaN(sum) || math.IsInf(sum, 0) {
				t.Fatalf("sum poisoned by %v sample: %v", tc.seconds, sum)
			}
			// Bit compare, never ==: == cannot tell -0 from +0, so a
			// sum that kept the negative-zero sign bit would pass
			// here and only the rendered-line scan below could
			// catch it (and only when no follow-up sample washed
			// the sign away, as the lone -0 block after this loop
			// pins). Sibling lanes below compare bits for the
			// same reason.
			if math.Float64bits(sum) != math.Float64bits(tc.wantSum) {
				t.Fatalf("sum after %v sample + 0.001 follow-up = %v (%x), want %v (%x)", tc.seconds, sum, math.Float64bits(sum), tc.wantSum, math.Float64bits(tc.wantSum))
			}
			if n != tc.wantCount {
				t.Fatalf("count = %d, want %d", n, tc.wantCount)
			}
			m.mu.Lock()
			unknown := m.latencyUnknown
			m.mu.Unlock()
			if unknown != tc.wantUnknown {
				t.Fatalf("latency_unknown = %d, want %d", unknown, tc.wantUnknown)
			}
			if wantUnknownLine := "resembl_service_request_latency_unknown_total " + strconv.FormatInt(tc.wantUnknown, 10); !strings.Contains(out, wantUnknownLine) {
				t.Fatalf("after %v sample + 0.001 follow-up, want %q:\n%s", tc.seconds, wantUnknownLine, out)
			}
			if strings.Contains(out, "NaN") {
				t.Fatalf("NaN in exposition:\n%s", out)
			}
			// Cumulative le=0.001 line: pins where the bad sample
			// landed (see wantFirstBucket), so a clamp change that
			// moved NaN/-Inf/max between the first bucket and +Inf
			// fails here instead of passing on a finite sum.
			wantFirst := `path="/v1/find",status_class="2xx",le="0.001"} ` + strconv.FormatInt(tc.wantFirstBucket, 10)
			if !strings.Contains(out, wantFirst) {
				t.Fatalf("after %v sample + 0.001 follow-up, want cumulative %q:\n%s", tc.seconds, wantFirst, out)
			}
			// The sum line must be a finite decimal, never +Inf/-Inf/NaN.
			// Parse it: a prefix check alone would miss a value like
			// "1e999" rendered for a poisoned sum, and ParseFloat
			// rejects +Inf spellings only via range error wrapping --
			// so check finiteness on the parsed value itself.  The
			// signbit check catches -0.000000, which compares >= 0.
			// Fail when no sum line matched at all: a render that
			// dropped the series (or renamed it) would otherwise pass
			// this loop having checked nothing.
			foundSum := false
			// IndexByte scan instead of strings.Split: Split allocates
			// a substring slice for every rendered line just to find the
			// one sum line this check reads.
			for rest := out; len(rest) > 0; {
				line := rest
				if nl := strings.IndexByte(rest, '\n'); nl >= 0 {
					line, rest = rest[:nl], rest[nl+1:]
				} else {
					rest = ""
				}
				if strings.HasPrefix(line, "resembl_service_request_duration_seconds_sum") {
					foundSum = true
					val := line[strings.LastIndex(line, " ")+1:]
					parsed, err := strconv.ParseFloat(val, 64)
					if err != nil || math.IsNaN(parsed) || math.IsInf(parsed, 0) || math.Signbit(parsed) {
						t.Fatalf("bad sum rendered: %s", line)
					}
				}
			}
			if !foundSum {
				t.Fatalf("no request_duration_seconds_sum line for %v sample:\n%s", tc.seconds, out)
			}
		})
	}
	// A refused NaN enters no bucket at all: no finite le= line and
	// no +Inf line for the series, only the unknown counter. The old
	// clamp form landed it solely in +Inf; this pins the refusal so
	// neither landing passes.
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, math.NaN())
	out := m.render()
	if strings.Contains(out, "resembl_service_request_duration_seconds_bucket{") {
		t.Fatalf("refused NaN entered a duration bucket:\n%s", out)
	}
	if strings.Contains(out, `le="+Inf"`) {
		t.Fatalf("refused NaN landed in +Inf:\n%s", out)
	}
	if !strings.Contains(out, "resembl_service_request_latency_unknown_total 1\n") {
		t.Fatalf("refused NaN must count only as unknown:\n%s", out)
	}
	// A lone negative-zero sample (no follow-up to wash its sign
	// away) must leave a +0 sum: record adds to the zero-value sum,
	// and (+0) + (-0) is +0. A first-sample assignment form would
	// keep the -0 bits and render "-0.000000" here while passing
	// every follow-up case above, where the +0.001 sample clears
	// the sign either way.
	mNegZero := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	mNegZero.record("/v1/find", 200, math.Copysign(0, -1))
	negZeroSum, negZeroCount, _ := mNegZero.snapshot([2]string{"/v1/find", "2xx"})
	if negZeroCount != 1 || math.Float64bits(negZeroSum) != math.Float64bits(0.0) {
		t.Fatalf("lone -0 sample: sum bits/count = %v (%x)/%d, want +0 bits/1", negZeroSum, math.Float64bits(negZeroSum), negZeroCount)
	}
	if negZeroOut := mNegZero.render(); !strings.Contains(negZeroOut, `resembl_service_request_duration_seconds_sum{path="/v1/find",status_class="2xx"} 0.000000`) || strings.Contains(negZeroOut, "-0.000000") {
		t.Fatalf("lone -0 sum must render 0.000000, never -0.000000:\n%s", negZeroOut)
	}
}

// TestSubnormalLatencyLanesKeepTheirBits pins the subnormal lane the
// boundary tests above never land: the smallest subnormal, a mid-range
// subnormal and the largest subnormal (just below the smallest normal).
// A lane form that flushed subnormals to zero -- or a bucket search
// whose fast path treats a tiny value as the negative-zero case --
// would pass every normal-range sample while dropping these lanes
// with a zeroed sum. Each lane is compared bit-for-bit (sign included)
// against the scalar accumulation in record order, never by tolerance,
// and must cumulate into the first bucket: a subnormal sits below
// every bound, so le="0.001" holds it.
func TestSubnormalLatencyLanesKeepTheirBits(t *testing.T) {
	lanes := []float64{
		math.Float64frombits(0x0000000000000001), // smallest subnormal
		math.Float64frombits(0x0008000000000000), // mid-range subnormal
		math.Float64frombits(0x000fffffffffffff), // largest subnormal
	}
	// 2^-1022 is the smallest normal; every lane must sit strictly
	// below it (still positive). Guard the fixture itself: if a
	// literal ever drifted into the normal range the bit compare
	// below would pin the wrong lane.
	const smallestNormal = 0x001p-1022
	for _, lane := range lanes {
		if !(lane > 0 && lane < smallestNormal) {
			t.Fatalf("fixture lane %v (%x) is not a positive subnormal", lane, math.Float64bits(lane))
		}
		m := &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
		m.record("/v1/find", 200, lane)
		sum, n, _ := m.snapshot([2]string{"/v1/find", "2xx"})
		if n != 1 || math.Float64bits(sum) != math.Float64bits(lane) {
			t.Fatalf("subnormal lane %v (%x): sum bits/count = %v (%x)/%d, want bit-equal to the lane itself",
				lane, math.Float64bits(lane), sum, math.Float64bits(sum), n)
		}
		out := m.render()
		if want := `path="/v1/find",status_class="2xx",le="0.001"} 1`; !strings.Contains(out, want) {
			t.Fatalf("subnormal lane %v: want first-bucket cumulative %q:\n%s", lane, want, out)
		}
		// The rendered sum formats with %f (6 decimals): a subnormal
		// legitimately renders "0.000000". That is the shipped
		// formatting, not a flush -- the bit compare above is the
		// exactness proof, the render check only pins the bucket.
		if !strings.Contains(out, `resembl_service_request_duration_seconds_sum{path="/v1/find",status_class="2xx"} 0.000000`) {
			t.Fatalf("subnormal lane %v rendered sum missing:\n%s", lane, out)
		}
	}
	// A negative subnormal is refused like every negative sample:
	// record counts it unknown only, so no sum entry exists (reads
	// back +0 bits, never -0), no count, and no bucket. Pinning the
	// sign here keeps a future fast path from treating a tiny
	// negative as a signed zero that survives into the sum bits or
	// the first bucket.
	neg := math.Float64frombits(0x8000000000000001)
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, neg)
	sum, n, recorded := m.snapshot([2]string{"/v1/find", "2xx"})
	if recorded || n != 0 || math.Float64bits(sum) != math.Float64bits(0.0) {
		t.Fatalf("negative subnormal: sum bits/count/recorded = %v (%x)/%d/%v, want +0 bits/0/false", sum, math.Float64bits(sum), n, recorded)
	}
	rendered := m.render()
	if strings.Contains(rendered, "resembl_service_request_duration_seconds_bucket{") {
		t.Fatalf("negative subnormal entered a duration bucket:\n%s", rendered)
	}
	if !strings.Contains(rendered, "resembl_service_request_latency_unknown_total 1\n") {
		t.Fatalf("negative subnormal must count only as unknown:\n%s", rendered)
	}
}

// TestEveryLatencyBucketLaneCumulativeCounts pins every histogram
// lane, not only the endpoints the boundary tests name: samples
// exactly on each bound (three on le="0.05", the rest one each --
// distinct lane counts, so a lane swap cannot hide), plus one above
// the top bound, must render each le= line at its cumulative count
// (1, 2, 3, 6, 7, ..., 11, then 12 at +Inf), with _sum bit-equal to
// the sequential reference sum in
// record order and _count 12. Bounds 0.01 through 5 were previously
// never sample-landed: a typo in an interior bound, a mismatched
// bucket label or a prefix-sum fault at an interior lane passed
// every test that only probed le=0.001, le=0.005, le=0.5 (via a 0.3
// sample), le=30 and +Inf. The lanes below are literal reference
// pairs, not the production tables, so a production typo cannot
// agree with itself here. The reference sum accumulates the same
// values in the same order with the same + arithmetic record
// performs, so the comparison is bit-for-bit (sign bit included),
// never a tolerance.
func TestEveryLatencyBucketLaneCumulativeCounts(t *testing.T) {
	lanes := []struct {
		bound float64
		label string
	}{
		{0.001, "0.001"}, {0.005, "0.005"}, {0.01, "0.01"}, {0.05, "0.05"},
		{0.1, "0.1"}, {0.5, "0.5"}, {1, "1"}, {5, "5"}, {30, "30"},
	}
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	wantSum := 0.0
	for i, lane := range lanes {
		n := int64(1)
		if i == 3 {
			n = 3
		}
		for k := int64(0); k < n; k++ {
			m.record("/v1/find", 200, lane.bound)
			wantSum += lane.bound
		}
	}
	m.record("/v1/find", 200, 31)
	wantSum += 31
	out := m.render()
	var cumulative int64
	for i, lane := range lanes {
		n := int64(1)
		if i == 3 {
			n = 3
		}
		cumulative += n
		want := `resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="` + lane.label + `"} ` + strconv.FormatInt(cumulative, 10)
		if !strings.Contains(out, want) {
			t.Fatalf("render missing lane %q:\n%s", want, out)
		}
	}
	for _, want := range []string{
		`resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="+Inf"} 12`,
		`resembl_service_request_duration_seconds_count{path="/v1/find",status_class="2xx"} 12`,
		`resembl_service_request_duration_seconds_sum{path="/v1/find",status_class="2xx"} ` + strconv.FormatFloat(wantSum, 'f', 6, 64),
	} {
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	sum, n, _ := m.snapshot([2]string{"/v1/find", "2xx"})
	if n != 12 || math.Float64bits(sum) != math.Float64bits(wantSum) {
		t.Fatalf("sum bits/count = %v (%x)/%d, want bit-equal %v (%x)/12",
			sum, math.Float64bits(sum), n, wantSum, math.Float64bits(wantSum))
	}
}

// TestLatencyBucketJustBelowEachBound pins the lane just below every
// histogram bound: the exact-bound test above proves a bound sample
// lands in its own bucket, but an off-by-one search (one lane early,
// `idx-1`) would also pass the exact-bound samples while pulling
// each just-below sample one bucket down. For each bound, the float
// immediately below it (math.Nextafter toward zero) must land in
// this bound's bucket together with the bound itself, and the float
// immediately above in the next: all three compared lane-by-lane as
// rendered cumulative counts, with the running sum bit-equal to the
// scalar accumulation in the same order.
func TestLatencyBucketJustBelowEachBound(t *testing.T) {
	bounds := latencyBuckets
	labels := []string{"0.001", "0.005", "0.01", "0.05", "0.1", "0.5", "1", "5", "30"}
	if len(bounds) != len(labels) {
		t.Fatalf("fixture drift: %d bounds vs %d labels", len(bounds), len(labels))
	}
	prevLabel := func(i int) string {
		if i == 0 {
			return "0.001" // first bucket: just-below still lands here
		}
		return labels[i-1]
	}
	for i, bound := range bounds {
		below := math.Nextafter(bound, 0)
		above := math.Nextafter(bound, math.Inf(1))
		if !(below < bound && bound < above) {
			t.Fatalf("bound %v: Nextafter lanes %v/%v not strict neighbours", bound, below, above)
		}
		m := &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
		// Order matters for the sum bits: below, bound, above.
		m.record("/v1/find", 200, below)
		m.record("/v1/find", 200, bound)
		m.record("/v1/find", 200, above)
		wantSum := below + bound + above
		out := m.render()
		// below+bound are in this bound's bucket (inclusive le);
		// above is in the next bucket (+Inf for the top bound).
		wantSelf := `resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="` + labels[i] + `"} 2`
		if !strings.Contains(out, wantSelf) {
			t.Fatalf("bound %v (le=%s): below+bound must cumulate to 2 here:\n%s", bound, labels[i], out)
		}
		// The just-below lane is still above the previous bound
		// (bounds are not adjacent floats), so the previous bucket
		// holds none of the three samples. For i==0 there is no
		// previous bucket.
		if i > 0 {
			wantPrev := `resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="` + prevLabel(i) + `"} 0`
			if !strings.Contains(out, wantPrev) {
				t.Fatalf("bound %v: just-below lane leaked into prev bucket le=%s:\n%s", bound, prevLabel(i), out)
			}
		}
		nextLabel := "+Inf"
		if i+1 < len(labels) {
			nextLabel = labels[i+1]
		}
		wantNext := `resembl_service_request_duration_seconds_bucket{path="/v1/find",status_class="2xx",le="` + nextLabel + `"} 3`
		if !strings.Contains(out, wantNext) {
			t.Fatalf("bound %v: just-above lane must cumulate to 3 by le=%s:\n%s", bound, nextLabel, out)
		}
		sum, n, _ := m.snapshot([2]string{"/v1/find", "2xx"})
		if n != 3 || math.Float64bits(sum) != math.Float64bits(wantSum) {
			t.Fatalf("bound %v: sum bits/count = %v (%x)/%d, want bit-equal %v (%x)/3",
				bound, sum, math.Float64bits(sum), n, wantSum, math.Float64bits(wantSum))
		}
	}
}

// TestSubNanosecondRemainderStaysPerSeries pins the fractional
// carry in record(): sumsNsFrac is keyed per (path, class), so one
// series' sub-nanosecond remainder must never complete another
// series' sample. The single-series pins (1112 x 0.9ns and
// 2500 x 0.4ns, both in the pinned-clock tests) cannot see a carry
// shared across series, a carry keyed by path alone (the 2xx and
// 4xx lanes of one path merging), or a carry reset by an
// intervening sample on another series: each faults only when
// lanes interleave. The oracle is the scalar recurrence per
// series -- scaled = seconds*1e9 + carry, carry = scaled -
// RoundToEven(scaled) -- accumulated in record order, compared as
// exact integers. At 0.4ns per lane the per-series totals run
// 0, 1, 1 after one, two and three samples (round(0.4)=0,
// round(0.8)=1, round(1.2)=1); a shared carry completes the
// second series in the first round, and a path-only key completes
// the 4xx lane of /v1/find in the first round.
func TestSubNanosecondRemainderStaysPerSeries(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	keyA := [2]string{"/v1/find", "2xx"}
	keyB := [2]string{"/v1/find-batch", "2xx"}
	keyC := [2]string{"/v1/find", "4xx"}
	const lane = 0.4e-9
	series := []struct {
		k    [2]string
		text string
	}{{keyA, "A"}, {keyB, "B"}, {keyC, "C"}}
	// Interleave A, B, C twice, then a third time. After round i
	// each series has i+1 samples; the exact per-series total is
	// RoundToEven(0.4*(i+1)) carried through the recurrence: 0
	// after round one, 1 after rounds two and three.
	wantByRound := []int64{0, 1, 1}
	for round, want := range wantByRound {
		m.record(keyA[0], 200, lane)
		m.record(keyB[0], 200, lane)
		m.record(keyC[0], 404, lane)
		for _, key := range series {
			if got, ok := m.snapshotNs(key.k); !ok || got != want {
				t.Fatalf("after round %d: series %s ns = %d (recorded=%v), want %d (carry must stay per series)",
					round+1, key.text, got, ok, want)
			}
		}
	}
	// Non-vacuity: a lone 0.4ns lane rounds to 0, so the totals
	// above are the carry's doing, not a fixture that rounds each
	// sample to a whole nanosecond by itself; and two lanes carry
	// to 1, so the round-two total is not vacuous either.
	if math.RoundToEven(lane*1e9) != 0 || math.RoundToEven(lane*1e9+0.4) != 1 {
		t.Fatalf("fixture lane %v does not straddle the rounding lanes; per-series check would be vacuous", lane)
	}
}

// TestRecordSaturatesNsExactlyAtThresholdLane pins the float64
// seconds-to-nanoseconds threshold lane record() guards before its
// cast: scaled >= float64(MaxInt64) saturates. float64(MaxInt64) is
// 2^63 exactly (MaxInt64 rounds up), so a sample whose scaled value
// rounds to 2^63 must saturate -- int64(2^63) is implementation-
// defined (MinInt64 on amd64) and would seed sumsNs negative --
// while the float immediately below must convert to its exact
// round-half-even integer, never saturate. MaxFloat64 (pinned in
// pinned_clock_test.go) sits far past the threshold and cannot see
// a >= regressed to >, a threshold moved one float up, or a
// saturation value short of MaxInt64: all three agree at
// MaxFloat64. The oracle recomputes the conversion in the test
// (round-half-even of the same float product, as record does), so
// a one-lane threshold fault changes the recorded integer and
// fails here. At the threshold magnitude the float spacing is
// 1024 ns, so truncating and rounding agree there; the small
// lanes below pin the rounding mode itself.
func TestRecordSaturatesNsExactlyAtThresholdLane(t *testing.T) {
	const thresholdSeconds = 9223372036.854776 // float64(2^63)/1e9, rounded
	at := thresholdSeconds
	below := math.Nextafter(at, 0)
	if !(below < at) || math.RoundToEven(at*1e9) < 9223372036854775807.0 || math.RoundToEven(below*1e9) >= 9223372036854775807.0 {
		t.Fatalf("fixture threshold lanes drifted: below=%v (%v ns) at=%v (%v ns)",
			below, below*1e9, at, at*1e9)
	}
	key := [2]string{"/v1/find", "2xx"}
	newMetrics := func() *serviceMetrics {
		return &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			sumsNs:   make(map[[2]string]int64),
			counts:   make(map[[2]string]int64),
		}
	}
	// At-threshold lane: scaled rounds to 2^63, so saturation must
	// fire and the recorded total must be exactly MaxInt64.
	mAt := newMetrics()
	mAt.record("/v1/find", 200, at)
	if got, ok := mAt.snapshotNs(key); !ok || got != math.MaxInt64 {
		t.Fatalf("at-threshold sample ns = %d (recorded=%v), want saturated %d", got, ok, int64(math.MaxInt64))
	}
	// Just-below lane: no saturation; the exact round-half-even product.
	mBelow := newMetrics()
	mBelow.record("/v1/find", 200, below)
	wantBelow := int64(math.RoundToEven(below * 1e9))
	if wantBelow >= math.MaxInt64 {
		t.Fatalf("fixture: just-below product rounds to %d, not below MaxInt64", wantBelow)
	}
	if got, ok := mBelow.snapshotNs(key); !ok || got != wantBelow {
		t.Fatalf("just-below sample ns = %d (recorded=%v), want exact rounded %d", got, ok, wantBelow)
	}
	// Rounding-mode lanes: 1.5ns rounds half-even to 2 (a truncating
	// cast gives 1) and 2.5ns rounds half-even to 2 (round-half-up
	// gives 3), so a cast-mode regression fails here even though it
	// agrees with rounding at the threshold lanes above.
	for _, lane := range []struct {
		seconds float64
		wantNs  int64
	}{
		{1.5e-9, 2},
		{2.5e-9, 2},
	} {
		mHalf := newMetrics()
		mHalf.record("/v1/find", 200, lane.seconds)
		if got, ok := mHalf.snapshotNs(key); !ok || got != lane.wantNs {
			t.Fatalf("half-even lane %v s: ns = %d (recorded=%v), want %d", lane.seconds, got, ok, lane.wantNs)
		}
	}
	// The float sum stays exact on both lanes (bit compare): the
	// saturation lane is an integer-total verdict only, never a
	// change to the float seconds the histogram sums.
	for name, m := range map[string]*serviceMetrics{"at": mAt, "below": mBelow} {
		sample := at
		if name == "below" {
			sample = below
		}
		if sum, n, recorded := m.snapshot(key); !recorded || n != 1 || math.Float64bits(sum) != math.Float64bits(sample) {
			t.Fatalf("%s lane: float sum bits/count = %x/%d, want bit-equal to the sample %x", name, math.Float64bits(sum), n, math.Float64bits(sample))
		}
	}
}
