package service

import (
	"context"
	"math"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

// TestRecordFloatSubNanosecondSamplesRoundHalfEven pins the float-to-ns
// conversion in record: a truncating cast dropped every sub-nanosecond
// remainder, so 1112 samples of 0.9ns accumulated zero in sumsNs and
// rendered 0.000000 while the float lane and the Python mirror render
// 0.000001 for the same series. Rounding half-even per sample keeps
// the rendered total the measurement the samples made.
func TestRecordFloatSubNanosecondSamplesRoundHalfEven(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	for i := 0; i < 1112; i++ {
		m.record("/v1/find", 200, 0.9e-9)
	}
	if out := m.render(); !strings.Contains(out, "} 0.000001\n") {
		t.Fatalf("1112 x 0.9ns must render 0.000001:\n%s", out)
	}
}

// TestRecordFloatSubHalfNanosecondSamplesAccumulate pins the lane
// below 0.5ns: rounding each sample to whole nanoseconds before
// summing dropped every 0.4ns sample (ns stays 0 forever), so
// 2500 x 0.4ns = 1us rendered 0.000000 while the float sum and the
// Python Fraction mirror render 0.000001. The fractional remainder
// must carry per series so sub-nanosecond samples accumulate to
// the total they measured, exactly as 0.9ns samples round up above.
func TestRecordFloatSubHalfNanosecondSamplesAccumulate(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	for i := 0; i < 2500; i++ {
		m.record("/v1/find", 200, 0.4e-9)
	}
	if out := m.render(); !strings.Contains(out, "} 0.000001\n") {
		t.Fatalf("2500 x 0.4ns must render 0.000001:\n%s", out)
	}
	key := [2]string{"/v1/find", "2xx"}
	if got, ok := m.snapshotNs(key); !ok || got != 1000 {
		t.Fatalf("2500 x 0.4ns ns sum = %d (recorded=%v), want 1000", got, ok)
	}
}

// TestConcurrentFloatSubNanosecondSamplesMatchSerialTotal pins the
// carried-remainder lane under handler goroutines: record() runs on
// many goroutines at once (net/http dispatch), and floatNsDeltaLocked
// is a read-modify-write of the per-series remainder plus sumsNs.
// The serial pins above (and the whole-nanosecond concurrent test in
// latency_class_test.go, whose 0.4s sample carries no fraction) cannot
// see a carry kept outside mu or per goroutine: each worker's
// remainder would round against only its own subtotal, losing or
// gaining nanoseconds against the one-thread total. The banded form
// must equal the serial form bit-for-bit on the integer lane: 8
// workers x 2505 samples of 0.4ns, where the serial carry over the
// same sample count is the reference (the remainder sequence depends
// only on the running count, since every increment is the same lane).
func TestConcurrentFloatSubNanosecondSamplesMatchSerialTotal(t *testing.T) {
	const workers, perWorker = 8, 2505
	newMetrics := func() *serviceMetrics {
		return &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
	}
	key := [2]string{"/v1/find", "2xx"}

	serial := newMetrics()
	for i := 0; i < workers*perWorker; i++ {
		serial.record("/v1/find", 200, 0.4e-9)
	}
	wantNs, wantOK := serial.snapshotNs(key)
	wantSum, wantCount, wantRecorded := serial.snapshot(key)
	// Absolute pin, not only serial-vs-concurrent equality: a carry
	// dropped in both forms (per-sample truncation) agrees with
	// itself at 0ns. The exact decimal total is 20040 x 0.4ns =
	// 8016ns, and the serial carry lands on it exactly.
	if !wantOK || wantNs != 8016 {
		t.Fatalf("serial ns sum = %d (recorded=%v), want exactly 8016 (20040 x 0.4ns)", wantNs, wantOK)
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
	if !gotOK || !wantOK || gotNs != wantNs {
		t.Fatalf(
			"concurrent ns sum = %d (recorded=%v), serial = %d (recorded=%v); banded carry must equal one-thread ns lane",
			gotNs, gotOK, wantNs, wantOK,
		)
	}
	gotSum, gotCount, gotRecorded := concurrent.snapshot(key)
	if !gotRecorded || !wantRecorded || gotCount != wantCount || gotCount != workers*perWorker {
		t.Fatalf(
			"concurrent count = %d (recorded=%v), serial = %d, want %d samples (every job once)",
			gotCount, gotRecorded, wantCount, workers*perWorker,
		)
	}
	// The float lane itself is order-dependent (addition is not
	// associative), so only the count and the integer-ns lane are
	// pinned across forms; the float sum must still be finite and
	// within rounding of the serial sum, never NaN/Inf.
	if math.IsNaN(gotSum) || math.IsInf(gotSum, 0) || math.Abs(gotSum-wantSum) > 1e-9 {
		t.Fatalf("concurrent float sum = %v, serial = %v (diff must stay within rounding)", gotSum, wantSum)
	}
}

// TestConcurrentMixedFloatSamplesMatchSerialNsTotal pins the
// carried-remainder lane under handler goroutines for mixed
// sub-nanosecond lanes, not only the uniform 0.4ns lane above: a
// carry that reset per distinct sample value, or rounded each
// lane before adding it to the carried fraction, agrees with
// itself on a uniform lane while losing nanoseconds the serial
// total keeps. The banded form must equal the serial form
// bit-for-bit on the integer lane over a repeating mixed lane
// cycle (0.4, 0.9, 0.25, 1.5, 2.5 ns), and the float sum must stay
// within rounding of the serial sum (the float lane itself is
// order-dependent under concurrent addition). The exact decimal
// total is a second pin: 4008 cycles x 5.55ns = 22244.4ns,
// rounding to 22244, which the serial carry lands on, so a
// carry dropped in both
// forms cannot agree with itself at the wrong total.
func TestConcurrentMixedFloatSamplesMatchSerialNsTotal(t *testing.T) {
	const workers, perWorker = 8, 2505
	lanes := []float64{0.4e-9, 0.9e-9, 0.25e-9, 1.5e-9, 2.5e-9}
	newMetrics := func() *serviceMetrics {
		return &serviceMetrics{
			requests: make(map[[2]string]int64),
			buckets:  make(map[[3]interface{}]int64),
			sums:     make(map[[2]string]float64),
			counts:   make(map[[2]string]int64),
		}
	}
	key := [2]string{"/v1/find", "2xx"}
	recordCycle := func(m *serviceMetrics) {
		for i := 0; i < perWorker; i++ {
			m.record("/v1/find", 200, lanes[i%len(lanes)])
		}
	}
	serial := newMetrics()
	for w := 0; w < workers; w++ {
		recordCycle(serial)
	}
	wantNs, wantOK := serial.snapshotNs(key)
	wantSum, wantCount, wantRecorded := serial.snapshot(key)
	if !wantOK || wantNs != 22244 {
		t.Fatalf("serial mixed ns sum = %d (recorded=%v), want exactly 22244 (20040 samples = 4008 cycles x 5.55ns)", wantNs, wantOK)
	}
	concurrent := newMetrics()
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			recordCycle(concurrent)
		}()
	}
	wg.Wait()
	if workers != 8 || perWorker != 2505 {
		t.Fatalf("concurrent case shrank: workers=%d perWorker=%d, want 8/2505", workers, perWorker)
	}
	gotNs, gotOK := concurrent.snapshotNs(key)
	if !gotOK || !wantOK || gotNs != wantNs {
		t.Fatalf(
			"concurrent mixed ns sum = %d (recorded=%v), serial = %d (recorded=%v); banded carry must equal one-thread ns lane",
			gotNs, gotOK, wantNs, wantOK,
		)
	}
	gotSum, gotCount, gotRecorded := concurrent.snapshot(key)
	if !gotRecorded || !wantRecorded || gotCount != wantCount || gotCount != workers*perWorker {
		t.Fatalf(
			"concurrent mixed count = %d (recorded=%v), serial = %d, want %d samples (every job once)",
			gotCount, gotRecorded, wantCount, workers*perWorker,
		)
	}
	if math.IsNaN(gotSum) || math.IsInf(gotSum, 0) || math.Abs(gotSum-wantSum) > 1e-9 {
		t.Fatalf("concurrent mixed float sum = %v, serial = %v (diff must stay within rounding)", gotSum, wantSum)
	}
}

