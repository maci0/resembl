package service

import (
	"math"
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
	}{
		{"NaN", math.NaN()},
		{"+Inf", math.Inf(1)},
		{"-Inf", math.Inf(-1)},
		{"negative", -3},
		{"max finite", math.MaxFloat64},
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
			sum := m.sums[key]
			if math.IsNaN(sum) || math.IsInf(sum, 0) {
				t.Fatalf("sum poisoned by %v sample: %v", tc.seconds, sum)
			}
			if sum < 0 {
				t.Fatalf("sum negative after %v sample: %v", tc.seconds, sum)
			}
			if n := m.counts[key]; n != 2 {
				t.Fatalf("count = %d, want 2 (requests still counted)", n)
			}
			if strings.Contains(out, "NaN") {
				t.Fatalf("NaN in exposition:\n%s", out)
			}
			// The sum line must be a finite decimal, never +Inf/-Inf/NaN.
			for _, line := range strings.Split(out, "\n") {
				if strings.HasPrefix(line, "resembl_service_request_duration_seconds_sum") {
					val := line[strings.LastIndex(line, " ")+1:]
					if val == "+Inf" || val == "-Inf" || val == "NaN" || strings.HasPrefix(val, "-") {
						t.Fatalf("bad sum rendered: %s", line)
					}
				}
			}
		})
	}
	// +Inf/NaN observations must count only in the +Inf bucket.
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, math.NaN())
	out := m.render()
	if !strings.Contains(out, `le="0.001"} 0`) {
		t.Fatalf("NaN landed in a finite bucket:\n%s", out)
	}
	if !strings.Contains(out, `le="+Inf"} 1`) {
		t.Fatalf("NaN missing from +Inf bucket:\n%s", out)
	}
}
