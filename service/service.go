// Package service provides a portable, fail-closed boundary around a Resembl engine.
package service

import (
	"bytes"
	"cmp"
	"context"
	crypto_rand "crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"math"
	"math/rand"
	"net/http"
	"os"
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
	"unicode/utf8"

	"github.com/maci0/resembl/service/internal/buildinfo"
)

// Authorizer authenticates the caller and checks a server-selected resource and verb.
// Implementations must consult current native authority and fail closed on uncertainty.
type Authorizer interface {
	Allow(context.Context, string, string, string) (bool, error)
}

// Engine invokes a qualified pinned Resembl instance; it must honor cancellation.
type Engine interface {
	Find(context.Context, json.RawMessage) (json.RawMessage, error)
}

type BatchEngine interface {
	FindBatch(context.Context, json.RawMessage) (json.RawMessage, error)
}

type DenyAll struct{}

func (DenyAll) Allow(context.Context, string, string, string) (bool, error) { return false, nil }

// Service is the HTTP handler. Authority, Engine and Resource are set
// once by New and never mutated afterwards: ServeHTTP reads them from
// concurrent handler goroutines (net/http requires the handler to be
// concurrency-safe), and custody follows the same holder pattern below.
// They stay unexported so no caller can rebind them under live requests:
// a plain field write racing Allow/Find is a data race, and a torn
// interface write can dispatch to a half-published engine. Construct
// with New, install custody with SetCustody before serving (the field
// is an atomic pointer so that call is race-safe too).
type Service struct {
	authority Authorizer
	engine    Engine
	resource  string
	slots     chan struct{}
	timeout   time.Duration
	custody   atomic.Pointer[custodyHolder]
	metrics   *serviceMetrics
	// logger is the standard logger when set at construction, nil
	// meaning the package default (log.Printf). Tests inject a
	// per-service logger instead of swapping the process-global
	// log.SetOutput, which races any other goroutine still logging
	// through the standard logger and captures unrelated tests' lines.
	// An atomic pointer so injection stays race-safe even if a test
	// (or a future caller) installs it while handlers are logging:
	// a plain *log.Logger field would race logf's read and could
	// tear the pointer.
	logger atomic.Pointer[log.Logger]
}

func (s *Service) logf(format string, args ...any) {
	if s != nil {
		if logger := s.logger.Load(); logger != nil {
			logger.Printf(format, args...)
			return
		}
	}
	log.Printf(format, args...)
}

type custodyHolder struct {
	custody Custody
}

// safeLogPath strips control characters from paths and error text so neither
// can forge log entries when logged via log.Printf.
func safeLogPath(p string) string {
	// Fast path: most inputs (method, path, a valid supplied request id)
	// contain no control character, and strings.Map would still allocate
	// a fresh string to return an unchanged copy. One fused scan
	// classifies p: no control rune on valid UTF-8 returns p unchanged
	// (the old safeLogPathClean predicate); a control rune on valid
	// UTF-8 strips here without re-running strings.Map's decode over
	// the same bytes; invalid UTF-8 alone still takes the Map path so
	// replacement behaviour is unchanged. The valid-UTF-8 strip is
	// byte-identical to the Map arm: the Map drops exactly the control
	// runes classifyLogPath names and keeps every other rune's encoding, and
	// on valid UTF-8 those runes are the byte patterns below (C1 =
	// C2 80..9F, U+2028/9 = E2 80 A8/A9, a continuation byte never
	// matches a lead-byte pattern), bytes < 0x80 other than the named
	// controls copied verbatim, other bytes copied verbatim. This
	// saves the second and third scans the clean+Map pair paid on
	// every dirty input (request ids, 404 echoes, logged errors).
	clean, valid := classifyLogPath(p)
	if clean {
		return p
	}
	if !valid {
		return strings.Map(func(ch rune) rune {
			if ch < 0x20 || (ch >= 0x7f && ch <= 0x9f) || ch == '\u2028' || ch == '\u2029' {
				return -1
			}
			return ch
		}, p)
	}
	var b strings.Builder
	b.Grow(len(p))
	for i := 0; i < len(p); {
		c := p[i]
		switch {
		case c < 0x20 || c == 0x7f:
			i++
		case c == 0xc2 && i+1 < len(p) && p[i+1] >= 0x80 && p[i+1] <= 0x9f:
			i += 2
		case c == 0xe2 && i+2 < len(p) && p[i+1] == 0x80 && (p[i+2] == 0xa8 || p[i+2] == 0xa9):
			i += 3
		default:
			b.WriteByte(c)
			i++
		}
	}
	return b.String()
}

// classifyLogPath reports, in one scan, whether p is valid UTF-8 with
// no control rune safeLogPath strips (clean), and whether p is valid
// UTF-8 at all (valid). clean implies valid. It folds the utf8.ValidString
// pass and the hasControlRune pass safeLogPathClean ran separately:
// decoding with utf8.DecodeRuneInString names validity and the rune
// at once, and the control test is the same rune predicate the Map
// arm applies. safeLogPathClean is the one-scan clean arm of this
// classifier, so the per-request adoption check pays one decode
// pass, not a validity pass plus a byte scan.
func classifyLogPath(p string) (clean, valid bool) {
	valid = true
	for i := 0; i < len(p); {
		r, size := utf8.DecodeRuneInString(p[i:])
		if r == utf8.RuneError && size <= 1 {
			return false, false
		}
		if r < 0x20 || (r >= 0x7f && r <= 0x9f) || r == '\u2028' || r == '\u2029' {
			clean = false
			// Keep scanning for validity only: the strip arm above
			// needs no second decode, but a later invalid byte must
			// still route to the Map arm, whose replacement sizes
			// differ. Validity is the only remaining question.
			for i += size; i < len(p); {
				r2, sz := utf8.DecodeRuneInString(p[i:])
				if r2 == utf8.RuneError && sz <= 1 {
					return false, false
				}
				i += sz
			}
			return false, true
		}
		i += size
	}
	return true, true
}

// safeLogPathClean reports whether p needs no stripping: valid UTF-8
// with no control rune. It is exactly the predicate under which
// safeLogPath(p) == p, so callers that only need that equality (the
// supplied-request-id adoption check) need not materialize the copy
// safeLogPath would return for a dirty input just to compare it away.
func safeLogPathClean(p string) bool {
	clean, _ := classifyLogPath(p)
	return clean
}

// latency buckets mirror the Python server's histogram bounds so both
// exposures answer the same latency questions.
var latencyBuckets = []float64{0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 30.0}

// latencyTopBound is the largest finite bucket bound: samples above
// it (or non-finite) count only in the +Inf bucket.
var latencyTopBound = latencyBuckets[len(latencyBuckets)-1]

// latencyLabels names every path label record can produce; record
// resolves a request to one of these indices so its map keys are
// built from pre-spelled strings, never fresh composites of the
// request path.
var latencyLabels = []string{"/v1/find", "/v1/find-batch", "/healthz", "/metrics", "other"}

var latencyClasses = []string{"2xx", "4xx", "5xx", "other"}

// bucketKeys pre-builds every buckets map key record can touch: 5
// labels x 4 classes x 9 bounds. A fresh [3]interface{} composite per
// record boxes the int index (one allocation and an interface hash
// per request); the table folds that cost to once at init, and
// render reuses the same keys to read the counts back.
var bucketKeys = func() [5][4][9][3]interface{} {
	var table [5][4][9][3]interface{}
	for li, label := range latencyLabels {
		for ci, class := range latencyClasses {
			for idx := range table[li][ci] {
				table[li][ci][idx] = [3]interface{}{label, class, idx}
			}
		}
	}
	return table
}()

func latencyLabelIndex(label string) int {
	switch label {
	case "/v1/find":
		return 0
	case "/v1/find-batch":
		return 1
	case "/healthz":
		return 2
	case "/metrics":
		return 3
	default:
		return 4
	}
}

func statusClassIndex(status int) int {
	switch {
	case status >= 200 && status < 300:
		return 0
	case status >= 400 && status < 500:
		return 1
	case status >= 500 && status < 600:
		return 2
	default:
		return 3
	}
}

func statusClassIndexOfLabel(class string) int {
	switch class {
	case "2xx":
		return 0
	case "4xx":
		return 1
	case "5xx":
		return 2
	default:
		return 3
	}
}

// latencyBucketLabels is latencyBuckets pre-formatted with the same
// FormatFloat(bound, 'f', -1, 64) spelling render emits: the bounds are
// constants, so formatting them on every scrape was repeated work.
var latencyBucketLabels = func() []string {
	labels := make([]string, len(latencyBuckets))
	for i, bound := range latencyBuckets {
		labels[i] = strconv.FormatFloat(bound, 'f', -1, 64)
	}
	return labels
}()

// latencyBucketQuoted is latencyBucketLabels with the surrounding
// double quotes appendQuoted adds already present: the bounds are
// finite FormatFloat spellings (digits and '.'), so AppendQuote's
// %q spelling is exactly the quote-wrapped form, hoisted once
// instead of re-scanned and re-quoted per bucket per scrape.
var latencyBucketQuoted = func() []string {
	quoted := make([]string, len(latencyBucketLabels))
	for i, label := range latencyBucketLabels {
		quoted[i] = strconv.Quote(label)
	}
	return quoted
}()

// latencyLabelQuoted / latencyClassQuoted are latencyLabels and
// latencyClasses quote-wrapped once, for render's per-series lines:
// the same label/class pair was re-scanned by appendQuoted on every
// one of its 9 bucket lines plus the +Inf, sum and count lines
// (12 scans per series per scrape). The tables hold only printable
// ASCII with no quote or backslash, so strconv.Quote is exactly the
// appendQuoted fast path, baked once.
var latencyLabelQuoted = func() [5]string {
	var quoted [5]string
	for i, label := range latencyLabels {
		quoted[i] = strconv.Quote(label)
	}
	return quoted
}()

var latencyClassQuoted = func() [4]string {
	var quoted [4]string
	for i, class := range latencyClasses {
		quoted[i] = strconv.Quote(class)
	}
	return quoted
}()

// quotedLabelsOf resolves a rendered label/class pair at the indices
// render already derived for its bucket lookups, falling back to
// appendQuoted's own spelling for a pair record never produced
// (render only iterates keys record wrote, so the fallback is
// unreachable today; it keeps the fast path from changing output if
// a future label joins the maps). Taking the indices instead of
// re-deriving them here drops a second switch pair per series per
// scrape; the index test it folds in is verbatim the one this
// resolver made before.
func quotedLabelsOf(label, class string, li, ci int) (string, string) {
	if latencyLabels[li] == label && latencyClasses[ci] == class {
		return latencyLabelQuoted[li], latencyClassQuoted[ci]
	}
	return strconv.Quote(label), strconv.Quote(class)
}