// TestPinnedClockLatenciesDecideNothing pins the refusal rule the
// Python server already applies in record_request: under
// RESEMBL_NOW every elapsed is 0 by construction, so bucketing it
// would read as measured instant success (a percentile at 0 that
// passes any regression). Pinned answers count in requests_total
// and in latency_unknown only — no duration bucket, sum, or count —
// and the exposition names the pin beside the (absent) figures.
// Uptime still renders 0.000 (a pinned instant is not a duration).
func TestPinnedClockLatenciesDecideNothing(t *testing.T) {
	t.Setenv("RESEMBL_NOW", "2024-06-01T12:00:00+00:00")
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
	key := [2]string{"/v1/find", "2xx"}
	if sum, n, recorded := s.metrics.snapshot(key); recorded || n != 0 || sum != 0 {
		t.Fatalf("pinned latency recorded sum=%v count=%d recorded=%v, want no duration series", sum, n, recorded)
	}
	out := s.metrics.render()
	for _, want := range []string{
		"resembl_service_request_latency_unknown_total 2\n",
		"resembl_service_clock_pinned 1\n",
		"resembl_service_uptime_seconds 0.000",
		`resembl_service_requests_total{path="/v1/find",status="200"} 2`,
	} {
		if !strings.Contains(out, want) {
			t.Fatalf("render missing %q:\n%s", want, out)
		}
	}
	for _, absent := range []string{
		"resembl_service_request_duration_seconds_count{",
		"resembl_service_request_duration_seconds_sum{",
		"resembl_service_request_duration_seconds_bucket{",
	} {
		if strings.Contains(out, absent) {
			t.Fatalf("pinned render carries duration series %q (decides as measured):\n%s", absent, out)
		}
	}
	// Planted-fault guard: an unpinned service over the same handler
	// must still record a duration series, or the assertions above
	// would pass on a record() that dropped every latency.
	t.Setenv("RESEMBL_NOW", "")
	live, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := live.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	live.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if w.Code != 200 {
		t.Fatalf("live status %d, want 200", w.Code)
	}
	if _, n, recorded := live.metrics.snapshot(key); !recorded || n != 1 {
		t.Fatalf("live latency count=%d recorded=%v, want 1/true", n, recorded)
	}
	liveOut := live.metrics.render()
	if !strings.Contains(liveOut, "resembl_service_request_latency_unknown_total 0\n") || strings.Contains(liveOut, "resembl_service_clock_pinned") {
		t.Fatalf("live render mislabels pin/unknown:\n%s", liveOut)
	}
}

