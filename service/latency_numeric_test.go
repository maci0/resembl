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
// Counts still increment: the request happened. Non-finite samples
// land only in +Inf; a negative sample clamps to 0.
func TestNonFiniteAndNegativeLatencyCannotPoisonMetrics(t *testing.T) {
	for _, tc := range []struct {
		name    string
		seconds float64
		// wantSum is the exact sum after the bad sample plus the
		// 0.001 follow-up; wantFirstBucket is the cumulative le=0.001
		// count. Finite-and-non-negative alone (the previous check)
		// passed a record that silently dropped the follow-up sample
		// or clamped a max-finite observation to a small value: the
		// sum then read plausible while the histogram lied. Max
		// finite saturates the sum at MaxFloat64 (Max+0.001 rounds
		// back), every other case leaves the sum at the follow-up
		// alone. NaN/+Inf/-Inf/max land only above the top bucket
		// (le=0.001 stays at the follow-up's 1); a finite negative
		// clamps to 0 and lands in the first bucket (2).
		wantSum         float64
		wantFirstBucket int64
	}{
		{"NaN", math.NaN(), 0.001, 1},
		{"+Inf", math.Inf(1), 0.001, 1},
		{"-Inf", math.Inf(-1), 0.001, 1},
		{"negative", -3, 0.001, 2},
		{"max finite", math.MaxFloat64, math.MaxFloat64, 1},
		// Negative zero is not < 0, so record's clamp leaves it;
		// adding it to the zero sum must still render
		// "0.000000", never "-0.000000".
		{"negative zero", math.Copysign(0, -1), 0.001, 2},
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
			if sum != tc.wantSum {
				t.Fatalf("sum after %v sample + 0.001 follow-up = %v, want %v", tc.seconds, sum, tc.wantSum)
			}
			if n != 2 {
				t.Fatalf("count = %d, want 2 (requests still counted)", n)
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
			for _, line := range strings.Split(out, "\n") {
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
	// +Inf/NaN observations must count only in the +Inf bucket.
	// The bucket lines carry the path and status labels, so the
	// checks below pin this series, not any other class's.
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, math.NaN())
	out := m.render()
	if !strings.Contains(out, `path="/v1/find",status_class="2xx",le="0.001"} 0`) {
		t.Fatalf("NaN landed in a finite bucket:\n%s", out)
	}
	if !strings.Contains(out, `path="/v1/find",status_class="2xx",le="+Inf"} 1`) {
		t.Fatalf("NaN missing from +Inf bucket:\n%s", out)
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
	// A negative subnormal clamps like every negative sample: the
	// clamp zeroes it before the add, so the sum stays +0 (never -0)
	// and it lands in the first bucket. Pinning the sign here keeps a
	// future fast path from treating a tiny negative as a signed zero
	// that survives into the sum bits.
	neg := math.Float64frombits(0x8000000000000001)
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, neg)
	sum, n, _ := m.snapshot([2]string{"/v1/find", "2xx"})
	if n != 1 || math.Float64bits(sum) != math.Float64bits(0.0) {
		t.Fatalf("negative subnormal: sum bits/count = %v (%x)/%d, want +0 bits/1", sum, math.Float64bits(sum), n)
	}
	rendered := m.render()
	if want := `path="/v1/find",status_class="2xx",le="0.001"} 1`; !strings.Contains(rendered, want) {
		t.Fatalf("negative subnormal: want first-bucket cumulative %q:\n%s", want, rendered)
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