// statusLabels pre-spells every HTTP status in 100..599 (the only
// range ServeHTTP records) so record does not allocate a strconv.Itoa
// string on every request; render already orders by that decimal
// spelling, and the table spells each entry exactly as Itoa would.
var statusLabels = func() []string {
	labels := make([]string, 600)
	for i := 100; i < 600; i++ {
		labels[i] = strconv.Itoa(i)
	}
	return labels
}()

func statusLabelOf(status int) string {
	if status >= 0 && status < len(statusLabels) && statusLabels[status] != "" {
		return statusLabels[status]
	}
	return strconv.Itoa(status)
}

// serviceMetrics holds in-process counters exposed at GET /metrics.
// No user-controlled label values: cardinality is bounded by fixed paths
// and status codes, mirroring the Python server.
type serviceMetrics struct {
	mu       sync.Mutex
	requests map[[2]string]int64
	// buckets holds, per (label, class, bucket index), non-cumulative
	// counts: an observation increments only the first bound (in
	// ascending order) reaching it. render prefix-sums them into the
	// cumulative histogram Prometheus expects, so record touches one
	// map entry instead of one entry per bound on every request.
	// The index is an int rather than the float bound itself, so the
	// key needs no interface boxing (and its hash) on every record.
	buckets map[[3]interface{}]int64
	sums    map[[2]string]float64
	// sumsNs is the exact integer-nanosecond companion of sums for
	// values that entered through the clock (recordDuration): the
	// float sum accumulates binary error over long runs (100k x 1ns
	// reads 0.00010000000000013679s), so render prefers the exact
	// integer total, formatted from nanoseconds without a float.
	sumsNs map[[2]string]int64
	// floatRem holds, per series, the sub-nanosecond remainder (in
	// nanoseconds, within [-0.5, 0.5]) that record()'s half-even
	// rounding of the previous float sample left uncounted, so the
	// next float sample rounds against the carried total instead of
	// discarding its fraction. Lazily allocated: series that only
	// ever see recordDuration never touch it.
	floatRem map[[2]string]float64
	counts   map[[2]string]int64
	// now is the clock read by render and Service.now. Resolved
	// under mu (clockSnapshot) and written only at construction or
	// through setClock under the same mu, so the two-word func
	// value can never tear against a concurrent handler read.
	// (A test that re-pins before the first request writes the
	// field directly, before any reader goroutine exists.)
	started time.Time
	now     func() time.Time
	busy    int64
	// pinned reports RESEMBL_NOW pinned the clock at New: every
	// elapsed is 0 by construction, not measured. Set once at
	// construction; record() reads it under mu (no race with New).
	pinned bool
	// latencyUnknown counts answers whose latency entered no
	// histogram: pinned-clock readings, and non-finite/negative
	// readings (a backwards wall-clock step). Mirrors the Python
	// server's latency_unknown counter.
	latencyUnknown int64
}

func (m *serviceMetrics) recordBusy() {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.busy++
}

func (m *serviceMetrics) record(path string, status int, seconds float64) {
	// The float sample enters the exact total through
	// recordSampleFloat, which rounds the carried sub-nanosecond
	// remainder (see floatRem) instead of rounding this sample alone.
	m.recordSampleFloat(path, status, seconds)
}

// recordDuration is the clock path: it records an elapsed
// time.Duration in integer nanoseconds, never through float
// seconds for the total. Routing elapsed.Seconds() (float64,
// 53-bit mantissa) into the sum rounded sub-microsecond readings
// and accumulated binary error (100k x 1ns read
// 0.00010000000000013679s in float). The float sample is still
// computed for bucket placement, matching Python which compares
// float seconds against float bounds; the exact integer total
// is what render prefers when present.
func (m *serviceMetrics) recordDuration(path string, status int, elapsed time.Duration) {
	m.recordSample(path, status, elapsed.Seconds(), int64(elapsed), true)
}

// recordSampleFloat is record()'s path into recordSampleMode: the
// integer-nanosecond increment is derived under mu from the carried
// sub-nanosecond remainder, so concurrent float samples cannot lose
// a remainder between a read outside the lock and the add inside it.
func (m *serviceMetrics) recordSampleFloat(path string, status int, seconds float64) {
	m.recordSampleMode(path, status, seconds, 0, true, true)
}

func (m *serviceMetrics) recordSample(path string, status int, seconds float64, ns int64, hasNs bool) {
	m.recordSampleMode(path, status, seconds, ns, hasNs, false)
}

// floatNsDeltaLocked converts one finite float sample to the integer
// nanosecond increment to add to sumsNs, consuming the series'
// carried remainder. The caller holds mu and has already refused
// negative/non-finite samples, so seconds >= 0 here. Bounds are
// checked before the float-to-int cast: Go defines an out-of-range
// conversion as implementation-specific (MinInt64 on amd64), so a
// finite sample above ~292 years (MaxFloat64 scales to +Inf) would
// seed sumsNs negative and poison every later total — saturate at
// MaxInt64 instead, the same cap the accumulation below applies.
// Rounding is half-even against the carried remainder, not per
// sample: per-sample rounding dropped every 0.4ns fraction, so
// 2000 x 0.4ns accumulated 0ns and rendered 0.000000 while the exact
// 800ns total (Python's Fraction sum) renders 0.000001; truncating
// dropped sub-nanosecond samples entirely (1112 x 0.9ns read zero).
// A single sample still rounds half-even on its own (1.5ns → 2,
// 2.5ns → 2) because the remainder starts at zero.
func (m *serviceMetrics) floatNsDeltaLocked(key [2]string, seconds float64) int64 {
	if m.floatRem == nil {
		m.floatRem = make(map[[2]string]float64)
	}
	combined := m.floatRem[key] + seconds*1e9
	rounded := math.RoundToEven(combined)
	if rounded >= 9223372036854775807.0 {
		m.floatRem[key] = 0
		return math.MaxInt64
	}
	if rounded <= 0 {
		// A zero increment still carries its fraction forward
		// (combined within [-0.5, 0.5] here); a later sample's
		// increment must round against it, as the exact total does.
		m.floatRem[key] = combined
		return 0
	}
	m.floatRem[key] = combined - rounded
	return int64(rounded)
}

func (m *serviceMetrics) recordSampleMode(path string, status int, seconds float64, ns int64, hasNs bool, fromFloat bool) {
	labelIdx := latencyLabelIndex(path)
	label := latencyLabels[labelIdx]
	classIdx := statusClassIndex(status)
	key := [2]string{label, latencyClasses[classIdx]}
	m.mu.Lock()
	defer m.mu.Unlock()
	m.requests[[2]string{label, statusLabelOf(status)}]++
	if m.pinned {
		// A pinned clock makes every reading 0 by construction, not
		// a measured instant success: bucketing it would let a
		// latency percentile read 0 as the fastest verdict (passes
		// regressions / fails nothing). Count it unknown so the
		// figure decides nothing, exactly as the Python server
		// refuses pinned readings in record_request.
		m.latencyUnknown++
		return
	}
	// Refuse non-finite and negative samples as unknown, exactly as
	// Python record_request: elapsed is a time.Time difference, so
	// a backwards wall-clock step between started and capture makes
	// it negative, and a NaN/+Inf sample would poison sums forever.
	// Clamping to 0 (or counting only in +Inf) would ship a fake
	// instant/huge latency beside genuine measurements. Counted in
	// requests_total and latency_unknown only -- no bucket/sum/count.
	// A negative ns paired with a usable float is the same class of
	// corrupt reading: both callers derive ns from the float's own
	// duration, so a mismatch can only seed sumsNs negative (the
	// saturation branch below covers ns > 0 overflow only), which
	// the render then spells as a negative or garbage duration.
	if seconds < 0 || math.IsNaN(seconds) || math.IsInf(seconds, 0) || (hasNs && !fromFloat && ns < 0) {
		m.latencyUnknown++
		return
	}
	if fromFloat {
		// Derive the increment only for a sample that will be
		// recorded: a refused or pinned sample above must leave the
		// carried remainder untouched, or a rejected reading would
		// shift the rounding of every later genuine one.
		ns = m.floatNsDeltaLocked(key, seconds)
	}
	next := m.sums[key] + seconds
	if math.IsInf(next, 0) {
		// Saturate finite overflow (only reachable with synthetic
		// samples near MaxFloat64; a real Duration is at most
		// ~9.2e9s): a finite ceiling beats rendering +Inf.
		next = math.MaxFloat64
	}
	m.sums[key] = next
	if hasNs {
		if m.sumsNs == nil {
			m.sumsNs = make(map[[2]string]int64)
		}
		// Saturate at MaxInt64 ns (~292 years of summed latency):
		// a wrapped negative total would render as a negative
		// duration sum. Real elapsed values are <= ~9.2e9s each,
		// so reaching the cap needs ~1e9 maximal requests.
		total := m.sumsNs[key]
		if ns > 0 && total > math.MaxInt64-ns {
			m.sumsNs[key] = math.MaxInt64
		} else {
			m.sumsNs[key] = total + ns
		}
	}
	m.counts[key]++
	if seconds <= latencyTopBound {
		if idx := sort.SearchFloat64s(latencyBuckets, seconds); idx < len(latencyBuckets) {
			m.buckets[bucketKeys[labelIdx][classIdx][idx]]++
		}
	}
}

// snapshot returns copies of the latency sums and counts for key,
// taken under mu. Tests (and any future reader outside render) must
// use it instead of reading the maps directly: record() writes them
// under mu from handler goroutines, so an unlocked read races with
// a concurrent record and can observe a partially updated pair.
// recorded reports a count for key, not a sum entry.
func (m *serviceMetrics) snapshot(key [2]string) (sum float64, count int64, recorded bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	sum = m.sums[key]
	count, recorded = m.counts[key]
	return sum, count, recorded
}

// snapshotNs returns the integer-nanosecond latency sum for key,
// taken under mu, so tests asserting the exact total do not read
// sumsNs unlocked while handler goroutines record into it.
func (m *serviceMetrics) snapshotNs(key [2]string) (int64, bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	ns, ok := m.sumsNs[key]
	return ns, ok
}

// pairLexLess orders [label, second] keys lexicographically. It
// short-circuits: cmp.Or evaluated both cmp.Compare calls eagerly
// per comparison, paying the second string compare even when the
// first already decided the order on every scrape sort.
func pairLexLess(a, b [2]string) int {
	if c := cmp.Compare(a[0], b[0]); c != 0 {
		return c
	}
	return cmp.Compare(a[1], b[1])
}

