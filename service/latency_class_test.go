package service

import (
	"strings"
	"testing"
)

// TestLatencyHistogramSplitsByStatusClass pins the unit class: a
// percentage of a path's histogram must be read within one outcome
// class. A fast 5xx share must not pull a regressed 2xx tail down,
// nor a slow 5xx share push an unchanged 2xx tail up.
func TestLatencyHistogramSplitsByStatusClass(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, 0.4)
	m.record("/v1/find", 503, 0.001)
	out := m.render()
	for _, want := range []string{
		`status_class="2xx"`,
		`status_class="5xx"`,
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"2xx\"} 1",
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"5xx\"} 1",
	} {
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	if strings.Contains(out, `request_duration_seconds_count{path="/v1/find"} `) {
		t.Fatalf("pooled (classless) histogram still rendered:\n%s", out)
	}
}
