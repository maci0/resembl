package service

import (
	"fmt"
	"strings"
	"sync"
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
	// The residual "other" class (1xx/3xx/>=600: no handler emits these
	// today, but record accepts any status) must stay its own series:
	// a fold widening 2xx to <400 or 5xx past 599 would otherwise pass
	// with only 200/404/503 sampled, pooling a redirect's latency into
	// the success tail a percentile is read from.
	m.record("/v1/find", 302, 0.002)
	m.record("/v1/find", 199, 0.003)
	m.record("/v1/find", 600, 0.004)
	out := m.render()
	judged := 0
	for _, want := range []string{
		`status_class="2xx"`,
		`status_class="4xx"`,
		`status_class="5xx"`,
		`status_class="other"`,
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"2xx\"} 1\n",
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"4xx\"} 1\n",
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"5xx\"} 1\n",
		"resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"other\"} 3\n",
		// Per-class sums: the fast 5xx sample must not dilute the 2xx
		// mean, nor the slow 2xx sample inflate the 5xx mean. Counts
		// alone would pass with pooled sums.
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"2xx\"} 0.400000\n",
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"4xx\"} 0.300000\n",
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"5xx\"} 0.001000\n",
		"resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"other\"} 0.009000\n",
		// Per-class cumulative buckets: the 0.4s 2xx sample lands in
		// le="0.5" and above; the 0.001s 5xx sample in le="0.001".
		// Pooled buckets would show each class with both samples' tail.
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"0.001\"} 0\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"0.5\"} 1\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"30\"} 1\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"+Inf\"} 1\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"0.001\"} 1\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"0.5\"} 1\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"+Inf\"} 1\n",
		// The 0.3s 4xx sample lands in le="0.5" and above only: a fold
		// merging it into 5xx would show le="0.001" in its class.
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"4xx\",le=\"0.001\"} 0\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"4xx\",le=\"0.5\"} 1\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"4xx\",le=\"+Inf\"} 1\n",
		// Residual-class samples (0.002/0.003/0.004s) land in le="0.005"
		// and above only, never in le="0.001": pooled into 2xx they would
		// show there, and the 2xx le="0.001" 0 above pins the converse.
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"other\",le=\"0.001\"} 0\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"other\",le=\"0.005\"} 3\n",
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"other\",le=\"+Inf\"} 3\n",
	} {
		judged++
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	if judged != 25 {
		t.Fatalf("judged %d series checks, want 25 (table truncated?)", judged)
	}
	judgedPooled := 0
	for _, pooled := range []string{
		`request_duration_seconds_count{path="/v1/find"} `,
		`request_duration_seconds_sum{path="/v1/find"} `,
		`request_duration_seconds_bucket{path="/v1/find",le=`,
	} {
		judgedPooled++
		if strings.Contains(out, pooled) {
			t.Fatalf("pooled (classless) series %q still rendered:\n%s", pooled, out)
		}
	}
	if judgedPooled != 3 {
		t.Fatalf("judged %d pooled checks, want 3 (table truncated?)", judgedPooled)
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

// TestLatencyHistogramBucketBoundaries pins samples exactly on a bound:
// Prometheus le buckets are inclusive (le="0.001" counts a 0.001s
// sample), and record keeps a 30s sample in le="30" while anything
// above counts only in +Inf yet still sums. A flip of the top-bound
// comparison (or a SearchFloat64s off-by-one) would move an
// exactly-on-bound sample to the next bucket, shifting percentiles.
func TestLatencyHistogramBucketBoundaries(t *testing.T) {
	// Hoist the series prefix out of the want loop: it is the same
	// string for every assertion below, so building it once spends
	// one concatenation instead of one per want. Same contains checks.
	const bucketPrefix = "resembl_service_request_duration_seconds_"
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, 0.001)
	m.record("/v1/find", 200, 0.005)
	m.record("/v1/find", 200, 30)
	m.record("/v1/find", 200, 30.001)
	out := m.render()
	judged := 0
	for _, want := range []string{
		`bucket{path="/v1/find",status_class="2xx",le="0.001"} 1`,
		`bucket{path="/v1/find",status_class="2xx",le="0.005"} 2`,
		`bucket{path="/v1/find",status_class="2xx",le="30"} 3`,
		`bucket{path="/v1/find",status_class="2xx",le="+Inf"} 4`,
		`sum{path="/v1/find",status_class="2xx"} 60.007000`,
		`count{path="/v1/find",status_class="2xx"} 4`,
	} {
		judged++
		if !strings.Contains(out, bucketPrefix+want+"\n") {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	if judged != 6 {
		t.Fatalf("judged %d bucket checks, want 6 (table truncated?)", judged)
	}
	m2 := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m2.record("/v1/find", 200, 0.0010001)
	out2 := m2.render()
	if !strings.Contains(out2, `bucket{path="/v1/find",status_class="2xx",le="0.001"} 0`+"\n") ||
		!strings.Contains(out2, `bucket{path="/v1/find",status_class="2xx",le="0.005"} 1`+"\n") {
		t.Fatalf("just-above-bound sample mis-bucketed:\n%s", out2)
	}
}

// TestLatencyHistogramSplitsByPath pins the other unit class: percentiles
// are read per path label, so a fast /healthz or /metrics share must not
// pull a regressed /v1/find tail down (nor a slow /metrics scrape push an
// unchanged /v1/find tail up). Recording only /v1/find passes with every
// named label folded into one series, so each label gets a slow 2xx sample
// whose bucket must land only in its own path series; the residual "other"
// bucket is pinned the same way with an unknown path.
func TestLatencyHistogramSplitsByPath(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	judgedPaths := 0
	for _, path := range []string{"/v1/find", "/v1/find-batch", "/healthz", "/metrics", "/nope"} {
		judgedPaths++
		m.record(path, 200, 0.4)
	}
	if judgedPaths != 5 {
		t.Fatalf("judged %d paths, want 5 (table truncated?)", judgedPaths)
	}
	out := m.render()
	labelOf := map[string]string{
		"/v1/find":       "/v1/find",
		"/v1/find-batch": "/v1/find-batch",
		"/healthz":       "/healthz",
		"/metrics":       "/metrics",
		"/nope":          "other",
	}
	judged := 0
	for _, path := range []string{"/v1/find", "/v1/find-batch", "/healthz", "/metrics", "/nope"} {
		judged++
		label := labelOf[path]
		for _, want := range []string{
			fmt.Sprintf("resembl_service_request_duration_seconds_count{path=%q,status_class=\"2xx\"} 1\n", label),
			fmt.Sprintf("resembl_service_request_duration_seconds_sum{path=%q,status_class=\"2xx\"} 0.400000\n", label),
			fmt.Sprintf("resembl_service_request_duration_seconds_bucket{path=%q,status_class=\"2xx\",le=\"0.5\"} 1\n", label),
		} {
			if !strings.Contains(out, want) {
				t.Fatalf("path %s (label %s) series missing %q:\n%s", path, label, want, out)
			}
		}
	}
	if judged != 5 {
		t.Fatalf("judged %d paths, want 5 (table truncated?)", judged)
	}
}

// TestLatencyHistogramConcurrentSubNsBandsMatchSerial pins the
// carried-remainder lane under handler goroutines in the render
// surface: the sibling concurrent test below records only whole-
// nanosecond samples (0.4s, 0.001s), where a per-goroutine or
// unlocked floatRem loses nothing. Here every band records only
// 0.4ns samples (4e-10s), so the exact ns total exists solely in
// the shared carried remainder: 8*2505 samples = 8016ns serially
// (2004.0ns per band). A remainder kept outside mu, per goroutine,
// or dropped between bands rounds each 0.4ns to 0 and renders
// 0.000000 while counts still read every job once -- the render
// line below, not just snapshotNs, must carry 0.000008. The float
// sum is order-dependent under concurrent addition, so it is
// judged only within rounding; the integer ns lane and the
// rendered sum (which prefers sumsNs) are exact.
func TestLatencyHistogramConcurrentSubNsBandsMatchSerial(t *testing.T) {
	newMetrics := func() *serviceMetrics {
		return &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
	}
	key := [2]string{"/v1/find", "2xx"}
	const workers = 8
	const perWorker = 2505
	serial := newMetrics()
	for i := 0; i < workers*perWorker; i++ {
		serial.record("/v1/find", 200, 0.4e-9)
	}
	wantNs, wantOK := serial.snapshotNs(key)
	if !wantOK || wantNs != 8016 {
		t.Fatalf("serial ns sum = %d (recorded=%v), want 8016", wantNs, wantOK)
	}
	concurrent := newMetrics()
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := 0; i < perWorker; i++ {
				concurrent.record("/v1/find", 200, 0.4e-9)
			}
		}()
	}
	wg.Wait()
	if workers != 8 || perWorker != 2505 {
		t.Fatalf("concurrent case shrank: workers=%d perWorker=%d, want 8/2505", workers, perWorker)
	}
	gotNs, gotOK := concurrent.snapshotNs(key)
	if !gotOK || gotNs != wantNs {
		t.Fatalf("concurrent ns sum = %d (recorded=%v), serial = %d (recorded=%v); banded carry must equal one-thread ns lane", gotNs, gotOK, wantNs, wantOK)
	}
	_, gotCount, gotRecorded := concurrent.snapshot(key)
	if !gotRecorded || gotCount != workers*perWorker {
		t.Fatalf("concurrent count = %d (recorded=%v), want %d samples (every job once)", gotCount, gotRecorded, workers*perWorker)
	}
	if out := concurrent.render(); !strings.Contains(out, "resembl_service_request_duration_seconds_sum{path=\"/v1/find\",status_class=\"2xx\"} 0.000008\n") {
		t.Fatalf("concurrent render missing exact ns-preferred sum 0.000008:\n%s", out)
	}
}

// TestLatencyHistogramConcurrentRecordRender exercises the same maps from many
// goroutines as concurrent handlers do: record writes the four maps while render
// reads them, and the interleaved calls here would race (or lose counts) if
// either side dropped the mutex.
func TestLatencyHistogramConcurrentRecordRender(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	const workers = 8
	const perWorker = 200
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := 0; i < perWorker; i++ {
				m.record("/v1/find", 200, 0.4)
				m.record("/v1/find", 503, 0.001)
				// Render only periodically: the race this test
				// proves is concurrent record/render touching the
				// same maps, which needs interleaving, not a full
				// histogram render (sort + format) on every one of
				// the 1600 samples. Every 25th iteration still
				// renders under concurrency from every worker.
				if i%25 == 0 {
					_ = m.render()
				}
			}
		}()
	}
	wg.Wait()
	out := m.render()
	total := workers * perWorker
	// Pin the literal fan-out, not just the symbols: a workers/perWorker
	// drift that shrank both sides would keep the would-pass totals
	// consistent while judging a fraction of the concurrent units.
	if workers != 8 || perWorker != 200 || total != 1600 {
		t.Fatalf("concurrent case shrank: workers=%d perWorker=%d total=%d, want 8/200/1600", workers, perWorker, total)
	}
	// Refuse a vacuous want table: a truncated list would pass having
	// judged fewer result lines than cases (8 workers x 2 classes).
	judged := 0
	for _, want := range []string{
		fmt.Sprintf("resembl_service_requests_total{path=\"/v1/find\",status=\"200\"} %d\n", total),
		fmt.Sprintf("resembl_service_requests_total{path=\"/v1/find\",status=\"503\"} %d\n", total),
		fmt.Sprintf("resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"2xx\"} %d\n", total),
		fmt.Sprintf("resembl_service_request_duration_seconds_count{path=\"/v1/find\",status_class=\"5xx\"} %d\n", total),
		"resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"0.001\"} 0\n",
		fmt.Sprintf("resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"2xx\",le=\"0.5\"} %d\n", total),
		fmt.Sprintf("resembl_service_request_duration_seconds_bucket{path=\"/v1/find\",status_class=\"5xx\",le=\"0.001\"} %d\n", total),
	} {
		judged++
		if !strings.Contains(out, want) {
			t.Fatalf("concurrent render missing %q:\n%s", want, out)
		}
	}
	if judged != 7 {
		t.Fatalf("judged %d concurrent result lines, want 7 (table truncated?)", judged)
	}
}
