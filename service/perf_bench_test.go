package service

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"runtime"
	"runtime/debug"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/maci0/resembl/service/internal/buildinfo"
)

// benchEngine counts Find calls so a bench can prove, after its timed
// loop, that every iteration reached the engine: a handler change that
// answered 200 without dispatching would otherwise time a shorter path
// and read as a speed-up. One atomic add per call is the measurement's
// planted-fault proof, charged inside the loop like the stub it replaces.
type benchEngine struct{ calls atomic.Int64 }

func (e *benchEngine) Find(_ context.Context, _ json.RawMessage) (json.RawMessage, error) {
	e.calls.Add(1)
	return json.RawMessage(`{"matches":[]}`), nil
}

func benchSvc(b *testing.B) (*Service, *benchEngine) {
	b.Helper()
	// Pin the environment branches the handler reads. newRequestID
	// draws from a seeded RNG when RESEMBL_SEED is set and from
	// crypto/rand otherwise, and New pins Service.now when
	// RESEMBL_NOW is set: an inherited pin from the shell running
	// `go test -bench` would time a different branch under the same
	// bench name, so two figures would compare different work.
	// Clearing them (restored after the bench) times the production
	// defaults every run, whichever shell launched it.
	if v, present := os.LookupEnv("RESEMBL_SEED"); present && strings.TrimSpace(v) != "" {
		b.Logf("RESEMBL_SEED inherited; clearing for benchSvc benches (restored after); timed branch is unseeded")
	}
	b.Setenv("RESEMBL_SEED", "")
	b.Setenv("RESEMBL_NOW", "")
	benchMode(b)
	eng := &benchEngine{}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), eng, "index", 8, time.Second)
	if err != nil {
		b.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		b.Fatal(err)
	}
	return s, eng
}

// benchMode names the build mode and the environment branches a figure
// was timed in. buildinfo.String carries the shipped-mode verdict (and
// "timings are not comparable" for a race/-cover/unoptimized or
// widened-ISA build), which `go test -bench` otherwise drops: a -race
// binary reports BenchmarkServeFind under the same name at several
// times the ns/op, indistinguishable from a shipped-mode regression.
func benchMode(b *testing.B) {
	b.Helper()
	seedBranch := "unseeded (RESEMBL_SEED unset/empty)"
	if strings.TrimSpace(os.Getenv("RESEMBL_SEED")) != "" {
		seedBranch = "seeded (RESEMBL_SEED set)"
	}
	nowBranch := "live clock (RESEMBL_NOW unset/empty)"
	if strings.TrimSpace(os.Getenv("RESEMBL_NOW")) != "" {
		nowBranch = "pinned clock (RESEMBL_NOW set)"
	}
	b.Logf("resembl bench: service; %s; RESEMBL_SEED %s; RESEMBL_NOW %s",
		buildinfo.String(), seedBranch, nowBranch)
}

// benchLevel names the instruction-set level this benchmark binary was
// built for, beside the shipped level (GOAMD64=v1 / GOARM64=v8.0, the
// Go defaults the Makefile/Dockerfile builds record). A figure without
// a level reads as the shipped level's; a GOEXPERIMENT=simd or wider
// level build times different code.
func benchLevel() string {
	level := map[string]string{"amd64": "GOAMD64", "arm64": "GOARM64"}[runtime.GOARCH]
	if level == "" {
		// An arch with no named shipped level (s390x/loong64/wasm
		// record no level key at all) must not read as shipped:
		// buildinfo can claim the shipped mode while naming no
		// level, so say plainly that this figure decides nothing.
		// Mirrors tests/test_bench.py's unavailable-level fallback.
		return "arch " + runtime.GOARCH + " (no shipped level named; decides nothing); " + buildinfo.String()
	}
	ship := "v1"
	if level == "GOARM64" {
		ship = "v8.0"
	}
	got := benchLevelValue(level, benchBuildSettings())
	return level + "=" + got + " (shipped " + level + "=" + ship + "); " + buildinfo.String()
}