func (m *serviceMetrics) render() string {
	// Read the clock before taking mu: m.now is a caller-supplied func
	// and must not run under the lock (a callback re-entering record/
	// render would deadlock on the non-reentrant mutex, and a slow
	// clock would stall every recording handler). started is immutable
	// after construction, so the subtraction needs no lock either.
	nowFn := m.clockSnapshot()
	if nowFn == nil {
		nowFn = time.Now
	}
	uptime := nowFn().Sub(m.started)
	// Resolve the shipped verdict before taking mu, for the same
	// reason as the clock above: Shipped's sync.Once runs
	// debug.ReadBuildInfo on first use, and running that init (file
	// I/O plus a full parse) under mu stalls every recording handler
	// behind the first scrape and widens the lock-order window
	// against the Once's internal lock. The verdict is immutable
	// after that init, so reading it unlocked is race-free.
	shipped := buildinfo.Shipped()
	m.mu.Lock()
	defer m.mu.Unlock()
	// Cardinality is bounded (≤5 labels × statuses + 9 buckets each);
	// pre-size so a scrape does not grow the buffer by doubling. Manual
	// appends instead of fmt.Fprintf: Fprintf boxed every argument and
	// re-quoted every label per line (57 allocs/op in the bench profile).
	buf := make([]byte, 0, 2048+len(m.requests)*128+len(m.counts)*1280)
	// The latency series below are durations this process measured:
	// label them with the build mode they were timed in, beside the
	// figures, so a histogram scraped from a race/-cover/unoptimized
	// build cannot be read as the shipped mode's. The verdict comes
	// from buildinfo (the -version/startup line's own rule), never
	// re-derived here.
	buf = append(buf, "# HELP resembl_service_build_shipped 1 when this process was built in the shipped (optimized) mode, 0 otherwise.\n# TYPE resembl_service_build_shipped gauge\n"...)
	if shipped {
		buf = append(buf, "resembl_service_build_shipped 1\n"...)
	} else {
		buf = append(buf, "resembl_service_build_shipped 0\n"...)
	}
	buf = append(buf, "# HELP resembl_service_up 1 while this process is answering requests.\n# TYPE resembl_service_up gauge\nresembl_service_up 1\n"...)
	buf = append(buf, "# HELP resembl_service_uptime_seconds Seconds since this process started serving.\n# TYPE resembl_service_uptime_seconds gauge\n"...)
	// Clamp a backwards clock step (or a pinned RESEMBL_NOW ahead of a
	// later real read) at zero: negative uptime is not a duration the
	// process has been up, and rate() over it reads as a restart.
	if uptime < 0 {
		uptime = 0
	}
	buf = append(buf, "resembl_service_uptime_seconds "...)
	buf = appendDurationSecondsMs(buf, int64(uptime))
	buf = append(buf, '\n')
	buf = append(buf, "# HELP resembl_service_busy_total Requests refused because every concurrency slot was held.\n# TYPE resembl_service_busy_total counter\n"...)
	buf = append(buf, "resembl_service_busy_total "...)
	buf = strconv.AppendInt(buf, m.busy, 10)
	buf = append(buf, '\n')
	buf = append(buf, "# HELP resembl_service_requests_total Requests answered, by path and status.\n# TYPE resembl_service_requests_total counter\n"...)
	requestKeys := make([][2]string, 0, len(m.requests))
	for key := range m.requests {
		requestKeys = append(requestKeys, key)
	}
	// Status compared as its decimal spelling, exactly as the
	// string-keyed map has always ordered it.
	slices.SortFunc(requestKeys, pairLexLess)
	for _, key := range requestKeys {
		buf = append(buf, "resembl_service_requests_total{path="...)
		buf = appendQuoted(buf, key[0])
		buf = append(buf, ",status="...)
		buf = appendQuoted(buf, key[1])
		buf = append(buf, "} "...)
		buf = strconv.AppendInt(buf, m.requests[key], 10)
		buf = append(buf, '\n')
	}
	buf = append(buf, "# HELP resembl_service_request_duration_seconds Answered-request latency, by path and status class.\n# TYPE resembl_service_request_duration_seconds histogram\n"...)
	keys := make([][2]string, 0, len(m.counts))
	for key := range m.counts {
		keys = append(keys, key)
	}
	slices.SortFunc(keys, pairLexLess)
	buf = append(buf, "# HELP resembl_service_request_latency_unknown_total Answers whose latency entered no duration bucket, sum, or count (pinned clock or non-finite/negative reading); counted in requests_total only.\n# TYPE resembl_service_request_latency_unknown_total counter\n"...)
	buf = append(buf, "resembl_service_request_latency_unknown_total "...)
	buf = strconv.AppendInt(buf, m.latencyUnknown, 10)
	buf = append(buf, '\n')
	if m.pinned {
		// Durations read 0 by construction under RESEMBL_NOW; without
		// this line a scraper reads prior/empty histograms as
		// measurements. Mirrors Python's resembl_clock_pinned.
		buf = append(buf, "# HELP resembl_service_clock_pinned 1 while RESEMBL_NOW pins durations to 0.\n# TYPE resembl_service_clock_pinned gauge\nresembl_service_clock_pinned 1\n"...)
	}
	for _, key := range keys {
		label, class := key[0], key[1]
		// buckets are stored non-cumulatively; prefix-sum into the
		// cumulative counts the exposition format requires. A key
		// with no finite-bucket observation (e.g. every latency above
		// the top bound, or NaN) renders zeros here, as before.
		labelIdx, classIdx := latencyLabelIndex(label), statusClassIndexOfLabel(class)
		// Pre-quoted label/class (see latencyLabelQuoted): this series
		// previously re-scanned both spellings with appendQuoted on
		// each of its 12 lines. Resolved once here and reused verbatim
		// on every line -- same bytes, same order. The indices above
		// serve both the bucket keys and this lookup, so neither the
		// switches nor the table compares run twice per series.
		qLabel, qClass := quotedLabelsOf(label, class, labelIdx, classIdx)
		var cumulative int64
		for idx, boundQuoted := range latencyBucketQuoted {
			cumulative += m.buckets[bucketKeys[labelIdx][classIdx][idx]]
			buf = append(buf, "resembl_service_request_duration_seconds_bucket{path="...)
			buf = append(buf, qLabel...)
			buf = append(buf, ",status_class="...)
			buf = append(buf, qClass...)
			buf = append(buf, ",le="...)
			buf = append(buf, boundQuoted...)
			buf = append(buf, "} "...)
			buf = strconv.AppendInt(buf, cumulative, 10)
			buf = append(buf, '\n')
		}
		buf = append(buf, "resembl_service_request_duration_seconds_bucket{path="...)
		buf = append(buf, qLabel...)
		buf = append(buf, ",status_class="...)
		buf = append(buf, qClass...)
		buf = append(buf, ",le="...)
		buf = append(buf, `"+Inf"`...)
		buf = append(buf, "} "...)
		// One counts lookup per series: the +Inf bucket and the count
		// line below name the same value, and hashing the key twice
		// more per series on every scrape was repeated work.
		count := m.counts[key]
		buf = strconv.AppendInt(buf, count, 10)
		buf = append(buf, '\n')
		buf = append(buf, "resembl_service_request_duration_seconds_sum{path="...)
		buf = append(buf, qLabel...)
		buf = append(buf, ",status_class="...)
		buf = append(buf, qClass...)
		buf = append(buf, "} "...)
		if nsTotal, ok := m.sumsNs[key]; ok {
			buf = appendDurationSeconds(buf, nsTotal)
		} else {
			buf = strconv.AppendFloat(buf, m.sums[key], 'f', 6, 64)
		}
		buf = append(buf, '\n')
		buf = append(buf, "resembl_service_request_duration_seconds_count{path="...)
		buf = append(buf, qLabel...)
		buf = append(buf, ",status_class="...)
		buf = append(buf, qClass...)
		buf = append(buf, "} "...)
		buf = strconv.AppendInt(buf, count, 10)
		buf = append(buf, '\n')
	}
	return string(buf)
}

// appendDurationSeconds appends ns nanoseconds as decimal seconds
// with exactly six fractional digits, computed in integers:
// whole = ns / 1e9, frac = ns % 1e9 zero-padded to six digits,
// rounded half-even past microseconds (the same 'f', 6 rendering
// the float sum uses, without binary rounding of the total).
// Callers guarantee ns >= 0 (recordSample refuses a negative ns
// alongside a negative float sample; render clamps uptime at zero
// for the Ms sibling). The clamp below keeps that guarantee at
// this boundary: Go's % and / truncate toward zero, so an
// unguarded negative ns digit-renders garbage (ns=-1999999999
// spelled garbage digits) instead of a duration.
func appendDurationSeconds(buf []byte, ns int64) []byte {
	if ns < 0 {
		ns = 0
	}
	whole := ns / 1_000_000_000
	subSecond := ns % 1_000_000_000
	fracMicros := subSecond / 1_000
	// Round the sub-microsecond remainder half-even into the last
	// kept digit, as the float lane's AppendFloat and the Python
	// mirror's f"{x:.6f}" do: truncating here rendered the same
	// total 1us low through this lane alone (1999999ns read
	// 0.001999 here and 0.002000 through the float lane).
	if rem := subSecond % 1_000; rem > 500 || (rem == 500 && fracMicros%2 == 1) {
		fracMicros++
		if fracMicros == 1_000_000 {
			fracMicros = 0
			whole++
		}
	}
	buf = strconv.AppendInt(buf, whole, 10)
	buf = append(buf, '.')
	var frac [6]byte
	v := fracMicros
	for i := 5; i >= 0; i-- {
		frac[i] = byte('0' + v%10)
		v /= 10
	}
	return append(buf, frac[:]...)
}

// appendDurationSecondsMs appends ns nanoseconds as decimal seconds
// with exactly three fractional digits, rounded half-even past
// whole milliseconds, integer-only. This replaces
// uptime.Seconds() float formatting, which rounded a max-duration
// uptime (9223372036854775807ns = 9223372036.854775807s) through
// float64 and could print a millisecond the integer value never
// had on large readings; rounding in integers keeps that bound
// exact while matching the Python mirror's round(..., 3).
func appendDurationSecondsMs(buf []byte, ns int64) []byte {
	if ns < 0 {
		ns = 0
	}
	whole := ns / 1_000_000_000
	subSecond := ns % 1_000_000_000
	fracMs := subSecond / 1_000_000
	if rem := subSecond % 1_000_000; rem > 500_000 || (rem == 500_000 && fracMs%2 == 1) {
		fracMs++
		if fracMs == 1_000 {
			fracMs = 0
			whole++
		}
	}
	buf = strconv.AppendInt(buf, whole, 10)
	buf = append(buf, '.')
	var frac [3]byte
	v := fracMs
	for i := 2; i >= 0; i-- {
		frac[i] = byte('0' + v%10)
		v /= 10
	}
	return append(buf, frac[:]...)
}