// TestSnapshotReportsNonFiniteOnlySeriesRecorded pins the triple
// snapshot() returns after a non-finite sample: record() refuses it
// as unknown (like Python), so no duration series exists --
// (0, 0, false) -- and the request counts only in
// latency_unknown. Counting it in +Inf with sum untouched shipped
// a fake huge latency beside genuine measurements.
func TestSnapshotReportsNonFiniteOnlySeriesRecorded(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m.record("/v1/find", 200, math.NaN())
	key := [2]string{"/v1/find", "2xx"}
	if sum, n, recorded := m.snapshot(key); sum != 0 || n != 0 || recorded {
		t.Fatalf("NaN-only snapshot = (%v, %d, %v), want (0, 0, false)", sum, n, recorded)
	}
	if out := m.render(); !strings.Contains(out, "resembl_service_request_latency_unknown_total 1\n") {
		t.Fatalf("NaN sample not counted unknown:\n%s", out)
	}
}

// TestSeedParsingMatchesPythonInt pins RESEMBL_SEED parsing to
// Python's int(seed, 10): arbitrary magnitude, single underscores
// between digits, modulo-2**64 folding into int64.
func TestSeedParsingMatchesPythonInt(t *testing.T) {
	valid := []struct {
		seed string
		want int64
	}{
		{"42", 42},
		{"+42", 42},
		{"-42", -42},
		{"0042", 42},
		{"4_2", 42},
		{"1_000_000", 1000000},
		{"9223372036854775807", math.MaxInt64},
		{"9223372036854775808", math.MinInt64},
		{"-9223372036854775808", math.MinInt64},
		{"-9223372036854775809", math.MaxInt64},
		{"18446744073709551616", 0},
		{"18446744073709551617", 1},
		{"99999999999999999999999999", -2537764290115403777},
	}
	for _, tc := range valid {
		got, err := parseSeed(tc.seed)
		if err != nil {
			t.Fatalf("parseSeed(%q) error: %v, want %d", tc.seed, err, tc.want)
		}
		if got != tc.want {
			t.Fatalf("parseSeed(%q) = %d, want %d", tc.seed, got, tc.want)
		}
	}
	for _, bad := range []string{"", "+", "-", "abc", "0x10", "0o17", "4__2", "_42", "42_", "4.2", "4 2"} {
		if _, err := parseSeed(bad); err == nil {
			t.Fatalf("parseSeed(%q) accepted, want error (Python int rejects)", bad)
		}
	}
	for _, seed := range []string{"9223372036854775808", "99999999999999999999999999", "4_2"} {
		t.Setenv("RESEMBL_SEED", seed)
		if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err != nil {
			t.Fatalf("New with RESEMBL_SEED=%q rejected: %v", seed, err)
		}
	}
	defer t.Setenv("RESEMBL_SEED", "")
	t.Setenv("RESEMBL_SEED", "0x10")
	if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err == nil {
		t.Fatal("New with RESEMBL_SEED=0x10 accepted, want rejection")
	}
}

