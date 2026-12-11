package service

import (
	"strings"
	"testing"

	"github.com/maci0/resembl/service/internal/buildinfo"
)

// TestLatencyHistogramSplitsByStatusClass pins the unit class: a
// percentage of a path's histogram must be read within one outcome
// class (buckets included: a percentile is read from buckets, so
// counts/sums split alone would pass with a pooled tail). A fast
// 5xx share must not pull a regressed 2xx tail down, nor a slow 5xx
// share push an unchanged 2xx tail up.
func TestLatencyHistogramSplitsByStatusClass(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, 0.4)
	m.record("/v1/find", 503, 0.001)
	// The 4xx class is the third outcome class a percentile is read
	// within (a slow 400 share must neither inflate nor mask the 2xx
	// tail); pin its series too, or a fold that merges 4xx into 5xx
	// passes with 2xx/5xx alone looking split.
	m.record("/v1/find", 404, 0.3)
	out := m.render()
	for _, want := range []string{
		`status_class="2xx"`,
		`status_class="4xx"`,
		`status_class="5xx"`,
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"2xx\"} 1",
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"4xx\"} 1",
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"5xx\"} 1",
		// Per-class sums: the fast 5xx sample must not dilute the 2xx
		// mean, nor the slow 2xx sample inflate the 5xx mean. Counts
		// alone would pass with pooled sums.
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"2xx\"} 0.400000",
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"4xx\"} 0.300000",
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"5xx\"} 0.001000",
		// Per-class cumulative buckets: the 0.4s 2xx sample lands in
		// le="0.5" and above; the 0.001s 5xx sample in le="0.001".
		// Pooled buckets would show each class with both samples' tail.
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"0.001\"} 0",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"0.5\"} 1",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"30\"} 1",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"+Inf\"} 1",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"0.001\"} 1",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"0.5\"} 1",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"+Inf\"} 1",
		// The 0.3s 4xx sample lands in le="0.5" and above only: a fold
		// merging it into 5xx would show le="0.001" in its class.
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"4xx\",le=\"0.001\"} 0",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"4xx\",le=\"0.5\"} 1",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"4xx\",le=\"+Inf\"} 1",
	} {
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	for _, pooled := range []string{
		`request_duration_seconds_count{path="/v1/find"} `,
		`request_duration_seconds_sum{path="/v1/find"} `,
		`request_duration_seconds_bucket{path="/v1/find",le=`,
	} {
		if strings.Contains(out, pooled) {
			t.Fatalf("pooled (classless) series %q still rendered:\n%s", pooled, out)
		}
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