// appendQuoted appends s double-quoted exactly as fmt's %q verb spells
// a string. The label tables render quotes from are printable ASCII
// with no '"' or '\\', so they take the copy fast path; anything else
// (a future label, a non-printable) falls back to strconv.AppendQuote,
// which is %q's own spelling.
func appendQuoted(buf []byte, s string) []byte {
	for i := 0; i < len(s); i++ {
		if c := s[i]; c < 0x20 || c >= 0x7f || c == '"' || c == '\\' {
			return strconv.AppendQuote(buf, s)
		}
	}
	buf = append(buf, '"')
	buf = append(buf, s...)
	return append(buf, '"')
}

func New(authority Authorizer, engine Engine, resource string, concurrency int, timeout time.Duration) (*Service, error) {
	if authority == nil || engine == nil || resource == "" || concurrency < 1 || concurrency > 64 || timeout <= 0 {
		return nil, errors.New("invalid service configuration")
	}
	now := time.Now
	pinned := false
	if v, isPinned := os.LookupEnv("RESEMBL_NOW"); isPinned && strings.TrimSpace(v) != "" {
		if err := validateNow(v); err != nil {
			return nil, err
		}
		// Pin started to a fixed instant so uptime renders 0.000 under
		// RESEMBL_NOW, matching Python monotonic_now behaviour.
		now = m_started_fixed
		pinned = true
	}
	// Validate RESEMBL_SEED at startup (fail-fast): an unparseable seed
	// must not silently fall back to OS randomness, matching Python's
	// sample_rng ValueError contract. Base 10 only, like Python: a
	// leading-zero decimal is valid, hex/octal spellings are not.
	// Arbitrary magnitude, like Python int(): a 64-bit ParseInt would
	// refuse 9223372036854775808 and 10**26, both legal Python seeds.
	if seed := os.Getenv("RESEMBL_SEED"); strings.TrimSpace(seed) != "" {
		if _, err := parseSeed(strings.TrimSpace(seed)); err != nil {
			return nil, fmt.Errorf("RESEMBL_SEED=%q is not an integer", seed)
		}
	}
	// Map capacities match the fixed cardinalities record can touch
	// (5 labels x status classes / 5x4x9 buckets): pre-sized so the
	// first requests do not pay growth/rehash churn for a bounded set.
	return &Service{authority: authority, engine: engine, resource: resource, slots: make(chan struct{}, concurrency), timeout: timeout, metrics: &serviceMetrics{requests: make(map[[2]string]int64, 3200), buckets: make(map[[3]interface{}]int64, 180), sums: make(map[[2]string]float64, 20), sumsNs: make(map[[2]string]int64, 20), counts: make(map[[2]string]int64, 20), started: now(), now: now, pinned: pinned}}, nil
}

// SetCustody installs an owner-supplied durable capacity store before serving.
func (s *Service) SetCustody(c Custody) error {
	if c == nil {
		return errors.New("custody required")
	}
	s.custody.Store(&custodyHolder{custody: c})
	return nil
}

func (s *Service) getCustody() Custody {
	if h := s.custody.Load(); h != nil {
		return h.custody
	}
	return nil
}

// appendJSONString appends s as a JSON string with encoding/json's
// Marshal spelling (HTML escaping included): the printable-ASCII runs
// copy verbatim, other bytes take the escaped or UTF-8-decoded arm
// Marshal takes (\b \f \n \r \t, \" \\, < > & as \uXXXX, U+2028/U+2029
// as \u202X, an invalid byte as U+FFFD's EF BF BD). One buffer for the
// whole envelope instead of Marshal's slice plus the envelope copy:
// writeError measured 4 allocs for a fixed message before this.
func appendJSONString(dst []byte, s string) []byte {
	const hexd = "0123456789abcdef"
	dst = append(dst, '"')
	start := 0
	for i := 0; i < len(s); {
		c := s[i]
		if c < 0x80 {
			if c >= 0x20 && c != '"' && c != '\\' && c != '<' && c != '>' && c != '&' {
				i++
				continue
			}
			if start < i {
				dst = append(dst, s[start:i]...)
			}
			switch c {
			case '"', '\\':
				dst = append(dst, '\\', c)
			case '\n':
				dst = append(dst, '\\', 'n')
			case '\r':
				dst = append(dst, '\\', 'r')
			case '\t':
				dst = append(dst, '\\', 't')
			case '\b':
				dst = append(dst, '\\', 'b')
			case '\f':
				dst = append(dst, '\\', 'f')
			default:
				dst = append(dst, '\\', 'u', '0', '0', hexd[c>>4], hexd[c&0xF])
			}
			i++
			start = i
			continue
		}
		if start < i {
			dst = append(dst, s[start:i]...)
		}
		r, size := utf8.DecodeRuneInString(s[i:])
		if r == utf8.RuneError && size == 1 {
			dst = append(dst, 0xef, 0xbf, 0xbd)
			i++
		} else if r == '\u2028' || r == '\u2029' {
			dst = append(dst, '\\', 'u', '2', '0', '2', hexd[r&0xF])
			i += size
		} else {
			dst = append(dst, s[i:i+size]...)
			i += size
		}
		start = i
	}
	if start < len(s) {
		dst = append(dst, s[start:]...)
	}
	return append(dst, '"')
}

func writeError(w http.ResponseWriter, status int, message string, reqID string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	// Encode writes to w; a failure means the client is gone. Log it
	// rather than discarding silently, but the status is already sent.
	// Marshal the one-key envelope directly instead of allocating a map
	// and routing through Encoder's reflection path on every error answer;
	// appendJSONString is byte-identical to Marshal(message) here
	// (HTML escaping included), plus the trailing newline Encoder adds.
	buf := make([]byte, 0, len(message)+16)
	buf = append(buf, `{"error":`...)
	buf = appendJSONString(buf, message)
	buf = append(buf, '}', '\n')
	if _, err := w.Write(buf); err != nil {
		log.Printf("[%s] writeError failed: %s", reqID, safeLogPath(fmt.Sprint(err)))
	}
}

var (
	seedRNGMu sync.Mutex
	seedRNG   *rand.Rand
	// seedRaw is the raw RESEMBL_SEED value seedRNG was built from, so
	// newRequestID can skip re-parsing an unchanged value.
	seedRaw  string
	seedInit bool
)

// drainBufPool recycles the cleanup drain's copy buffer. io.Copy
// allocates a 32 KiB buffer per call even when the body is empty
// (every early answer, every bodyless GET); the pool pays that once.
var drainBufPool = sync.Pool{
	New: func() any {
		b := make([]byte, 32*1024)
		return &b
	},
}

// parseSeed parses a RESEMBL_SEED value the way Python's
// int(seed, 10) does and folds it to the int64 rand.NewSource takes:
// optional sign, ASCII digits with single underscores between digits
// (Python accepts "4_2"; underscores at either end or doubled are
// rejected, as are non-ASCII digits — Python int() accepts Unicode
// decimal digits, but a seed is operator config, not user text, and
// the byte gate mirrors isISO8601Instant's). Magnitude is unbounded
// (Python ints are): the value is reduced modulo 2**64 into a signed
// int64, so 9223372036854775808 and -9223372036854775809 both parse
// instead of overflowing a ParseInt(..., 64). Two seeds differing by
// 2**64 draw the same stream here while Python distinguishes them —
// acceptable: Go's RNG entry point is int64-seeded, and the contract
// is that a legal Python seed does not fail fast in Go.
func parseSeed(s string) (int64, error) {
	if s == "" {
		return 0, strconv.ErrSyntax
	}
	body := s
	neg := false
	if body[0] == '+' || body[0] == '-' {
		neg = body[0] == '-'
		body = body[1:]
	}
	if body == "" {
		return 0, strconv.ErrSyntax
	}
	// Python: underscores only single and between digits. The digit
	// loop below discharges that, the ASCII gate, and the fold in one
	// scan: it previously paid a separate isASCII pass plus a
	// strings.Contains(body, "__") pass before the fold pass.
	// A leading underscore rejects above; a doubled one rejects when
	// prevUnderscore is still set; a trailing one leaves it set at
	// loop end and rejects there. Non-ASCII bytes reject in the digit
	// test exactly as the isASCII gate rejected them (every byte
	// >= 0x80 is outside '0'..'9' and '_'), and "_" between digits
	// still folds identically.
	if body[0] == '_' {
		return 0, strconv.ErrSyntax
	}
	// Fold modulo 2**64 digit by digit: u=(u*10+d) mod 2**64 is exact
	// in uint64 wraparound, so an arbitrary-magnitude seed needs no
	// big.Int (which allocated per call) and no stripped-digits copy.
	// Negation is likewise modulo 2**64, matching the Euclidean fold
	// the big.Int version computed.
	var u uint64
	digits := 0
	prevUnderscore := false
	for i := 0; i < len(body); i++ {
		c := body[i]
		if c == '_' {
			if prevUnderscore {
				return 0, strconv.ErrSyntax
			}
			prevUnderscore = true
			continue
		}
		if c < '0' || c > '9' {
			return 0, strconv.ErrSyntax
		}
		prevUnderscore = false
		u = u*10 + uint64(c-'0')
		digits++
	}
	if digits == 0 || prevUnderscore {
		return 0, strconv.ErrSyntax
	}
	if neg {
		u = -u
	}
	return int64(u), nil
}

// m_started_fixed instant is built once: the pinned clock is read
// twice per request (started and capture), and a time.Date call per
// read rebuilt the same value from its fields every time.
var mStartedFixed = time.Date(2024, 6, 1, 12, 0, 0, 0, time.UTC)

func m_started_fixed() time.Time { return mStartedFixed }