// TestNowValidationMatchesPythonParseInstant pins numeric spellings
// where Go and Python disagreed: year 0000, comma fractional
// separator, fractional-offset tails. Checked against
// resembl.clock.parse_instant.
func TestNowValidationMatchesPythonParseInstant(t *testing.T) {
	valid := []string{
		"2024-06-01T12:00:00,5+00:00",
		"2024-06-01T12:00:00+00:00:00,5",
		"2024-06-01T12:00:00+000000,5",
		"2024-06-01T12:00:00+00:00:00.5",
		"2024-06-01T12:00:00+000000.5",
	}
	for _, v := range valid {
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err != nil {
			t.Fatalf("RESEMBL_NOW=%q rejected, Python accepts: %v", v, err)
		}
	}
	invalid := []string{
		"0000-01-01T00:00:00+00:00",
		"2024-06-01T12:00:00+00:00:00.abc",
		"2024-06-01T12:00:00+000000.abc",
		"2024-06-01T12:00:00+00:00:00.5junk",
		"2024-06-01T12:00:00+00:00:00.5.5",
		"2024-06-01T12:00:00+00:00:00..5",
		"2024-06-01T12:00:00+00:00:00.",
		"2024-06-01T12:00:00+00.5",
		"2024-06-01T12:00:00+0000.5",
		"2024-06-01T12:00:00,abc+00:00",
	}
	for _, v := range invalid {
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err == nil {
			t.Fatalf("RESEMBL_NOW=%q accepted, Python rejects", v)
		}
	}
}