// TestBenchLevelNamesTheShippedLevel pins the instruction-set
// naming rule: a benchmark figure must name the level it was built
// for beside the shipped level, or a widened build reads as the
// shipped one's. benchLevel is the only naming path; these pins
// fail if it stops naming either the shipped level
// (GOAMD64=v1 / GOARM64=v8.0) or if a benchmark body keeps a figure
// unnamed by dropping its benchSvcLog / benchMode call.
func TestBenchLevelNamesTheShippedLevel(t *testing.T) {
	got := benchLevel()
	if got == "" {
		t.Fatal("benchLevel() empty: benchmark figures would be unnamed")
	}
	switch runtime.GOARCH {
	case "amd64":
		if !strings.Contains(got, "GOAMD64=") || !strings.Contains(got, "(shipped GOAMD64=v1)") {
			t.Fatalf("benchLevel must name GOAMD64 beside shipped v1: %q", got)
		}
	case "arm64":
		if !strings.Contains(got, "GOARM64=") || !strings.Contains(got, "(shipped GOARM64=v8.0)") {
			t.Fatalf("benchLevel must name GOARM64 beside shipped v8.0: %q", got)
		}
	default:
		if !strings.Contains(got, runtime.GOARCH) || !strings.Contains(got, "decides nothing") {
			t.Fatalf("benchLevel on an unmapped arch must name its arch %q and state it decides nothing: %q", runtime.GOARCH, got)
		}
	}
	// Scan every _test.go file in the package, not only this one: a
	// benchmark added to a sibling test file must carry the same
	// level-naming verdict, or it times an unnamed level while the
	// figures spoken for the shipped level stand beside it.
	entries, err := os.ReadDir(".")
	if err != nil {
		t.Fatal(err)
	}
	// One pass over each _test.go at a time rather than concatenating
	// the whole package into one string first: the check only needs
	// "func Benchmark" bodies, so holding every test file in memory
	// (plus the Builder's copy and the Split's slice of substrings
	// sharing it) was pure retained allocation for a per-file scan.
	// SawBenchmark carries the vacuity guard the whole-src Contains
	// gave: a package with no Benchmark at all still fails here.
	benchSep := []byte("\nfunc Benchmark")
	nextFuncSep := []byte("\nfunc ")
	parenSep := []byte("(")
	// Only a call that actually emits benchLevel()'s ISA naming
	// counts: benchMode( alone credits a benchmark whose figure
	// never names its level (buildinfo.String names mode, never
	// GOAMD64/GOARM64 on the shipped lane), so a benchMode-only
	// benchmark passed this test while its figure read as a
	// known level it never named. benchSvcLog( emits the level;
	// benchLevel() emits it directly.
	lvlCall := []byte("benchLevel()")
	svcLogCall := []byte("benchSvcLog(")
	// A benchmark body must also sink its result or count its work:
	// a loop whose call returns into nothing lets the compiler delete
	// it as dead code and times an empty loop under the bench name.
	// benchSinkBytes contains benchSink, so the byte sink credits too.
	sinkCall := []byte("benchSink")
	engCall := []byte("eng.calls")
	hitsCall := []byte("hits.Load")
	snapshotCall := []byte("snapshot(")
	sawBenchmark := false
	for _, entry := range entries {
		if entry.IsDir() || !strings.HasSuffix(entry.Name(), "_test.go") {
			continue
		}
		raw, readErr := os.ReadFile(entry.Name())
		if readErr != nil {
			t.Fatal(readErr)
		}
		// bytes.Index scan over raw directly instead of bytes.Split:
		// Split allocated a [][]byte slice (one header per chunk)
		// for every scanned file in the package sweep, including
		// files with no Benchmark at all, just to walk the chunks.
		// The Index loop allocates nothing and visits the same
		// chunks in the same order; name is materialised as a string
		// only for the (rare) Errorf.
		for rest := raw; ; {
			idx := bytes.Index(rest, benchSep)
			if idx < 0 {
				break
			}
			// Each hit is one Benchmark body, exactly as the old
			// bodies[1:] loop read the concatenated package source:
			// the chunk before the first separator is skipped by
			// starting the walk at the first hit.
			body := rest[idx+len(benchSep):]
			rest = body
			sawBenchmark = true
			end := bytes.Index(body, parenSep)
			nameBytes := body
			if end >= 0 {
				nameBytes = body[:end]
			}
			// Bound the chunk to this benchmark's own body: a split
			// chunk runs to the end of the file, so a naming call in a
			// later benchmark (or a helper defined after an unnamed
			// one) credited every earlier benchmark with naming its
			// level -- an unnamed benchmark then passed this test
			// while its figure read as the shipped level's. Cut at
			// the next top-level func: the next "\nfunc " (a benchmark
			// or any later declaration) ends this body. Nested func
			// literals are "func(" without a leading newline, so
			// they stay inside the body.
			if next := bytes.Index(body, nextFuncSep); next >= 0 {
				body = body[:next]
			}
			if !bytes.Contains(body, lvlCall) &&
				!bytes.Contains(body, svcLogCall) {
				t.Errorf("Benchmark%s never names its ISA level (no benchLevel/benchSvcLog)", string(nameBytes))
			}
			if !bytes.Contains(body, sinkCall) &&
				!bytes.Contains(body, engCall) &&
				!bytes.Contains(body, hitsCall) &&
				!bytes.Contains(body, snapshotCall) {
				t.Errorf("Benchmark%s has no result sink or work counter (no benchSink/eng.calls/hits.Load/snapshot): compiler may delete the timed call", string(nameBytes))
			}
		}
	}
	if !sawBenchmark {
		t.Fatal("no Benchmark found; level-naming coverage is vacuous")
	}
}