// normalizeOffset validates the offset on candidate and rewrites it to
// the +HH:MM form Go's RFC3339 parser requires, returning the rewritten
// candidate and whether the offset was valid. A naive candidate (no
// trailing offset) is returned unchanged and valid; the caller falls
// back to naive layouts for it. Python's fromisoformat also accepts
// hour-only (+00), colon-less (+0000, +000000) and offset-with-seconds
// (+HH:MM:SS, +HHMMSS, with optional fractional offset) spellings,
// which Go's RFC3339 layout does not, so they are normalized here
// before parsing. Dropping offset seconds after range-checking them
// changes no observable behaviour except at the UTC year bounds,
// where one whole offset second flips the year (9999-12-31T23:59:59
// at -00:00:01 is year 10000 in UTC): isISO8601Instant therefore
// shifts the parsed instant by the dropped offset before its range
// check. Out-of-range offsets
// (hour > 23, minute > 59, second > 59) are rejected: Go's time.Parse
// accepts +24:00 and +23:60, which the Python parse_instant this
// mirrors rejects, so a pin would validate in one process and fail
// fast in the other. A fractional offset, when present, must be
// digits only after its '.'/',' separator (an empty or non-digit
// tail such as ".abc", ".5junk", or ".5.5" rejects, matching
// fromisoformat): truncating at the first dot without checking the
// tail accepted spellings Python refuses.
func normalizeOffset(candidate string) (string, bool) {
	sign := byte(0)
	offsetStart := -1
	for i := 11; i < len(candidate); i++ {
		if candidate[i] == '+' || candidate[i] == '-' {
			sign = candidate[i]
			offsetStart = i
			break
		}
	}
	if offsetStart < 0 {
		return candidate, true
	}
	offset := candidate[offsetStart+1:]
	digits := ""
	if strings.IndexByte(offset, ':') >= 0 {
		parts := strings.Split(offset, ":")
		if len(parts) < 2 || len(parts) > 3 {
			return candidate, false
		}
		for _, part := range parts {
			if part == "" {
				return candidate, false
			}
		}
		hourStr, minuteStr := parts[0], parts[1]
		// A fractional offset second is only valid on the three-part
		// HH:MM:SS spelling; a fraction on HH:MM (e.g. +00:00.5 is
		// two parts) reaches here with the dot inside minuteStr and
		// fails the length/digit gates below, matching fromisoformat.
		if len(hourStr) != 2 || len(minuteStr) != 2 {
			return candidate, false
		}
		digits = hourStr + minuteStr
		if len(parts) == 3 {
			secondStr := parts[2]
			if dot := fractionSep(secondStr); dot >= 0 {
				if !isFractionTail(secondStr[dot+1:]) {
					return candidate, false
				}
				secondStr = secondStr[:dot]
			}
			if len(secondStr) != 2 {
				return candidate, false
			}
			digits += secondStr
		}
	} else {
		rest := offset
		if dot := fractionSep(rest); dot >= 0 {
			if !isFractionTail(rest[dot+1:]) {
				return candidate, false
			}
			rest = rest[:dot]
			// Python accepts a fractional offset only on the
			// HHMMSS spelling (+000000.5), not on +00.5/+0000.5.
			if len(rest) != 6 {
				return candidate, false
			}
		}
		digits = rest
		switch len(digits) {
		case 2, 4, 6:
		default:
			return candidate, false
		}
	}
	for i := 0; i < len(digits); i++ {
		if digits[i] < '0' || digits[i] > '9' {
			return candidate, false
		}
	}
	hour := int(digits[0]-'0')*10 + int(digits[1]-'0')
	minute := 0
	if len(digits) >= 4 {
		minute = int(digits[2]-'0')*10 + int(digits[3]-'0')
	}
	second := 0
	if len(digits) == 6 {
		second = int(digits[4]-'0')*10 + int(digits[5]-'0')
	}
	if hour > 23 || minute > 59 || second > 59 {
		return candidate, false
	}
	if len(digits) == 2 {
		digits += "00"
	}
	return candidate[:offsetStart] + string(sign) + digits[:2] + ":" + digits[2:4], true
}

// droppedOffsetSeconds returns the signed offset duration
// normalizeOffset dropped from s's trailing offset, in nanoseconds,
// or 0 for an offset carrying no seconds (hour-only, HH:MM, HHMM)
// and for a naive candidate. Only the six-digit spellings carry
// seconds: +HH:MM:SS and +HHMMSS, each with an optional fractional
// part. Python truncates that fraction to microseconds
// (00.0000001s reads as a zero offset, 00.0000019s as 1us) and
// carries what remains into its UTC conversion, so the year-range
// check must shift by the surviving microseconds, not the whole
// seconds alone: at 0001-01-01T00:00:00 a +00:00:00.5 offset
// underflows to year 0000 and Python refuses it. The caller has
// already validated the offset (normalizeOffset's range gates), so
// the digits read here are ASCII and in range; a malformed tail
// reads as 0 and lets the parse below refuse the spelling as
// before. The fraction digits past the sixth are dropped before
// any arithmetic, so an arbitrarily long tail cannot overflow.
func droppedOffsetSeconds(s string) time.Duration {
	offsetStart := -1
	for i := 11; i < len(s); i++ {
		if s[i] == '+' || s[i] == '-' {
			offsetStart = i
			break
		}
	}
	if offsetStart < 11 {
		return 0
	}
	sign := int64(1)
	if s[offsetStart] == '-' {
		sign = -1
	}
	offset := s[offsetStart+1:]
	frac := ""
	if dot := fractionSep(offset); dot >= 0 {
		frac = offset[dot+1:]
		offset = offset[:dot]
	}
	var digits string
	switch parts := strings.Split(offset, ":"); len(parts) {
	case 3:
		if len(parts[2]) != 2 {
			return 0
		}
		digits = parts[2]
	case 1:
		if len(parts[0]) != 6 {
			return 0
		}
		digits = parts[0][4:6]
	default:
		return 0
	}
	var second int64
	for i := 0; i < len(digits); i++ {
		if digits[i] < '0' || digits[i] > '9' {
			return 0
		}
		second = second*10 + int64(digits[i]-'0')
	}
	if !isFractionTail(frac) && len(frac) > 0 {
		return 0
	}
	// Python keeps at most six fractional digits (microseconds) and
	// truncates the rest; a seventh digit past 1us of kept fraction
	// never moves the UTC year, so truncating here is exact for
	// the range check this feeds.
	if len(frac) > 6 {
		frac = frac[:6]
	}
	var micros int64
	for i := 0; i < len(frac); i++ {
		if frac[i] < '0' || frac[i] > '9' {
			return 0
		}
		micros = micros*10 + int64(frac[i]-'0')
	}
	for i := len(frac); i < 6; i++ {
		micros *= 10
	}
	return time.Duration(sign * (second*int64(time.Second) + micros*int64(time.Microsecond)))
}

// fractionSep returns the index of the first fractional-second
// separator (dot or comma) in s, or -1. Python fromisoformat accepts
// either spelling, so the offset fraction gate must name both.
func fractionSep(s string) int {
	dot := strings.IndexByte(s, '.')
	comma := strings.IndexByte(s, ',')
	switch {
	case dot < 0:
		return comma
	case comma < 0:
		return dot
	case dot < comma:
		return dot
	default:
		return comma
	}
}

// isFractionTail reports whether tail is a non-empty run of ASCII
// digits: the digits after a fractional separator. An empty tail
// (dot alone) or any non-digit (including a second separator)
// rejects, matching fromisoformat.
func isFractionTail(tail string) bool {
	if tail == "" {
		return false
	}
	for i := 0; i < len(tail); i++ {
		if tail[i] < '0' || tail[i] > '9' {
			return false
		}
	}
	return true
}

// commaFractionIndex returns the index of a comma fractional-second
// separator in the time part of s (position 19 onward is the offset,
// already normalized to +HH:MM without a fraction) when the tail
// after it, up to the offset sign or end of string, is a non-empty
// run of ASCII digits; otherwise -1. The time part is fixed-width
// HH:MM:SS at bytes 11..19, so a comma at byte 19 starts the
// fraction. Python accepts 12:00:00,5(+offset); Go does not.
func commaFractionIndex(s string) int {
	if len(s) <= 19 || s[19] != ',' {
		return -1
	}
	end := len(s)
	for i := 20; i < len(s); i++ {
		if s[i] == '+' || s[i] == '-' {
			end = i
			break
		}
	}
	if end == 20 {
		return -1
	}
	for i := 20; i < end; i++ {
		if s[i] < '0' || s[i] > '9' {
			return -1
		}
	}
	return 19
}

// isASCII reports whether s is all ASCII, so the byte-indexed shape gate in
// isISO8601Instant names the same characters Python's code-point gate
// names: either form rejects a non-ASCII digit or letter before any
// separator position is read.
func isASCII(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] >= 0x80 {
			return false
		}
	}
	return true
}

// asciiEqualFold reports whether s and want are equal folding ASCII
// A-Z onto a-z only: one fused scan replacing the isASCII gate plus
// strings.EqualFold it previously paired with at each call site. A
// byte >=0x80, a length mismatch, or a byte differing outside the
// A-Z fold rejects at the same position the gate+fold pair rejected
// it, and with the lower-case ASCII literals every caller passes
// ("bearer", "application/json") it equals
// isASCII(s) && strings.EqualFold(s, want) for every s: the gate
// refused every byte >=0x80, EqualFold's Unicode fold could only
// then match ASCII letters case-insensitively, and non-ASCII
// spellings that fold into ASCII (long s, Kelvin sign) fail the
// >=0x80 arm here exactly as they failed the gate there.
func asciiEqualFold(s, want string) bool {
	if len(s) != len(want) {
		return false
	}
	for i := 0; i < len(s); i++ {
		c, w := s[i], want[i]
		if c >= 0x80 {
			return false
		}
		if 'A' <= c && c <= 'Z' {
			c += 'a' - 'A'
		}
		if c != w {
			return false
		}
	}
	return true
}

