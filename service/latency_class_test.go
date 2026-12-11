package service

import (
	"strings"
	"testing"

	"github.com/maci0/resembl/service/internal/buildinfo"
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
		// Per-class sums: the fast 5xx sample must not dilute the 2xx
		// mean, nor the slow 2xx sample inflate the 5xx mean. Counts
		// alone would pass with pooled sums.
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"2xx\"} 0.400000",
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"5xx\"} 0.001000",
	} {
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	if strings.Contains(out, `request_duration_seconds_count{path="/v1/find"} `) {
		t.Fatalf("pooled (classless) histogram still rendered:\n%s", out)
	}
	if strings.Contains(out, `request_duration_seconds_sum{path="/v1/find"} `) {
		t.Fatalf("pooled (classless) sum still rendered:\n%s", out)
	}
	// The latency figures must carry the build mode beside them: the
	// exposition names shipped (1) only when buildinfo records the
	// shipped mode, so a scrape from a race/-cover/unoptimized/test
	// build reads 0 rather than passing as the shipped mode's.
	want := "resembl_service_build_shipped 0\n"
	if buildinfo.Shipped() {
		want = "resembl_service_build_shipped 1\n"
	}
	if !strings.Contains(out, want) {
		t.Fatalf("render missing build-mode line %q:\n%s", want, out)
	}
}