func benchSvcLog(b *testing.B) (*Service, *benchEngine) {
	b.Helper()
	b.Log("bench level: " + benchLevel())
	return benchSvc(b)
}

func BenchmarkServeFind(b *testing.B) {
	s, eng := benchSvcLog(b)
	body := `{"query":"ret"}`
	wantBody := []byte(`{"matches":[]}`)
	b.ReportAllocs()
	// One-time setup (benchSvcLog built the Service) sits before the
	// timer reset: without it the build cost lands in the first
	// calibration run, so a short bound reports mostly setup against
	// the same handler at a longer bound -- the figure moves with
	// the requested benchtime, not the code. MetricsRender and
	// FindPinnedSingle already reset after their setup; this bench
	// was the odd one out.
	b.ResetTimer()
	var w *httptest.ResponseRecorder
	for i := 0; i < b.N; i++ {
		req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer x")
		w = httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != 200 {
			b.Fatalf("status %d", w.Code)
		}
		// Every iteration, not only the last: a handler answering 200
		// with a substituted body on earlier iterations (and the right
		// body on the last) would otherwise time a shorter path and
		// read as a speed-up under a post-loop check of w alone.
		// Bytes, not Body.String(): the proof stays per-iteration and
		// byte-exact, but String() copied the whole body into a fresh
		// allocation inside the timed loop, charging the harness's
		// copy to the handler figure on every iteration.
		if got := w.Body.Bytes(); !bytes.Equal(got, wantBody) {
			b.Fatalf("iteration %d response body %q, want the engine result", i, got)
		}
	}
	// The timed loop must have reached the engine once per iteration:
	// a 200 answered without a dispatch times a different path.
	if got := eng.calls.Load(); got != int64(b.N) {
		b.Fatalf("engine reached %d times in %d iterations (timing a path that skips the engine)", got, b.N)
	}
}

func BenchmarkServeHealthz(b *testing.B) {
	s, eng := benchSvcLog(b)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		req := httptest.NewRequest("GET", "/healthz", nil)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		// Sink the body, not only the status: a 204 carries no body,
		// so asserting emptiness every iteration proves the healthz
		// dispatch ran to completion and keeps the handler's writes
		// observable to the compiler (no benchSink needed beyond the
		// body read here).
		if got := w.Body.Bytes(); len(got) != 0 {
			b.Fatalf("iteration %d timed healthz body %q, want empty (timing a non-healthz answer)", i, got)
		}
		if w.Code != http.StatusNoContent {
			b.Fatalf("status %d, want 204 (timing a refusal, not healthz)", w.Code)
		}
	}
	if got := eng.calls.Load(); got != 0 {
		b.Fatalf("healthz dispatched to the engine %d times (timing find, not healthz)", got)
	}
}

func BenchmarkServeUnknownPath(b *testing.B) {
	s, eng := benchSvcLog(b)
	wantEcho := []byte("unknown path: /nopeevil")
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		req, _ := http.NewRequest("GET", "http://x/nope", nil)
		req.URL.Path = "/nope\x01evil"
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		if w.Code != http.StatusNotFound {
			b.Fatalf("status %d, want 404 (timing a wrong path, not the unknown-path echo)", w.Code)
		}
		// The subject is the sanitized echo, not any 404: a path that
		// echoed the control byte would time a different body while the
		// status still reads 404. Check every iteration, not only the
		// last, or an echo that sanitizes only when b.N is reached
		// times the unsanitized path under the sanitized name.
		if got := w.Body.Bytes(); !bytes.Contains(got, wantEcho) {
			b.Fatalf("iteration %d timed 404 body %q, want it to contain the sanitized echo", i, got)
		}
	}
	if got := eng.calls.Load(); got != 0 {
		b.Fatalf("unknown path dispatched to the engine %d times (timing find, not the echo)", got)
	}
}