// isISO8601Instant mirrors resembl.models.parse_instant: the extended
// YYYY-MM-DDTHH:MM:SS shape (T/t/space separator) with optional fractional
// seconds and offset, trailing Z/z treated as +00:00. Date-only and
// minute-precision forms are not instants and return false.
//
// The shape gate pins the digit positions to ASCII: an instant's fields are
// ASCII digits, never a Unicode spelling of one. Byte-indexing alone cannot
// say so — a multi-byte digit or letter in the first 19 bytes shifts every
// later offset, and a single-byte-position check that only looks at the
// separators lets e.g. "2024-0é-01T..." through the gate. Reject anything
// non-ASCII up front; the parse below would fail on it anyway, and agreeing
// with Python's code-point gate (which counts characters, not bytes) is the
// point of the mirror.
func isISO8601Instant(s string) bool {
	if !isASCII(s) {
		return false
	}
	if len(s) < 19 || s[4] != '-' || s[7] != '-' || (s[10] != 'T' && s[10] != 't' && s[10] != ' ') {
		return false
	}
	if s[13] != ':' || s[16] != ':' {
		return false
	}
	// Python datetime years run 0001..9999; Go time.Parse accepts
	// year 0000 (proleptic year zero), so a 0000 pin validated in Go
	// and failed in Python. Reject it here, where digits are already
	// gated ASCII by isASCII above.
	if s[0] == '0' && s[1] == '0' && s[2] == '0' && s[3] == '0' {
		return false
	}
	candidate := s
	if strings.HasSuffix(candidate, "z") || strings.HasSuffix(candidate, "Z") {
		candidate = candidate[:len(candidate)-1] + "+00:00"
	}
	if len(candidate) > 10 && candidate[10] == 't' {
		candidate = candidate[:10] + "T" + candidate[11:]
	}
	source := candidate
	// Go's RFC3339 requires a colon in the offset; Python's fromisoformat
	// accepts the colon-less (+0000) and hour-only (+00) spellings, so
	// normalize them to +00:00 before parsing to keep the two validators
	// in agreement on RESEMBL_NOW.
	candidate, valid := normalizeOffset(candidate)
	if !valid {
		return false
	}
	// normalizeOffset dropped any offset seconds, so the parse
	// below reads the offset short by that much: at a year bound
	// that flips the UTC year Python's astimezone(UTC) refuses
	// (9999-12-31T23:59:59-00:00:01, 0001-01-01T00:00:00+00:00:01).
	offsetSeconds := droppedOffsetSeconds(source)
	// -00:00 (in any spelling) is ISO 8601's "unknown local offset", not
	// UTC: Go's RFC3339 parse maps it to UTC, so accepting it would
	// fabricate a UTC instant the value never stated, while the Python
	// parse_instant this mirrors rejects it. Leave it not-an-instant.
	// The exact unknown-offset spellings are rejected on the source
	// (before normalization collapses offset-with-seconds onto -00:00):
	// Python rejects exactly -00:00 / -000000 / -00:00:00 but accepts
	// -00:00:00.123 as a known small offset, so a fractional offset
	// must not be rejected by the exact-spelling check.
	for _, suffix := range []string{"-00:00", "-0000", "-00", "-00:00:00", "-000000"} {
		if strings.HasSuffix(source, suffix) {
			return false
		}
	}
	// Go requires T separator for RFC3339; normalize space before parsing.
	// One candidate serves both parses: RFC3339Nano accepts the naive
	// "2006-01-02T15:04:05[.999999999]" shapes the two naive layouts
	// below named (a missing offset parses as UTC under RFC3339Nano
	// only when the layout carries one, so the naive candidates still
	// need their own parse -- but the fractional and whole-second
	// layouts are one RFC3339Nano parse, not two).
	rfcCandidate := candidate
	// Python fromisoformat accepts a comma fractional separator in
	// the time part (12:00:00,5); Go RFC3339Nano accepts only '.'.
	// Rewrite the time-part comma to a dot when its tail up to the
	// offset (or end) is digits only; a non-digit tail rejects via
	// the parse below falling through unchanged -- normalize it
	// away only for the digit-tailed spelling Python accepts.
	if comma := commaFractionIndex(rfcCandidate); comma >= 0 {
		rfcCandidate = rfcCandidate[:comma] + "." + rfcCandidate[comma+1:]
	}
	if len(rfcCandidate) > 10 && rfcCandidate[10] == ' ' {
		rfcCandidate = rfcCandidate[:10] + "T" + rfcCandidate[11:]
	}
	// Python's fromisoformat accepts hour 24 only as end-of-day:
	// 24:00:00 with an all-zero (or absent) fraction names the next
	// day's midnight, while 24:00:01, 24:01:00, 24:00:00.5 and hour 25
	// reject. Go's parser rejects every hour-24 spelling, so a pin
	// Python accepts failed fast here alone. Rewrite the one accepted
	// shape to next-day 00:00:00 (fraction digits kept: an all-zero
	// tail parses to the same midnight) and let the UTC year-range
	// check below refuse the 9999-12-31 spelling, whose next day is
	// year 10000 — Python's fromisoformat raises the same overflow.
	rfcCandidate = normalizeHour24(rfcCandidate)
	if parsed, err := time.Parse(time.RFC3339Nano, rfcCandidate); err == nil {
		return instantYearInRange(parsed.Add(-offsetSeconds))
	}
	// Naive (offset-less) candidates: RFC3339Nano without an offset
	// fails ("missing time zone offset"), so try the naive layouts.
	// RFC3339Nano's layout with the offset dropped accepts both the
	// fractional-seconds and whole-seconds spellings in one parse.
	if parsed, err := time.Parse("2006-01-02T15:04:05.999999999", rfcCandidate); err == nil {
		return instantYearInRange(parsed)
	}
	return false
}

// normalizeHour24 rewrites an end-of-day hour-24 candidate to the
// next day's hour 00 (see isISO8601Instant), leaving every other
// spelling untouched for the parser to accept or reject. The date
// fields must be ASCII digits — the shape gate pins separators only,
// so a non-digit date falls through to the parse rejection it got
// before. The fraction tail (after the '.' the comma rewrite above
// produced, up to the offset sign) must be empty or all zeros, which
// is Python's minute/second/microsecond-all-zero rule for hour 24.
func normalizeHour24(candidate string) string {
	if len(candidate) < 19 || candidate[10] != 'T' ||
		candidate[11] != '2' || candidate[12] != '4' ||
		candidate[14] != '0' || candidate[15] != '0' ||
		candidate[17] != '0' || candidate[18] != '0' {
		return candidate
	}
	for _, i := range []int{0, 1, 2, 3, 5, 6, 8, 9} {
		if candidate[i] < '0' || candidate[i] > '9' {
			return candidate
		}
	}
	if len(candidate) > 19 && candidate[19] == '.' {
		end := len(candidate)
		for i := 20; i < len(candidate); i++ {
			if candidate[i] == '+' || candidate[i] == '-' {
				end = i
				break
			}
		}
		if end == 20 {
			return candidate
		}
		for i := 20; i < end; i++ {
			if candidate[i] != '0' {
				return candidate
			}
		}
	}
	year := int(candidate[0]-'0')*1000 + int(candidate[1]-'0')*100 +
		int(candidate[2]-'0')*10 + int(candidate[3]-'0')
	month := int(candidate[5]-'0')*10 + int(candidate[6]-'0')
	day := int(candidate[8]-'0')*10 + int(candidate[9]-'0')
	next := time.Date(year, time.Month(month), day, 0, 0, 0, 0, time.UTC)
	if next.Year() != year || int(next.Month()) != month || next.Day() != day {
		// time.Date normalizes an impossible date (2024-02-30) into
		// March instead of refusing it; the parser below would then
		// accept the rewritten candidate Python rejects. Leave the
		// hour at 24 so both parsers refuse the spelling as written.
		return candidate
	}
	next = next.AddDate(0, 0, 1)
	if next.Year() > 9999 {
		// Leave the hour at 24: both parsers reject it (Go outright,
		// Python on the year-10000 overflow), so the verdict matches
		// without a five-digit year shifting every later position.
		return candidate
	}
	return next.Format("2006-01-02") + "T00:00:00" + candidate[19:]
}

// instantYearInRange reports whether parsed names an instant Python's
// datetime can hold once converted to UTC: parse_instant converts an
// aware value with astimezone(UTC), which raises OverflowError (→
// None) when the UTC year leaves 0001..9999 — e.g. 9999-12-31T23:59:59
// at -01:00 is already year 10000 in UTC, and 0001-01-01T00:00:00 at
// +01:00 is year 0000. Go's parser accepts both, so the range check
// must ride on the parsed value, not the spelled one. A naive parse
// lands in UTC already, so its year is the spelled year (0000 was
// refused by the shape gate above).
func instantYearInRange(parsed time.Time) bool {
	year := parsed.UTC().Year()
	return year >= 1 && year <= 9999
}

func validateNow(v string) error {
	if !isISO8601Instant(strings.TrimSpace(v)) {
		return fmt.Errorf("RESEMBL_NOW=%q is not an ISO 8601 instant", v)
	}
	return nil
}

func newRequestID() string {
	// The environment value is re-read on every request so a seed set
	// after New (or changed between tests) still takes effect, but the
	// trim+parse is memoised by the raw string: an unchanged
	// RESEMBL_SEED parses once instead of on every request. An invalid
	// value still panics per request, exactly as a fresh parse would.
	if seed := os.Getenv("RESEMBL_SEED"); strings.TrimSpace(seed) != "" {
		seedRNGMu.Lock()
		if !seedInit || seedRaw != seed {
			trimmed := strings.TrimSpace(seed)
			v, err := parseSeed(trimmed)
			if err != nil {
				seedRNGMu.Unlock()
				panic(fmt.Sprintf("RESEMBL_SEED=%q is not an integer: %v", seed, err))
			}
			seedRNG = rand.New(rand.NewSource(v))
			seedRaw = seed
			seedInit = true
		}
		r := seedRNG
		// Draw under the same lock acquisition: the source is not safe
		// for concurrent use, and the previous double-lock here existed
		// only to publish r. One 64-bit draw supplies all eight bytes;
		// the previous loop drew eight Intn calls for the same bytes.
		v := r.Uint64()
		seedRNGMu.Unlock()
		var b [8]byte
		for i := range b {
			b[i] = byte(v >> (8 * i))
		}
		return hex.EncodeToString(b[:])
	}
	// Stack array, not a heap slice: hex.EncodeToString copies
	// either way, and an 8-byte make allocated per request-id draw.
	var b [8]byte
	if _, err := crypto_rand.Read(b[:]); err != nil {
		return "-"
	}
	return hex.EncodeToString(b[:])
}

type statusRecorder struct {
	http.ResponseWriter
	status   int
	wroteHdr bool
}

func (s *statusRecorder) WriteHeader(code int) {
	if s.wroteHdr {
		return
	}
	s.wroteHdr = true
	s.status = code
	s.ResponseWriter.WriteHeader(code)
}

func (s *statusRecorder) Write(b []byte) (int, error) {
	if !s.wroteHdr {
		s.wroteHdr = true
		if s.status == 0 {
			s.status = http.StatusOK
		}
	}
	return s.ResponseWriter.Write(b)
}

// requestIDContextKey carries the correlation id ServeHTTP minted for a
// request, so the engine hop downstream can forward it unchanged.
type requestIDContextKey struct{}

// requestIDFromContext returns the correlation id ServeHTTP stored on
// ctx, or "" when none was. Engines that forward that id downstream
// (LocalEngine) read it here, so one id names a request at every hop.
func requestIDFromContext(ctx context.Context) string {
	if v, ok := ctx.Value(requestIDContextKey{}).(string); ok {
		return v
	}
	return ""
}