// TestRecordDurationSumsExactNanoseconds pins the integer total:
// 100000 x 1ns through the float sum reads 0.00010000000000013679s,
// while the rendered sum must read the exact 0.000100.
//
// TestNowHour24AndUTCRangeMatchPythonParseInstant pins the two range
// spellings TestNowValidationMatchesPythonParseInstant missed:
// Python's fromisoformat accepts 24:00:00 (all-zero fraction) as the
// next day's midnight and rejects 24:00:01 / 24:01:00 / 24:00:00.5 /
// hour 25, while Go's parser rejects every hour-24 spelling; and
// parse_instant's astimezone(UTC) overflow (None) refuses instants
// whose UTC year leaves 0001..9999 (9999-12-31T23:59:59-01:00,
// 0001-01-01T00:00:00+01:00) that Go's parser accepts. Checked
// against resembl.clock.parse_instant. TestRecordFloatSubNanosecond
// Carry pins the carried-remainder rounding for float samples:
// 2000 x 0.4ns rounded per sample to zero under the old conversion
// and rendered 0.000000, while the exact 800ns total (Python's
// Fraction sum) renders 0.000001; a refused NaN between samples
// must not consume the carry.
func TestNowHour24AndUTCRangeMatchPythonParseInstant(t *testing.T) {
	valid := []string{
		"2024-06-01T24:00:00+00:00",
		"2024-06-01T24:00:00",
		"2024-06-01T24:00:00.0+00:00",
		"2024-06-01T24:00:00.000000+00:00",
		"2024-06-01T24:00:00,0+00:00",
		"2024-06-01T24:00:00+00:00:00.5",
		"2024-06-01 24:00:00+00:00",
		"2024-06-01t24:00:00z",
		"2024-06-01T24:00:00+05:00",
		"2024-02-28T24:00:00+00:00",
		"9999-12-31T23:59:59+00:00",
		"9999-12-31T00:00:00-23:59",
		"9999-12-31T23:59:59+00:00:01",
		"9999-12-31T23:59:59+000001",
		"0001-01-01T00:00:01+00:00:01",
		"0001-01-01T00:00:00-00:00:01",
		"0001-01-01T00:00:00+00:00",
		"0001-01-01T00:00:00+00:00:00.0000001",
		"9999-12-31T23:59:59.9999999-00:00:00.0000001",
		"0001-01-01T24:00:00+23:59",
		"0001-01-02T24:00:00+23:59",
	}
	for _, v := range valid {
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err != nil {
			t.Fatalf("RESEMBL_NOW=%q rejected, Python accepts: %v", v, err)
		}
	}
	invalid := []string{
		"2024-06-01T24:00:00.5+00:00",
		"2024-06-01T24:00:00,5+00:00",
		"2024-06-01T24:00:01+00:00",
		"2024-06-01T24:01:00+00:00",
		"2024-06-01T24:00:00.",
		"2024-06-01T24:00:00.+00:00",
		"2024-06-01T25:00:00+00:00",
		"2024-02-30T24:00:00+00:00",
		"2024-06-01T24:00:00-00:00",
		"9999-12-31T24:00:00+00:00",
		"9999-12-31T24:00:00-23:59",
		"9999-12-31T23:59:59-01:00",
		"0001-01-01T00:00:00+01:00",
		// normalizeOffset drops whole offset seconds before the
		// parse; at a year bound one dropped second flips the UTC
		// year Python's astimezone(UTC) refuses, in both the colon
		// and compact spellings.
		"9999-12-31T23:59:59-00:00:01",
		"0001-01-01T00:00:00+00:00:01",
		"0001-01-01T00:00:00+000001",
		"9999-12-31T23:59:59-000001",
		// A fractional offset second survives Python's microsecond
		// truncation (00.0000001s truncates to a zero offset and
		// accepts above; anything from 1us up underflows/overflows).
		"0001-01-01T00:00:00+00:00:00.5",
		"0001-01-01T00:00:00+00:00:00.000001",
		"0001-01-01T00:00:00+00:00:01.5",
		"9999-12-31T23:59:59.999999-00:00:00.000001",
	}
	for _, v := range invalid {
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second); err == nil {
			t.Fatalf("RESEMBL_NOW=%q accepted, Python rejects", v)
		}
	}
}