// benchSink keeps a benchmarked return value observable so the compiler
// cannot delete the call as dead code. Go has no black_box; a
// package-level sink the loop writes (and a post-loop check reads) is
// the idiom testing.B sinks use. A bench that decides nothing must
// still not time an empty path.
var benchSink string

// benchSinkBytes is benchSink's byte twin for a bench whose subject
// already returns bytes: sinking the raw slice avoids a string copy
// per iteration charged to the subject's figure.
var benchSinkBytes []byte

// isHex reports whether every byte of s is an ASCII hex digit --
// hex.DecodeString's alphabet, without its []byte allocation inside
// the timed loop. Callers pin the length first, so the even-length
// half of DecodeString's contract is already discharged there.
func isHex(s string) bool {
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c < '0' || c > '9') && (c < 'a' || c > 'f') && (c < 'A' || c > 'F') {
			return false
		}
	}
	return true
}

func BenchmarkNewRequestIDUnseeded(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	// newRequestID branches on RESEMBL_SEED: an inherited seed in the
	// shell that runs `go test -bench` would time the seeded draw
	// under the unseeded name and the two figures would compare
	// different work. Unset wins over inherited; b.Setenv restores
	// the caller's value after the bench.
	if v, present := os.LookupEnv("RESEMBL_SEED"); present && strings.TrimSpace(v) != "" {
		b.Logf("RESEMBL_SEED inherited; unsetting for the unseeded bench (restored after)")
	}
	b.Setenv("RESEMBL_SEED", "")
	benchMode(b)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		benchSink = newRequestID()
		// The draw's proof is its shape, not its non-emptiness: both
		// branches return 16 hex chars (8 bytes), while the unseeded
		// error path returns "-" and a stubbed constant return would
		// be shorter still. An empty check alone passed both while
		// timing no draw.
		if len(benchSink) != 16 {
			b.Fatalf("newRequestID returned %q at iteration %d, want 16 hex chars (timing no draw)", benchSink, i)
		}
		if !isHex(benchSink) {
			b.Fatalf("newRequestID returned non-hex %q at iteration %d (timing no draw)", benchSink, i)
		}
	}
}

func BenchmarkNewRequestIDSeeded(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	b.Setenv("RESEMBL_SEED", "42")
	benchMode(b)
	// Branch proof, untimed: the memoised RNG draws a continuing
	// sequence, so resetting the seed must reproduce the first draw
	// of a fresh source-42 RNG and the next draw must differ from
	// it. A newRequestID that ignored RESEMBL_SEED (or re-seeded per
	// call) returned the same 16 hex chars under this bench's name:
	// the seeded figure then timed the unseeded draw, and the
	// shape checks in the loop below passed both branches alike.
	seedRNGMu.Lock()
	seedInit = false
	seedRNGMu.Unlock()
	first := newRequestID()
	seedRNGMu.Lock()
	seedInit = false
	seedRNGMu.Unlock()
	if again := newRequestID(); again != first {
		b.Fatalf("seeded newRequestID not reproducible after reseed: %q then %q (timing a different branch)", first, again)
	}
	if next := newRequestID(); next == first {
		b.Fatalf("seeded newRequestID repeated %q (re-seeded or constant draw; timing no continuing sequence)", first)
	}
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		benchSink = newRequestID()
		if len(benchSink) != 16 {
			b.Fatalf("seeded newRequestID returned %q at iteration %d, want 16 hex chars (timing no draw)", benchSink, i)
		}
		if !isHex(benchSink) {
			b.Fatalf("seeded newRequestID returned non-hex %q at iteration %d (timing no draw)", benchSink, i)
		}
	}
}