// clockSnapshot returns the metrics clock under mu, so a re-pin
// through setClock can never tear the two-word func value against
// a handler read. The func itself is invoked by the caller after
// Unlock: running caller-supplied code under mu could deadlock on
// re-entry and would stall every recording handler behind a slow
// clock, the same reason render resolves its clock before locking
// for the rest of its work.
func (m *serviceMetrics) clockSnapshot() func() time.Time {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.now
}

func (s *Service) now() time.Time {
	if s == nil {
		return time.Now()
	}
	if s.metrics != nil {
		if nowFn := s.metrics.clockSnapshot(); nowFn != nil {
			return nowFn()
		}
	}
	return time.Now()
}

// setClock re-pins the metrics clock under mu -- the same lock
// clockSnapshot reads it under, so the two-word func value is never
// torn against a reader. Tests that re-pin before the first request
// (latency_region) still write the field directly, before any
// handler goroutine can read it; production never re-pins after New.
func (m *serviceMetrics) setClock(now func() time.Time) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.now = now
}

// requestIDContext carries one request id for engine hops. ServeHTTP wraps
// only /v1/find* paths that dispatch to an engine; healthz, metrics, 404
// and other early answers never read it back (LocalEngine is the sole
// reader, reached through engine.Find/FindBatch), so they pay no
// context.WithValue or Request.WithContext clone.
type requestIDContext struct {
	context.Context
	id string
}

func (c *requestIDContext) Value(key any) any {
	if _, ok := key.(requestIDContextKey); ok {
		return c.id
	}
	return c.Context.Value(key)
}

// statusRecorderPool recycles the per-request status recorder. The recorder
// never escapes a ServeHTTP call: engines receive only ctx, never w.
var statusRecorderPool = sync.Pool{
	New: func() any { return &statusRecorder{} },
}

// trimSpaceASCII trims ASCII space/tab/LF/CR only. net/http already strips
// leading OWS from header values, and trailing OWS is ASCII, so this covers
// every header the transport delivers. A raw Unicode space survives here
// where strings.TrimSpace would strip it; safeLogPathClean does not reject
// it (not a control rune), so adoption differs only for such a value.
func trimSpaceASCII(s string) string {
	start := 0
	for start < len(s) && (s[start] == ' ' || s[start] == '\t' || s[start] == '\n' || s[start] == '\r') {
		start++
	}
	end := len(s)
	for end > start && (s[end-1] == ' ' || s[end-1] == '\t' || s[end-1] == '\n' || s[end-1] == '\r') {
		end--
	}
	return s[start:end]
}

