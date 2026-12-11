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