func TestRecordFloatSubNanosecondCarry(t *testing.T) {
	key := [2]string{"/v1/find", "2xx"}
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		sumsNs:   make(map[[2]string]int64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	for i := 0; i < 2000; i++ {
		m.record("/v1/find", 200, 0.4e-9)
	}
	if got, ok := m.snapshotNs(key); !ok || got < 799 || got > 801 {
		t.Fatalf("2000 x 0.4ns total = %d ns (recorded=%v), want ~800 (exact 800ns within float carry drift)", got, ok)
	}
	if out := m.render(); !strings.Contains(out, "} 0.000001\n") {
		t.Fatalf("2000 x 0.4ns sum must render 0.000001 like the exact total:\n%s", out)
	}
	m2 := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		sumsNs:   make(map[[2]string]int64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	m2.record("/v1/find", 200, 0.4e-9)
	m2.record("/v1/find", 200, math.NaN())
	m2.record("/v1/find", 200, 0.4e-9)
	m2.record("/v1/find", 200, 0.4e-9)
	if got, ok := m2.snapshotNs(key); !ok || got != 1 {
		t.Fatalf("3 x 0.4ns with a refused NaN between = %d ns (recorded=%v), want 1 (carry 0.4+0.4+0.4 rounds to 1)", got, ok)
	}
}

func TestRecordDurationSumsExactNanoseconds(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		sumsNs:   make(map[[2]string]int64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	for i := 0; i < 100000; i++ {
		m.recordDuration("/v1/find", 200, time.Nanosecond)
	}
	if out := m.render(); !strings.Contains(out, "} 0.000100\n") {
		t.Fatalf("exact ns sum missing from render:\n%s", out)
	}
	m2 := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		sumsNs:   make(map[[2]string]int64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	m2.recordDuration("/v1/find", 200, 1500*time.Millisecond)
	if out := m2.render(); !strings.Contains(out, "} 1.500000\n") {
		t.Fatalf("1.5s sum missing from render:\n%s", out)
	}
	m3 := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	m3.record("/v1/find", 200, 0.25)
	if out := m3.render(); !strings.Contains(out, "} 0.250000\n") {
		t.Fatalf("float-only sum missing from render:\n%s", out)
	}
}

// TestRecordLargeFloatSaturatesNsSum pins the float-to-nanoseconds
// conversion in record: a finite sample above MaxInt64 ns (e.g.
// MaxFloat64 seconds) must saturate at MaxInt64, not convert to
// MinInt64 -- Go's out-of-range float-to-int result is
// implementation-specific, and MinInt64 seeded the ns total that
// appendDurationSeconds guarantees is >= 0, rendering a negative
// sum and permanently poisoning later totals for the series.
func TestRecordLargeFloatSaturatesNsSum(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	key := [2]string{"/v1/find", "2xx"}
	m.record("/v1/find", 200, math.MaxFloat64)
	if got, ok := m.snapshotNs(key); !ok || got != math.MaxInt64 {
		t.Fatalf("MaxFloat64 seconds ns sum = %d (recorded=%v), want saturation at %d", got, ok, int64(math.MaxInt64))
	}
	m.record("/v1/find", 200, 0.001)
	if got, ok := m.snapshotNs(key); !ok || got != math.MaxInt64 {
		t.Fatalf("ns sum after ordinary sample = %d (recorded=%v), want saturated %d", got, ok, int64(math.MaxInt64))
	}
	if out := m.render(); !strings.Contains(out, "9223372036.854776") || strings.Contains(out, "-9223372036") {
		t.Fatalf("saturated render must spell MaxInt64 ns, not a negative:\n%s", out)
	}
	m2 := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	m2.record("/v1/find", 200, -5)
	m2.record("/v1/find", 200, math.NaN())
	if got, ok := m2.snapshotNs(key); ok {
		t.Fatalf("refused samples seeded sumsNs: %v", got)
	}
}

// TestRecordSampleRefusesNegativeNsWithUsableFloat pins the
// seconds/ns pairing at the recordSample choke point: both
// production callers derive ns from the same duration as the
// float, so a negative ns beside a usable float is a corrupt
// reading, refused as unknown like a negative float. Accepting
// it seeded sumsNs negative, and Go's truncating % spelled a
// negative sum as garbage digits. The render clamp is the
// second line, pinned here through a planted sumsNs entry.
func TestRecordSampleRefusesNegativeNsWithUsableFloat(t *testing.T) {
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
	}
	key := [2]string{"/v1/find", "2xx"}
	m.recordSample("/v1/find", 200, 0.001, -1999999999, true)
	if got, ok := m.snapshotNs(key); ok {
		t.Fatalf("negative ns sample seeded sumsNs: %v", got)
	}
	if sum, n, recorded := m.snapshot(key); recorded || n != 0 || sum != 0 {
		t.Fatalf("negative ns sample recorded sum=%v count=%d recorded=%v, want refused", sum, n, recorded)
	}
	if out := m.render(); !strings.Contains(out, "resembl_service_request_latency_unknown_total 1\n") {
		t.Fatalf("negative ns sample not counted unknown:\n%s", out)
	}
	m.sumsNs = map[[2]string]int64{key: -1999999999}
	m.counts[key] = 1
	m.sums[key] = 0.001
	if out := string(appendDurationSeconds(nil, -1999999999)); out != "0.000000" {
		t.Fatalf("negative ns render = %q, want 0.000000", out)
	}
	if out := m.render(); !strings.Contains(out, "} 0.000000\n") {
		t.Fatalf("planted negative sum must clamp, not digit-render garbage:\n%s", out)
	}
}

// TestAppendDurationSecondsRoundsHalfEven pins the display rounding
// of the integer-ns render lanes against the float lane and the
// Python mirror: both format with round-half-even, so a truncating
// ns lane rendered the same total differently depending on the entry
// path (1999999ns read 0.001999 through the ns lane, 0.002000 through
// the float lane). Exact decimal ties round to the even last kept
// digit, and a carry out of the fraction folds into the whole
// seconds without overflowing at MaxInt64.
func TestAppendDurationSecondsRoundsHalfEven(t *testing.T) {
	for _, tc := range []struct {
		ns   int64
		want string
	}{
		{1999999, "0.002000"},
		{1499999, "0.001500"},
		{1500, "0.000002"},
		{2500, "0.000002"},
		{3500, "0.000004"},
		{999999500, "1.000000"},
		{9223372036854775807, "9223372036.854776"},
	} {
		if got := string(appendDurationSeconds(nil, tc.ns)); got != tc.want {
			t.Fatalf("appendDurationSeconds(%d) = %q, want %q", tc.ns, got, tc.want)
		}
	}
	for _, tc := range []struct {
		ns   int64
		want string
	}{
		{1500000, "0.002"},
		{2500000, "0.002"},
		{1999999, "0.002"},
		{999500000, "1.000"},
		{9223372036854775807, "9223372036.855"},
	} {
		if got := string(appendDurationSecondsMs(nil, tc.ns)); got != tc.want {
			t.Fatalf("appendDurationSecondsMs(%d) = %q, want %q", tc.ns, got, tc.want)
		}
	}
}

// TestAppendDurationMsNegativeClampAndSignedZeroPin covers lanes
// the half-even tables do not: the millisecond render lane's
// negative clamp (appendDurationSecondsMs has its own negativity
// test, so a fault there renders garbage digits only on the ms
// path, while appendDurationSeconds' clamp is pinned separately),
// a full ms half-even sweep mirroring the seconds table, and the
// float sample lane's signed zero: -0.0 is neither negative nor
// non-finite (seconds < 0 is false for -0.0), so record() must
// accept it as a known zero duration — bucketed, summed, counted —
// never as unknown, and render it as 0.000000, never -0.000000.
// Numeric equality conflates -0.0 and 0.0, so the sign bit itself
// is asserted via math.Signbit before the record checks.
func TestAppendDurationMsNegativeClampAndSignedZeroPin(t *testing.T) {
	for _, ns := range []int64{-1, -1999999, -1500000, -9223372036854775807} {
		got := string(appendDurationSecondsMs(nil, ns))
		if got != "0.000" {
			t.Fatalf("appendDurationSecondsMs(%d) = %q, want 0.000 (negative clamp)", ns, got)
		}
		if strings.Contains(got, "-") {
			t.Fatalf("appendDurationSecondsMs(%d) rendered negative sign: %q", ns, got)
		}
	}
	for _, tc := range []struct {
		ns   int64
		want string
	}{
		{499999, "0.000"},
		{500000, "0.000"},
		{1499999, "0.001"},
		{1500000, "0.002"},
		{2500000, "0.002"},
		{3500000, "0.004"},
		{4500000, "0.004"},
		{1999999, "0.002"},
		{999499999, "0.999"},
		{999500000, "1.000"},
		{9223372036854775807, "9223372036.855"},
	} {
		if got := string(appendDurationSecondsMs(nil, tc.ns)); got != tc.want {
			t.Fatalf("appendDurationSecondsMs(%d) = %q, want %q", tc.ns, got, tc.want)
		}
	}
	negZero := math.Copysign(0, -1)
	if !math.Signbit(negZero) || negZero != 0 {
		t.Fatal("planted -0.0 lost its sign bit")
	}
	if math.Signbit(0.0) {
		t.Fatal("planted +0.0 gained a sign bit")
	}
	m := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	m.record("/v1/find", 200, negZero)
	if m.latencyUnknown != 0 {
		t.Fatalf("-0.0 counted unknown (%d), want known zero", m.latencyUnknown)
	}
	key := [2]string{"/v1/find", "2xx"}
	sum, count, recorded := m.snapshot(key)
	if !recorded || count != 1 || sum != 0 || math.Signbit(sum) {
		t.Fatalf("-0.0 snapshot sum=%v count=%d recorded=%v signbit=%v, want +0/1/true/false", sum, count, recorded, math.Signbit(sum))
	}
	out := m.render()
	if !strings.Contains(out, "} 0.000000\n") {
		t.Fatalf("-0.0 sum must render 0.000000:\n%s", out)
	}
	if strings.Contains(out, "-0.000") {
		t.Fatalf("-0.0 rendered a signed zero:\n%s", out)
	}
	// +0.0 through the same lane renders identically.
	m2 := &serviceMetrics{
		requests: make(map[[2]string]int64),
		buckets:  make(map[[3]interface{}]int64),
		sums:     make(map[[2]string]float64),
		counts:   make(map[[2]string]int64),
		started:  time.Unix(0, 0),
		now:      func() time.Time { return time.Unix(0, 0) },
	}
	m2.record("/v1/find", 200, 0.0)
	if out2 := m2.render(); !strings.Contains(out2, "} 0.000000\n") || strings.Contains(out2, "-0.000") {
		t.Fatalf("+0.0 render mismatch:\n%s", out2)
	}
}