func (s *Service) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if s == nil {
		// A nil handler has no authority to fail closed with: answer
		// 503 through the one error envelope instead of panicking on
		// the first field read (or, worse, serving unauthenticated).
		writeError(w, http.StatusServiceUnavailable, "service unavailable", "-")
		return
	}
	// Snapshot the construction-time collaborators once per request:
	// they are immutable after New, and every dispatch below must name
	// the same authority/engine pair this request was admitted under
	// rather than re-reading the fields at each hop.
	authority, engine, resource := s.authority, s.engine, s.resource
	// Adopt the caller's correlation id the same way the Python engine
	// does (_correlation_id in resembl/server.py): one id then names the
	// request in the Go service's logs, in the engine's logs, and on the
	// response the client gets back, so an operator holding a client
	// report can search every hop for it. The header is request-controlled,
	// so only a bounded, printable id is adopted; anything else (too long,
	// or carrying a control char that could forge a log line) falls back
	// to the server-minted id. Mint only on that fallback: an adopted id
	// discarded the minted one unread, so minting unconditionally paid a
	// crypto/rand draw (and, when seeded, stole one value from the
	// replayable stream) on every proxy-forwarded request for nothing.
	// The fallback still mints after the adoption check, before any use
	// below, so the seeded stream's per-request draw order is unchanged
	// for requests without a usable supplied id.
	reqID := ""
	if supplied := trimSpaceASCII(r.Header.Get("X-Request-Id")); supplied != "" && len(supplied) <= 64 && safeLogPathClean(supplied) {
		reqID = supplied
	} else {
		reqID = newRequestID()
	}
	started := s.now()
	// The request id reaches the engine hop via ctx (see requestIDContext);
	// it is installed on the /v1/find* dispatch path below, not here, so
	// healthz/metrics/unknown-path answers pay no context wrapper.
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Request-Id", reqID)
	rec := statusRecorderPool.Get().(*statusRecorder)
	rec.ResponseWriter = w
	rec.status = 0
	rec.wroteHdr = false
	defer func() {
		rec.ResponseWriter = nil
		rec.status = 0
		rec.wroteHdr = false
		statusRecorderPool.Put(rec)
	}()
	// Elapsed/status are captured by the defer registered after the
	// body-drain defer below, so LIFO unwinding captures them at
	// handler return — before the drain runs — and the record defer
	// here (registered first, run last) reports that captured figure.
	// Reading the clock here instead would charge the drain (bounded
	// cleanup of up to 8 MiB the handler left unread, not this
	// request's work) to this request's latency.
	var capturedElapsed time.Duration
	var capturedStatus int
	captured := false
	defer func() {
		status := rec.status
		if status == 0 {
			status = http.StatusOK
		}
		// Captured stands whenever the handler returned (the capture
		// defer runs first on unwinding); only a panic before it was
		// registered reaches here uncaptured. Reading the clock
		// unconditionally first burned a clock read whose value was
		// then always discarded under captured.
		elapsed := capturedElapsed
		if !captured {
			elapsed = s.now().Sub(started)
		} else {
			status = capturedStatus
		}
		if s.metrics != nil {
			s.metrics.recordDuration(r.URL.Path, status, elapsed)
		}
		if status >= 500 {
			s.logf("[%s] %s %s -> %d in %v", reqID, safeLogPath(r.Method), safeLogPath(r.URL.Path), status, elapsed)
		} else if elapsed >= time.Second {
			s.logf("[%s] slow %s %s -> %d in %v", reqID, safeLogPath(r.Method), safeLogPath(r.URL.Path), status, elapsed)
		}
	}()
	w = rec
	// Early answers can leave the body unread. Handler-owned bounded cleanup
	// also covers direct calls outside net/http.Server and every exit path,
	// including panic.
	defer func() {
		if r.Body != nil && r.Body != http.NoBody {
			// Bound the cleanup drain like the engine hop does (1 MiB):
			// past that the connection is not worth reusing, and reading
			// up to the 8 MiB request cap off a stalled or hostile body
			// only delays the handler goroutine the response already
			// committed past. net/http reclaims the rest on Close.
			// http.NoBody (bodyless GET/HEAD from NewRequest) reads EOF
			// at once; copying it still allocates io.Copy's 32 KiB
			// buffer per request for zero bytes. CopyBuffer with a
			// pooled buffer pays that allocation once, not per request.
			bufp := drainBufPool.Get().(*[]byte)
			_, _ = io.CopyBuffer(io.Discard, io.LimitReader(r.Body, 1<<20), *bufp)
			drainBufPool.Put(bufp)
			_ = r.Body.Close()
		}
	}()
	// Capture defer: registered last, so it runs first on unwinding,
	// ahead of the drain above and ahead of the record defer.
	defer func() {
		capturedStatus = rec.status
		if capturedStatus == 0 {
			capturedStatus = http.StatusOK
		}
		capturedElapsed = s.now().Sub(started)
		captured = true
	}()
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("X-Frame-Options", "DENY")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
	w.Header().Set("Referrer-Policy", "no-referrer")
	w.Header().Set("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
	w.Header().Set("Cross-Origin-Resource-Policy", "same-origin")
	if r.URL.Path == "/healthz" {
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", "GET")
			writeError(w, http.StatusMethodNotAllowed, "method not allowed", reqID)
			return
		}
		w.WriteHeader(http.StatusNoContent)
		return
	}
	if r.URL.Path == "/metrics" {
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", "GET")
			writeError(w, http.StatusMethodNotAllowed, "method not allowed", reqID)
			return
		}
		// Metrics expose request counts, latency and error rates for the
		// corpus service; they are not liveness. Require the same query
		// authorization as /v1/find so an unauthenticated caller cannot
		// read operational data from a token-protected deployment.
		// /healthz stays unauthenticated for orchestrator probes.
		metricsCtx, metricsCancel := context.WithTimeout(r.Context(), s.timeout)
		defer metricsCancel()
		if authority == nil {
			s.logf("[%s] authority unavailable: no authority configured", reqID)
			writeError(w, http.StatusServiceUnavailable, "authority unavailable", reqID)
			return
		}
		allowed, err := authority.Allow(metricsCtx, r.Header.Get("Authorization"), resource, "query")
		if err != nil {
			s.logf("[%s] authority unavailable: %s", reqID, safeLogPath(fmt.Sprint(err)))
			writeError(w, http.StatusServiceUnavailable, "authority unavailable", reqID)
			return
		}
		if !allowed {
			s.logf("[%s] %s %s forbidden", reqID, safeLogPath(r.Method), safeLogPath(r.URL.Path))
			writeError(w, http.StatusForbidden, "forbidden", reqID)
			return
		}
		w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		if s.metrics != nil {
			_, _ = io.WriteString(w, s.metrics.render())
		} else {
			_, _ = w.Write([]byte("resembl_service_up 1\n"))
		}
		return
	}
	if r.URL.Path != "/v1/find" && r.URL.Path != "/v1/find-batch" {
		// Fast path via safeLogPath: a clean path (the overwhelming case)
		// returns without the strings.Map allocation the unconditional
		// Map paid per 404. safeLogPath also strips 0x7f..0x9f and
		// U+2028/2029, which the old <0x20/0x7f-only Map kept; those runes
		// cannot appear in a parsed URL path's decoded form from a real
		// client without being control characters, and dropping them
		// from an error echo changes no routing behaviour.
		safe := safeLogPath(r.URL.Path)
		if safe == "" {
			safe = r.URL.Path
		}
		writeError(w, http.StatusNotFound, "unknown path: "+safe, reqID)
		return
	}
	if r.Method != http.MethodPost {
		w.Header().Set("Allow", "POST")
		writeError(w, http.StatusMethodNotAllowed, "method not allowed", reqID)
		return
	}
	if ct := r.Header.Get("Content-Type"); ct != "" {
		mediaEnd := len(ct)
		if sep := strings.IndexByte(ct, ';'); sep >= 0 {
			mediaEnd = sep
		}
		media := trimSpaceASCII(ct[:mediaEnd])
		// ASCII-only fold: EqualFold is the Unicode simple fold, so a
		// non-ASCII spelling that folds into ASCII (long s U+017F -> s,
		// Kelvin sign U+212A -> k) would pass as "application/json" here
		// while the Python engine's casefold comparison admits the same
		// spellings for a different reason — both must fold protocol
		// tokens ASCII a-z only, like log_level_get does. asciiEqualFold
		// discharges the isASCII gate and the fold in one scan.
		if !asciiEqualFold(media, "application/json") {
			writeError(w, http.StatusUnsupportedMediaType, "content type must be application/json", reqID)
			return
		}
	}
	// Install the request id for the engine hop only now, on the find*
	// dispatch path past admission: LocalEngine forwards it as
	// X-Request-Id, so one id names a request at every hop. Earlier
	// answers (healthz/metrics/404/405/415, and the authority refusals
	// below, which dispatch nothing) never install it.
	ctx, cancel := context.WithTimeout(&requestIDContext{Context: r.Context(), id: reqID}, s.timeout)
	defer cancel()
	if authority == nil {
		s.logf("[%s] authority unavailable: no authority configured", reqID)
		writeError(w, http.StatusServiceUnavailable, "authority unavailable", reqID)
		return
	}
	allowed, err := authority.Allow(ctx, r.Header.Get("Authorization"), resource, "query")
	if err != nil {
		s.logf("[%s] authority unavailable: %s", reqID, safeLogPath(fmt.Sprint(err)))
		writeError(w, http.StatusServiceUnavailable, "authority unavailable", reqID)
		return
	}
	if !allowed {
		s.logf("[%s] %s %s forbidden", reqID, safeLogPath(r.Method), safeLogPath(r.URL.Path))
		writeError(w, http.StatusForbidden, "forbidden", reqID)
		return
	}
	custody := s.getCustody()
	if custody == nil {
		s.logf("[%s] custody unavailable", reqID)
		writeError(w, http.StatusServiceUnavailable, "custody unavailable", reqID)
		return
	}
	dispatched, completed := false, false
	// slotUncertain is captured at engine return, not re-decided from
	// ctx.Err() when the defers unwind: cancellation landing between a
	// definite engine answer and the error write must not quarantine a
	// slot whose compute is known to have stopped, or every such
	// disconnect permanently leaks one concurrency slot (with capacity
	// 1, the service then 429s forever). Only an engine call that
	// returned while the context was already cancelled is uncertain:
	// its work may still be running downstream.
	slotUncertain := false
	select {
	case s.slots <- struct{}{}:
		defer func() {
			// A completed response proves compute stopped even after cancellation.
			if completed || !dispatched || !slotUncertain {
				<-s.slots
			}
		}()
	default:
		if s.metrics != nil {
			s.metrics.recordBusy()
		}
		// Overload is a transient-capacity signal, not a dead service, so
		// answer 429 and tell the caller when to retry instead of the
		// 503 the unavailable-engine paths use; nothing was dispatched
		// for this request, so a retry against a later slot is safe.
		s.logf("[%s] busy: concurrency slots exhausted", reqID)
		w.Header().Set("Retry-After", "1")
		writeError(w, http.StatusTooManyRequests, "busy", reqID)
		return
	}
	raw, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 8<<20))
	if err != nil {
		if ctx.Err() != nil {
			s.logf("[%s] request timed out", reqID)
			writeError(w, http.StatusServiceUnavailable, "request timed out", reqID)
			return
		}
		var maxBytesErr *http.MaxBytesError
		if errors.Is(err, http.ErrBodyReadAfterClose) || errors.As(err, &maxBytesErr) {
			writeError(w, http.StatusRequestEntityTooLarge, "request too large", reqID)
			return
		}
		writeError(w, http.StatusBadRequest, "request body unreadable", reqID)
		return
	}
	var body map[string]json.RawMessage
	if !utf8.Valid(raw) || json.Unmarshal(raw, &body) != nil || body == nil {
		writeError(w, http.StatusBadRequest, "bad request body", reqID)
		return
	}
	var result json.RawMessage
	var release func() error
	if custody != nil {
		release, err = custody.Claim()
		if err != nil {
			s.logf("[%s] capacity unavailable: %s", reqID, safeLogPath(fmt.Sprint(err)))
			writeError(w, http.StatusServiceUnavailable, "capacity unavailable", reqID)
			return
		}
	}
	defer func() {
		if (completed || !dispatched) && release != nil {
			// Error paths only: the success path releases inline below so
			// its failure still changes the status. Here the response is
			// already decided; a failed release is logged, not swallowed.
			if err := release(); err != nil {
				s.logf("[%s] capacity release failed: %s", reqID, safeLogPath(fmt.Sprint(err)))
			}
		}
	}()
	if r.URL.Path == "/v1/find" {
		// A nil engine (zero-value Service, or New's nil guard bypassed)
		// must fail closed as unavailable here, before custody is
		// claimed for work that can never dispatch. The claim above
		// already ran; the defer releases it because dispatched stays
		// false, so no capacity leaks on this path.
		if engine == nil {
			s.logf("[%s] engine unavailable: no engine configured", reqID)
			writeError(w, http.StatusServiceUnavailable, "engine unavailable", reqID)
			return
		}
		var query string
		rawQuery, present := body["query"]
		if !present {
			writeError(w, http.StatusBadRequest, "bad request: 'query' is required", reqID)
			return
		}
		// A JSON null unmarshals into a Go string as "" without error,
		// which would answer "must not be empty" instead of the Python
		// server's "query must be a string" for the same body. Compare
		// the raw bytes directly: string(rawQuery) copied the value on
		// every /v1/find.
		if len(rawQuery) == 4 && rawQuery[0] == 'n' && rawQuery[1] == 'u' && rawQuery[2] == 'l' && rawQuery[3] == 'l' {
			writeError(w, http.StatusBadRequest, "bad request: query must be a string", reqID)
			return
		}
		if json.Unmarshal(rawQuery, &query) != nil {
			writeError(w, http.StatusBadRequest, "bad request: query must be a string", reqID)
			return
		}
		if strings.TrimSpace(query) == "" {
			writeError(w, http.StatusBadRequest, "bad request: query must not be empty", reqID)
			return
		}
		dispatched = true
		result, err = engine.Find(ctx, raw)
	} else {
		batch, ok := engine.(BatchEngine)
		if !ok {
			writeError(w, http.StatusNotImplemented, "batch unavailable", reqID)
			return
		}
		rawQueries, present := body["queries"]
		if !present {
			writeError(w, http.StatusBadRequest, "bad request: 'queries' is required", reqID)
			return
		}
		// Stream-count entries before materializing a slice: an
		// 8 MiB body can carry ~1M tiny entries, and unmarshalling
		// them all only to reject len > 1000 allocated and retained
		// that whole slice per rejected request. Decoding element
		// by element stops at 1001; accepted sizes (<= 1000) pay
		// the same per-element copies the slice unmarshalling paid,
		// once. body["queries"] comes from an already-validated
		// document, so a decode failure here is the non-list case.
		dec := json.NewDecoder(bytes.NewReader(rawQueries))
		if tok, derr := dec.Token(); derr != nil || tok != json.Delim('[') {
			writeError(w, http.StatusBadRequest, "bad request: queries must be a list", reqID)
			return
		}
		for count := 0; dec.More(); count++ {
			if count == 1000 {
				writeError(w, http.StatusBadRequest, "queries must hold at most 1000 entries", reqID)
				return
			}
			var elem json.RawMessage
			if derr := dec.Decode(&elem); derr != nil {
				writeError(w, http.StatusBadRequest, "bad request: queries must be a list", reqID)
				return
			}
		}
		dispatched = true
		result, err = batch.FindBatch(ctx, raw)
	}
	if err != nil {
		// Capture the quarantine verdict now, while the engine outcome
		// is in hand; the slot defer below must not re-read ctx.Err()
		// after the error write, where a racing disconnect would flip
		// a definite answer into a permanent leak.
		slotUncertain = ctx.Err() != nil
		var engErr *EngineError
		if errors.As(err, &engErr) {
			// A definite engine answer (any status) releases the slot:
			// compute stopped, whatever the context now reads. The
			// custody claim is governed separately by completed.
			slotUncertain = false
			// Definite refusals: the warm engine answers 400 and 413 only for
			// validation failures, and 409 only for /find-pinned's index
			// identity mismatch, before any query runs.
			completed = engErr.Status == http.StatusBadRequest ||
				engErr.Status == http.StatusConflict ||
				engErr.Status == http.StatusRequestEntityTooLarge
			if engErr.Status >= 400 && engErr.Status < 500 {
				// A client-caused rejection from the warm engine (bad
				// parameter, index mismatch) is the caller's 4xx,
				// relayed with its envelope text instead of a 503
				// that claims the engine is down.
				msg := engErr.Message
				if msg == "" {
					msg = "engine rejected request"
				}
				s.logf("[%s] engine rejected request: status=%d", reqID, engErr.Status)
				writeError(w, engErr.Status, msg, reqID)
				return
			}
			s.logf("[%s] engine unavailable: %s", reqID, safeLogPath(fmt.Sprint(err)))
			writeError(w, http.StatusServiceUnavailable, "engine unavailable", reqID)
			return
		}
		s.logf("[%s] engine unavailable: %s", reqID, safeLogPath(fmt.Sprint(err)))
		writeError(w, http.StatusServiceUnavailable, "engine unavailable", reqID)
		return
	}
	completed = true
	if !utf8.Valid(result) || !json.Valid(result) {
		s.logf("[%s] invalid engine response", reqID)
		writeError(w, http.StatusBadGateway, "invalid engine response", reqID)
		return
	}
	// Release now, while the status can still be changed: a failed release
	// leaves durable capacity unaccounted, so the answer must say so.
	if release != nil {
		err := release()
		release = nil
		if err != nil {
			s.logf("[%s] capacity release failed: %s", reqID, safeLogPath(fmt.Sprint(err)))
			writeError(w, http.StatusServiceUnavailable, "capacity release failed", reqID)
			return
		}
	}
	w.Header().Set("Content-Type", "application/json")
	if _, err := w.Write(result); err != nil {
		s.logf("[%s] response write failed: %s", reqID, safeLogPath(fmt.Sprint(err)))
		// Response may be truncated on the wire; the claim is already
		// released, so the client must retry against fresh capacity.
		// Headers/status are already committed by the partial write;
		// a second WriteHeader would be a superfluous log line, not a
		// recoverable status change. The error is logged above.
		return
	}
}