func BenchmarkMetricsRender(b *testing.B) {
	s, _ := benchSvcLog(b)
	for i := 0; i < 1000; i++ {
		s.metrics.record("/v1/find", 200, 0.001)
	}
	b.ReportAllocs()
	// The 1000 pre-loop records are fixture setup, not the measured
	// render: without this reset they sit inside the timer, so a
	// short run reported mostly seeding cost against the same render
	// at a longer bound -- the figure moved with the requested run
	// bound, not with the code under test.
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		benchSink = s.metrics.render()
		// Every render, and the recorded series, not only the up
		// gauge: a render returning the constant up line (or an
		// empty exposition on earlier iterations) would time no
		// recording work and read as a render speed-up. The 1000
		// pre-loop records must appear in the count/sum lines.
		if !strings.Contains(benchSink, "resembl_service_up 1\n") ||
			!strings.Contains(benchSink, `resembl_service_request_duration_seconds_count{path="/v1/find",status_class="2xx"} 1000`) ||
			!strings.Contains(benchSink, `resembl_service_request_duration_seconds_sum{path="/v1/find",status_class="2xx"} 1.000000`) {
			b.Fatalf("iteration %d metrics render missing recorded exposition (timing an empty render)", i)
		}
	}
}

func BenchmarkMetricsRecord(b *testing.B) {
	s, _ := benchSvcLog(b)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		s.metrics.record("/v1/find", 200, 0.001)
		// Per-iteration proof, not only the post-loop total: a
		// refactor that folded later iterations away (or refused
		// them into latency_unknown) would still leave a matching
		// prefix count only if the check read a snapshot taken
		// mid-loop; reading the live count the same iteration it
		// was written pins every iteration to its record. The
		// lock is the measuring tool's own cost here, already
		// charged to record's lock in the subject.
		if _, n, _ := s.metrics.snapshot([2]string{"/v1/find", "2xx"}); n != int64(i+1) {
			b.Fatalf("iteration %d metrics recorded %d samples, want %d (timing a path that skips the record)", i, n, i+1)
		}
	}
	// record has no return value to sink, so prove its work landed
	// instead: the (path, class) count must equal b.N exactly (this
	// service recorded nothing before the loop). A refactor that
	// dropped the write (or folded it away as dead) would otherwise
	// time an empty lock-and-return and read as a speed-up.
	if _, n, _ := s.metrics.snapshot([2]string{"/v1/find", "2xx"}); n != int64(b.N) {
		b.Fatalf("metrics recorded %d samples in %d iterations (timing a path that skips the record)", n, b.N)
	}
	// A refused sample (pinned clock, or a non-finite/negative
	// reading) enters latency_unknown only, never the histogram
	// count above. This bench records one finite sample per
	// iteration on a live-clock service (benchSvc clears
	// RESEMBL_NOW), so no iteration may land there: a sample
	// refused instead of bucketed would time the refusal branch
	// under the record name while the count check still passed
	// on the earlier iterations. Snapshot the counter under mu,
	// the same lock record writes it under.
	s.metrics.mu.Lock()
	unknown := s.metrics.latencyUnknown
	s.metrics.mu.Unlock()
	if unknown != 0 {
		b.Fatalf("metrics refused %d samples as unknown in %d iterations (timing the refusal branch, not the record)", unknown, b.N)
	}
}

// BenchmarkFindPinnedSingle measures one pinned dispatch against a stub
// backend. The batch fan-out stays sequential by design: every pinned
// query runs under the engine's BEGIN IMMEDIATE writer fence, so
// concurrent dispatches would serialize (or collide) server-side anyway.
func BenchmarkFindPinnedSingle(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	benchMode(b)
	index, artifact, generation := strings.Repeat("a", 64), strings.Repeat("b", 64), "gen"
	// Pre-marshal the invariant envelope once: the old handler
	// re-encoded the same map per request, charging a map marshal
	// (reflection, sorted keys, fresh buffer) to every timed
	// iteration of the dispatch this bench prices.
	replyBytes, err := json.Marshal(map[string]any{"index_sha256": index, "artifact_sha256": artifact, "generation": generation, "result": map[string]any{"matches": []any{}}})
	if err != nil {
		b.Fatal(err)
	}
	var hits atomic.Int64
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write(replyBytes)
	}))
	defer backend.Close()
	pinned, err := NewPinnedSQLiteEngine(backend.URL, index, artifact, generation)
	if err != nil {
		b.Fatal(err)
	}
	defer pinned.CloseIdleConnections()
	body := json.RawMessage(`{"query":"ret"}`)
	wantResult := []byte(`{"matches":[]}`)
	b.ReportAllocs()
	// One untimed dispatch warms the pooled connection before the
	// clock: b.N calibration would otherwise fold the first dial
	// into the smallest measured run and the connection setup would
	// sit in whichever figure happened to measure it.
	if _, err := pinned.Find(context.Background(), body); err != nil {
		b.Fatal(err)
	}
	// Warm-up said "untimed" but nothing stopped the timer: the dial
	// stayed inside the measured region, so short runs reported the
	// connection setup as dispatch cost (481us/op at 10x against
	// 83us/op at 1000x for the same code). Reset after the warm-up
	// so every bound times dispatches only.
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		raw, err := pinned.Find(context.Background(), body)
		if err != nil {
			b.Fatal(err)
		}
		benchSinkBytes = raw
		// Every iteration, not only the last sink value: a dispatch
		// returning a substituted result on earlier iterations times
		// a shorter path under the pinned name.
		if !bytes.Equal(benchSinkBytes, wantResult) {
			b.Fatalf("iteration %d timed result %q, want the backend result", i, benchSinkBytes)
		}
	}
	// Warm-up plus one dispatch per timed iteration, each returning the
	// backend's result: fewer hits (or a substituted result) times a
	// path that never reached the backend.
	if got, want := hits.Load(), int64(b.N)+1; got != want {
		b.Fatalf("backend reached %d times, want %d (warm-up + %d iterations)", got, want, b.N)
	}
	if !bytes.Equal(benchSinkBytes, wantResult) {
		b.Fatalf("timed result %q, want the backend result", benchSinkBytes)
	}
}

// BenchmarkFindPinnedBatch measures the batch the single-item bench
// cannot reach: FindBatch with queries fanned out over pooled
// connections. Without it a fan-out change (pool size, waves,
// per-item marshal) has no verdict at all -- the single figure
// passes a batch regression unseen. Backend echoes one result per
// query and counts every hit, so a dropped, duplicated or
// substituted item fails here instead of timing a shorter batch.
func BenchmarkFindPinnedBatch(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	benchMode(b)
	pin := strings.Repeat("a", 64)
	const batchSize = 8
	// Pre-marshal one reply per echo query before the timer, as
	// BenchmarkFindPinnedSingle already does for its single reply:
	// the old handler re-marshalled req.Query and re-concatenated
	// the envelope on every hit (8 hits per batch iteration),
	// charging stub echo-building to the fan-out figure this bench
	// prices. The map is read-only after construction, so handler
	// goroutines need no lock; an unlisted query falls back to the
	// old on-the-fly build so a substituted query still fails the
	// byte-exact wantBatch check below.
	replies := make(map[string][]byte, batchSize)
	for i := 0; i < batchSize; i++ {
		q := fmt.Sprintf("q%d", i)
		replies[q] = []byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"gen","result":{"echo":` + strconv.Quote(q) + `}}`)
	}
	var hits atomic.Int64
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Query string `json:"query"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		hits.Add(1)
		w.Header().Set("Content-Type", "application/json")
		if reply, ok := replies[req.Query]; ok {
			_, _ = w.Write(reply)
			return
		}
		quoted, _ := json.Marshal(req.Query)
		_, _ = w.Write([]byte(`{"index_sha256":"` + pin + `","artifact_sha256":"` + pin + `","generation":"gen","result":{"echo":` + string(quoted) + `}}`))
	}))
	defer backend.Close()
	pinned, err := NewPinnedSQLiteEngine(backend.URL, pin, pin, "gen")
	if err != nil {
		b.Fatal(err)
	}
	defer pinned.CloseIdleConnections()
	queries := make([]json.RawMessage, batchSize)
	entries := make([]json.RawMessage, batchSize)
	for i := 0; i < batchSize; i++ {
		q := fmt.Sprintf("q%d", i)
		quoted := strconv.Quote(q)
		queries[i] = json.RawMessage(quoted)
		entries[i] = json.RawMessage(`{"echo":` + quoted + `,"query":` + quoted + `}`)
	}
	batchBody, err := json.Marshal(map[string]any{"queries": queries})
	if err != nil {
		b.Fatal(err)
	}
	wantBatch, err := json.Marshal(map[string]any{"results": entries})
	if err != nil {
		b.Fatal(err)
	}
	b.ReportAllocs()
	if _, err := pinned.FindBatch(context.Background(), json.RawMessage(batchBody)); err != nil {
		b.Fatal(err)
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		raw, err := pinned.FindBatch(context.Background(), json.RawMessage(batchBody))
		if err != nil {
			b.Fatal(err)
		}
		benchSinkBytes = raw
		if !bytes.Equal(benchSinkBytes, wantBatch) {
			b.Fatalf("iteration %d timed batch result %q, want %d backend results", i, benchSinkBytes, batchSize)
		}
	}
	if got, want := hits.Load(), int64(batchSize)*(int64(b.N)+1); got != want {
		b.Fatalf("backend reached %d times, want %d (%d per batch x (warm-up + %d iterations))", got, want, batchSize, b.N)
	}
	if !bytes.Equal(benchSinkBytes, wantBatch) {
		b.Fatalf("timed batch result %q, want %d backend results", benchSinkBytes, batchSize)
	}
}

// benchBuildSettings is this binary's recorded build settings, or
// nil when none are readable (benchLevelValue then reads "default").
func benchBuildSettings() []debug.BuildSetting {
	if info, ok := debug.ReadBuildInfo(); ok {
		return info.Settings
	}
	return nil
}

// benchLevelValue is the level spelling benchLevel names from
// *settings*: the recorded value for *level*, else "default", with
// any recorded GOEXPERIMENT appended. The two are collected
// separately and joined after the scan: appending the experiment
// in-place and then overwriting with the level value dropped it
// whenever GOEXPERIMENT preceded the level setting -- which is the
// recorded order (GOEXPERIMENT sorts before GOAMD64), so an amd64
// simd build named GOAMD64=v1 with no experiment beside it.
func benchLevelValue(level string, settings []debug.BuildSetting) string {
	got := "default"
	experiment := ""
	for _, s := range settings {
		if s.Key == level && s.Value != "" {
			got = s.Value
		}
		if s.Key == "GOEXPERIMENT" && s.Value != "" {
			experiment = s.Value
		}
	}
	if experiment != "" {
		got += " GOEXPERIMENT=" + experiment
	}
	return got
}

// TestBenchLevelValueKeepsExperimentBeforeLevel pins the settings
// order benchLevel names levels from: a GOEXPERIMENT recorded
// before the level setting (the order the toolchain emits) must
// survive beside the level value, and an empty experiment records
// none.
func TestBenchLevelValueKeepsExperimentBeforeLevel(t *testing.T) {
	settings := []debug.BuildSetting{
		{Key: "GOEXPERIMENT", Value: "simd"},
		{Key: "GOAMD64", Value: "v2"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v2 GOEXPERIMENT=simd"; got != want {
		t.Fatalf("benchLevelValue = %q, want %q (experiment before level must be kept)", got, want)
	}
	// Level first, experiment after: the same joined spelling.
	settings = []debug.BuildSetting{
		{Key: "GOAMD64", Value: "v3"},
		{Key: "GOEXPERIMENT", Value: "arenas,simd"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v3 GOEXPERIMENT=arenas,simd"; got != want {
		t.Fatalf("benchLevelValue = %q, want %q", got, want)
	}
	// No level recorded reads "default" beside a recorded experiment.
	if got, want := benchLevelValue("GOARM64", settings), "default GOEXPERIMENT=arenas,simd"; got != want {
		t.Fatalf("benchLevelValue = %q, want %q", got, want)
	}
	// An empty experiment (the shipped spelling) names nothing extra.
	if got, want := benchLevelValue("GOAMD64", []debug.BuildSetting{{Key: "GOEXPERIMENT", Value: ""}}), "default"; got != want {
		t.Fatalf("benchLevelValue = %q, want %q", got, want)
	}
}

// TestBenchLevelValueLetsLaterNonemptySettingNameTheLevel pins the
// duplicate-setting lanes of benchLevelValue: the scan must let a
// later non-empty value overwrite an earlier one for both the level
// and the experiment, and an empty later entry must never erase a
// recorded value. Build info normally records each key once, but
// the join-once contract this function names (level beside shipped
// level, experiment kept) is exactly what a widened or stripped
// build relies on to stay named, so a first-wins or empty-clears
// scan would silently misname the level a figure was taken on.
func TestBenchLevelValueLetsLaterNonemptySettingNameTheLevel(t *testing.T) {
	// Duplicate level settings: the later non-empty value names it.
	settings := []debug.BuildSetting{
		{Key: "GOAMD64", Value: "v2"},
		{Key: "GOEXPERIMENT", Value: "simd"},
		{Key: "GOAMD64", Value: "v4"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v4 GOEXPERIMENT=simd"; got != want {
		t.Fatalf("duplicate level: benchLevelValue = %q, want %q (later value must name the level)", got, want)
	}
	// Duplicate experiment settings: the later non-empty value names it.
	settings = []debug.BuildSetting{
		{Key: "GOEXPERIMENT", Value: "arenas"},
		{Key: "GOAMD64", Value: "v3"},
		{Key: "GOEXPERIMENT", Value: "simd"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v3 GOEXPERIMENT=simd"; got != want {
		t.Fatalf("duplicate experiment: benchLevelValue = %q, want %q (later value must name the experiment)", got, want)
	}
	// An empty later entry erases nothing, for either key.
	settings = []debug.BuildSetting{
		{Key: "GOAMD64", Value: "v2"},
		{Key: "GOEXPERIMENT", Value: "simd"},
		{Key: "GOAMD64", Value: ""},
		{Key: "GOEXPERIMENT", Value: ""},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v2 GOEXPERIMENT=simd"; got != want {
		t.Fatalf("empty later entry: benchLevelValue = %q, want %q (empty must not erase a recorded value)", got, want)
	}
	// Empty first, non-empty later: the later value still names it.
	settings = []debug.BuildSetting{
		{Key: "GOAMD64", Value: ""},
		{Key: "GOEXPERIMENT", Value: ""},
		{Key: "GOAMD64", Value: "v3"},
		{Key: "GOEXPERIMENT", Value: "arenas"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v3 GOEXPERIMENT=arenas"; got != want {
		t.Fatalf("empty first: benchLevelValue = %q, want %q", got, want)
	}
	// An unrelated level key beside a recorded experiment still
	// reads "default" with the experiment kept (the GOARM64 lane on
	// an amd64-recorded build, and the reverse).
	settings = []debug.BuildSetting{
		{Key: "GOEXPERIMENT", Value: "simd"},
		{Key: "GOARM64", Value: "v8.5"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "default GOEXPERIMENT=simd"; got != want {
		t.Fatalf("unrelated level: benchLevelValue = %q, want %q", got, want)
	}
}

// TestBenchLevelValueSecondWaveKeepsRecordedLevel pins the second
// wave of duplicate build settings: a level/experiment pair recorded
// twice (a later full wave overwriting an earlier one) must name the
// later wave on both keys, with the experiment kept beside it. The
// duplicate pins above place the second value of each key alone
// (level v4 after one experiment; experiment simd after one level);
// a scan that stopped at the second occurrence of either key, or
// kept the first wave's pair, passes those while misnaming a
// rebuilt binary whose settings record two waves. Empty later
// entries in the second wave erase nothing.
func TestBenchLevelValueSecondWaveKeepsRecordedLevel(t *testing.T) {
	// Two full waves: the later wave names level and experiment.
	settings := []debug.BuildSetting{
		{Key: "GOEXPERIMENT", Value: "arenas"},
		{Key: "GOAMD64", Value: "v2"},
		{Key: "GOEXPERIMENT", Value: "simd"},
		{Key: "GOAMD64", Value: "v3"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v3 GOEXPERIMENT=simd"; got != want {
		t.Fatalf("second wave: benchLevelValue = %q, want %q (later wave must name the level)", got, want)
	}
	// Second wave with an empty experiment entry: the recorded
	// experiment from the first wave still names beside the level.
	settings = []debug.BuildSetting{
		{Key: "GOEXPERIMENT", Value: "simd"},
		{Key: "GOAMD64", Value: "v2"},
		{Key: "GOEXPERIMENT", Value: ""},
		{Key: "GOAMD64", Value: "v4"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v4 GOEXPERIMENT=simd"; got != want {
		t.Fatalf("second wave empty experiment: benchLevelValue = %q, want %q", got, want)
	}
	// Second wave level-only (no experiment re-recorded): the level
	// advances and no stale experiment attaches.
	settings = []debug.BuildSetting{
		{Key: "GOAMD64", Value: "v2"},
		{Key: "GOAMD64", Value: "v3"},
	}
	if got, want := benchLevelValue("GOAMD64", settings), "v3"; got != want {
		t.Fatalf("level-only second wave: benchLevelValue = %q, want %q", got, want)
	}
}
