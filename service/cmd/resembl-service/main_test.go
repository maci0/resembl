package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// scrubbedBuildEnv returns os.Environ() with the build-mode variables
// the version-line tests judge stripped, so an inherited GOAMD64,
// GOARM64, GO386, GOARM, GORISCV64, GOPPC64, GOMIPS, GOMIPS64, GOWASM,
// GOFIPS140, GOEXPERIMENT, GOFLAGS or CGO_ENABLED cannot silently build
// the "plain"/"shipped level" side at a different instruction-set
// level or optimization mode than its name claims: `go build` reads
// GOAMD64/GOARM64/GO386/GOARM/GORISCV64/GOPPC64/GOMIPS/GOMIPS64/GOWASM/
// GOFIPS140/GOEXPERIMENT/CGO_ENABLED from the environment, and
// GOFLAGS can inject -gcflags/-race/-cover the same way. A wide or
// instrumented build then reads as not-shipped and fails the
// shipped-side assertion loudly instead of passing as the shipped
// mode's timing.
//
// The filtered environment is computed once: the parallel version
// tests call this from five build workers, and os.Environ() plus the
// per-entry Cut/scan was paid per worker for an identical result.
// Callers append to the returned slice, so each call returns a copy
// (append into shared spare capacity would let one worker's GOFLAGS
// overwrite another's tail).
var scrubbedBuildEnvValue []string
var scrubbedBuildEnvOnce sync.Once

func scrubbedBuildEnv() []string {
	// sync.Once: the version tests call this from parallel build
	// workers, and an unsynchronized nil-check races the first
	// writer's slice header (go test -race caught it under -count=3).
	scrubbedBuildEnvOnce.Do(func() {
		env := os.Environ()
		out := make([]string, 0, len(env))
		for _, kv := range env {
			key, _, _ := strings.Cut(kv, "=")
			switch key {
			case "GOAMD64", "GOARM64", "GO386", "GOARM", "GORISCV64", "GOPPC64", "GOMIPS", "GOMIPS64", "GOWASM", "GOFIPS140", "GOEXPERIMENT", "GOFLAGS", "CGO_ENABLED":
				continue
			}
			out = append(out, kv)
		}
		scrubbedBuildEnvValue = out
	})
	out := make([]string, len(scrubbedBuildEnvValue))
	copy(out, scrubbedBuildEnvValue)
	return out
}

// TestScrubbedBuildEnvCopiesAreIsolated pins the copy contract.
// Each call returns a slice whose spare capacity belongs to the
// caller, so appending a build-mode variable by one worker cannot
// overwrite another worker's tail (a wide GOAMD64 or
// GOEXPERIMENT=simd leaking into the plain build read as shipped).
func TestScrubbedBuildEnvCopiesAreIsolated(t *testing.T) {
	a := scrubbedBuildEnv()
	b := scrubbedBuildEnv()
	if len(a) == 0 || len(b) == 0 {
		t.Fatal("scrubbed env is empty; copy check would be vacuous")
	}
	for _, kv := range a {
		key, _, _ := strings.Cut(kv, "=")
		switch key {
		case "GOAMD64", "GOARM64", "GO386", "GOARM", "GORISCV64", "GOPPC64", "GOMIPS", "GOMIPS64", "GOWASM", "GOFIPS140", "GOEXPERIMENT", "GOFLAGS", "CGO_ENABLED":
			t.Fatalf("scrubbed env still carries %s", key)
		}
	}
	origA0 := a[0]
	a[0] = "GOAMD64=v4"
	a = append(a, "GOEXPERIMENT=simd")
	_ = append(b, "GOAMD64=v2")
	if b[0] == "GOAMD64=v4" {
		t.Fatal("mutating one copy rewrote another caller's element")
	}
	c := scrubbedBuildEnv()
	if c[0] == "GOAMD64=v4" || c[0] != origA0 {
		t.Fatalf("caller mutation leaked into cached env: %q vs %q", c[0], origA0)
	}
	for _, kv := range c {
		if kv == "GOEXPERIMENT=simd" || kv == "GOAMD64=v2" || kv == "GOAMD64=v4" {
			t.Fatalf("caller append leaked into cached env: %q", kv)
		}
	}
	// Every fan-out worker must run exactly once: the leak channel
	// below is silent when no worker reports, so a worker skipped
	// (never started, or panicked before its check) would pass
	// vacuously. Count completions; require all 8 — the same
	// every-job-once proof the parallel build tests assert per
	// build name.
	var wg sync.WaitGroup
	bad := make(chan string, 8)
	var ran atomic.Int32
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			env := scrubbedBuildEnv()
			env = append(env, "GOFLAGS=-mod=readonly")
			for _, kv := range env {
				key, _, _ := strings.Cut(kv, "=")
				if key == "GOAMD64" || key == "GOARM64" || key == "GO386" || key == "GOARM" || key == "GORISCV64" || key == "GOPPC64" || key == "GOMIPS" || key == "GOMIPS64" || key == "GOWASM" || key == "GOFIPS140" || key == "GOEXPERIMENT" {
					bad <- kv
				}
			}
			ran.Add(1)
		}()
	}
	wg.Wait()
	close(bad)
	for kv := range bad {
		t.Fatalf("concurrent scrubbed env leaked %q", kv)
	}
	if got := ran.Load(); got != 8 {
		t.Fatalf("concurrent scrubbed env: %d of 8 workers ran", got)
	}
}

// plainServiceBin builds the plain (shipped-mode) resembl-service
// binary once per test-binary run and hands each caller its own
// copy. Three version tests each built the identical plain binary
// (same flags, same scrubbed env): one for the shipped-level side,
// one for the "plain" build-mode side, one for the -version grammar
// forms. Each build is about a second of link work for the same
// bytes, so the repeat paid the link three times per run. The build
// lands in a package-level temp dir (not any caller's TempDir, which
// a -count>1 rerun replaces) and is copied per caller so consumers
// cannot overwrite one another's binary. A build failure is cached
// and replayed to every caller, so a broken tree fails each consumer
// under its own name instead of only the first.
var (
	plainServiceBinOnce sync.Once
	plainServiceBinPath string
	plainServiceBinErr  error
)

func plainServiceBin(t *testing.T) string {
	t.Helper()
	plainServiceBinOnce.Do(func() {
		dir, err := os.MkdirTemp("", "resembl-service-plainbin-")
		if err != nil {
			plainServiceBinErr = err
			return
		}
		bin := filepath.Join(dir, "resembl-service-plain")
		command := exec.Command("go", "build", "-o", bin, ".")
		command.Env = append(scrubbedBuildEnv(),
			"GOFLAGS=-mod=readonly", "GOTOOLCHAIN=local", "CGO_ENABLED=0")
		if out, err := command.CombinedOutput(); err != nil {
			plainServiceBinErr = &buildError{out: out, err: err}
			return
		}
		plainServiceBinPath = bin
	})
	if plainServiceBinErr != nil {
		t.Fatalf("plain build: %v", plainServiceBinErr)
	}
	dst := filepath.Join(t.TempDir(), "resembl-service-testbin")
	// Hardlink instead of read+write per caller: the binary is
	// ~11 MiB and only ever executed, never written in place, so
	// sharing the inode costs a directory entry (~30us measured)
	// against a full read+write per caller. A cross-device temp
	// dir ($TMPDIR vs the test's) falls back to the copy.
	if err := os.Link(plainServiceBinPath, dst); err != nil {
		data, readErr := os.ReadFile(plainServiceBinPath)
		if readErr != nil {
			t.Fatal(readErr)
		}
		if writeErr := os.WriteFile(dst, data, 0o755); writeErr != nil {
			t.Fatal(writeErr)
		}
	}
	return dst
}

// args returns a valid flag set with the overrides applied; an empty override
// value drops the flag.
func args(t *testing.T, overrides map[string]string) []string {
	t.Helper()
	custody := filepath.Join(t.TempDir(), "custody")
	if err := os.Mkdir(custody, 0700); err != nil {
		t.Fatal(err)
	}
	pin := strings.Repeat("a", 64)
	flags := map[string]string{
		"index-sha256": pin, "artifact-sha256": pin, "generation": "g",
		"custody": custody, "resource": "index-1",
	}
	for name, value := range overrides {
		flags[name] = value
	}
	var out []string
	for name, value := range flags {
		if value != "" {
			out = append(out, "-"+name, value)
		}
	}
	return out
}

func TestNewServerAppliesFlags(t *testing.T) {
	server, engine, err := newServer(args(t, map[string]string{
		"listen": "127.0.0.1:9", "timeout": "7s", "concurrency": "2",
	}))
	if engine != nil {
		defer engine.CloseIdleConnections()
	}
	if err != nil {
		t.Fatal(err)
	}
	if server.Addr != "127.0.0.1:9" || server.ReadTimeout != 7*time.Second || server.WriteTimeout != 12*time.Second {
		t.Fatalf("flags not applied: %+v", server)
	}
}

func TestNewServerRequiresTokenForNonLoopback(t *testing.T) {
	judged := 0
	for _, addr := range []string{"0.0.0.0:8080", ":8080", "[::]:8080", "192.168.1.10:8080"} {
		judged++
		_, engine, err := newServer(args(t, map[string]string{"listen": addr}))
		if engine != nil {
			engine.CloseIdleConnections()
		}
		if err == nil {
			t.Errorf("%s: expected an error without -token-file", addr)
		} else if !strings.Contains(err.Error(), "-token-file is required") {
			// Any other error (bad pin, custody, ...) also fails
			// closed here, so this case would pass having never
			// reached the token check it names.
			t.Errorf("%s: error %v does not name the missing -token-file", addr, err)
		}
	}
	for _, addr := range []string{"127.0.0.1:8080", "localhost:8080", "[::1]:8080"} {
		judged++
		_, engine, err := newServer(args(t, map[string]string{"listen": addr}))
		if err != nil {
			t.Errorf("%s: loopback should not require a token: %v", addr, err)
		} else {
			engine.CloseIdleConnections()
		}
	}
	// Vacuity guard, as in TestNewServerRejectsBadConfiguration: an
	// emptied address table would iterate zero times and pass having
	// judged no token requirement (4 non-loopback + 3 loopback).
	if judged != 7 {
		t.Fatalf("judged %d listen-address cases, want 7 (table truncated?)", judged)
	}
}

func TestNewServerRejectsBadConfiguration(t *testing.T) {
	judged := 0
	for name, overrides := range map[string]map[string]string{
		"no resource":          {"resource": ""},
		"bad index":            {"index-sha256": "xyz"},
		"zero concurrency":     {"concurrency": "0"},
		"negative concurrency": {"concurrency": "-1"},
		"concurrency over max": {"concurrency": "65"},
		"zero timeout":         {"timeout": "0s"},
		"negative timeout":     {"timeout": "-1s"},
		"missing custody":      {"custody": "/nonexistent-custody"},
		"unknown flag":         {"nope": "1"},
	} {
		judged++
		_, engine, err := newServer(args(t, overrides))
		if engine != nil {
			engine.CloseIdleConnections()
		}
		if err == nil {
			t.Errorf("%s: expected an error", name)
		}
	}
	// Vacuity guard: an emptied or truncated table would iterate zero
	// times and pass having judged no configuration.  Pin the count
	// actually judged against the cases this test names.
	if judged != 9 {
		t.Fatalf("judged %d bad-configuration cases, want 9 (table truncated?)", judged)
	}
}

// TestVersionFlagNamesWideInstructionSetLevel pins at the shipped
// entry point that a binary built above the shipped level
// (GOAMD64=v1 / GOARM64=v8.0) names itself not-the-shipped-mode,
// while a default-level build keeps the shipped claim. A timing
// from a wide-level build is codegen for instructions older CPUs
// fault on, so reading it as the shipped level understates the
// shipped binary's cost. Every named wide level is built for
// real (v2 plus the FMA-carrying v3/v4 levels on amd64, a minor
// and a major step on arm64, and the GOEXPERIMENT=simd
// autovectorized codegen), so a level check that only matched the
// first step above shipped, or a GOEXPERIMENT rule that dropped
// simd, fails here instead of passing a wide-level figure as the
// shipped one. A parser that only matches one spelling fails here.
func TestVersionFlagNamesWideInstructionSetLevel(t *testing.T) {
	level := map[string]string{
		"amd64": "GOAMD64",
		"arm64": "GOARM64",
	}[runtime.GOARCH]
	if level == "" {
		// Fail closed, never skip: this test is the gate that refuses
		// a wide-level timing read as the shipped level. Skipping on
		// an unnamed GOARCH would merge that verdict as a pass on
		// exactly the hosts where no shipped level is named.
		t.Fatalf("shipped instruction-set level not named for GOARCH=%s", runtime.GOARCH)
	}
	shippedLevel := "v1"
	if level == "GOARM64" {
		shippedLevel = "v8.0"
	}
	// Every level above shipped a release build could plausibly be
	// cut at: first step (v2 / v8.2), later FMA levels (v3, v4 on
	// amd64) and a major step (v9.0 on arm64).
	wideLevels := map[string][]string{
		"GOAMD64": {"v2", "v3", "v4"},
		"GOARM64": {"v8.2", "v9.0"},
	}[level]
	builds := map[string]struct {
		env  string
		mode string
	}{
		"shipped level": {level + "=" + shippedLevel, "optimized (shipped mode"},
		// GOEXPERIMENT=simd autovectorizes at a wider codegen than
		// either shipped level; it must name itself not-shipped too.
		"simd experiment": {"GOEXPERIMENT=simd", "experiment build GOEXPERIMENT=simd"},
	}
	for _, wide := range wideLevels {
		builds["wide level "+wide] = struct {
			env  string
			mode string
		}{level + "=" + wide, "instruction-set level " + level + "=" + wide}
	}
	// Build all binaries in parallel: the builds share no state (distinct
	// output paths, distinct GOAMD64/GOARM64 levels) and the version runs
	// below are cheap once a binary exists, so the set cost is the slower
	// build, not the sum. Failures are collected per build and reported on
	// the test goroutine after the joins — t.Fatal from a worker would not
	// stop the test and would race the reporting. The shipped-level build
	// is the one plain binary every version test shares (plainServiceBin);
	// building it here as well paid the identical link again per test.
	bins := make(map[string]string, len(builds))
	errs := make(map[string]error, len(builds))
	var mu sync.Mutex
	var wg sync.WaitGroup
	// The shared plain build runs before (not inside) the fan-out:
	// its map write below would race a worker's locked write if the
	// per-caller copy were taken mid-loop.
	if _, ok := builds["shipped level"]; ok {
		bins["shipped level"] = plainServiceBin(t)
	}
	for name, build := range builds {
		if name == "shipped level" {
			continue
		}
		wg.Add(1)
		go func(name string, build struct {
			env  string
			mode string
		}) {
			defer wg.Done()
			// A per-build TempDir: t.TempDir() itself is safe to call
			// concurrently, but two workers sharing it would write the
			// same output path. The t.TempDir() call also records
			// cleanup on the parent test, so the dir outlives the worker.
			bin := filepath.Join(t.TempDir(), "resembl-service-testbin")
			command := exec.Command("go", "build", "-o", bin, ".")
			command.Env = append(scrubbedBuildEnv(),
				"GOFLAGS=-mod=readonly", "GOTOOLCHAIN=local", "CGO_ENABLED=0",
				build.env)
			if out, err := command.CombinedOutput(); err != nil {
				mu.Lock()
				errs[name] = &buildError{out: out, err: err}
				mu.Unlock()
				return
			}
			mu.Lock()
			bins[name] = bin
			mu.Unlock()
		}(name, build)
	}
	wg.Wait()
	for name := range builds {
		if err := errs[name]; err != nil {
			t.Fatalf("%s: %v", name, err)
		}
	}
	// Vacuity guard first: a truncated builds/wideLevels table would
	// otherwise probe a shortened set (a missing bin execs "" and
	// fails as a probe error, masking the truncation) and could pass
	// having judged fewer builds, letting a wide-level timing the gate
	// never checked merge as the shipped level. Pin bins (one per named
	// case) against a literal count, not 2+len(wideLevels): deriving
	// the expected count from the wideLevels table itself passed a
	// table truncated to fewer wide levels (deleting "v4" shrank the
	// expected count with the actual one). amd64 judges shipped +
	// simd + v2/v3/v4 = 5; arm64 judges shipped + simd + v8.2/v9.0 = 4.
	wantBuilds := 2 + len(wideLevels)
	if level == "GOAMD64" {
		wantBuilds = 5
	} else if level == "GOARM64" {
		wantBuilds = 4
	}
	if len(bins) != wantBuilds {
		t.Fatalf("judged %d instruction-set builds, want %d (table truncated?)", len(bins), wantBuilds)
	}
	// Probe every (binary, spelling) pair concurrently: the binaries
	// share no state and each -version run is an independent process
	// (the builds above already fan out the same way). Failures are
	// collected and reported on the test goroutine after the joins,
	// never via t.Fatal from a worker. Previously the sequential
	// nested loop paid one process spawn+exec per pair serially.
	probeErrs := make(map[string]error, len(builds)*2)
	for name := range builds {
		for _, arg := range []string{"-version", "--version"} {
			probeErrs[name+" "+arg] = nil
		}
	}
	var probeMu sync.Mutex
	var probeWG sync.WaitGroup
	for name, build := range builds {
		bin := bins[name]
		for _, arg := range []string{"-version", "--version"} {
			probeWG.Add(1)
			go func(name, arg, bin string, mode string) {
				defer probeWG.Done()
				out, err := exec.Command(bin, arg).CombinedOutput()
				text := string(out)
				var fail error
				switch {
				case err != nil && strings.HasPrefix(name, "wide level ") && strings.Contains(text, "can only be run on"):
					// The Go runtime refuses to start on a CPU without the
					// level, and hosted runners differ in their CPUs.
					t.Logf("%s %s not probed: %s", name, arg, strings.TrimSpace(text))
				case err != nil:
					fail = fmt.Errorf("%s: %v\n%s", arg, err, out)
				case !strings.Contains(text, mode):
					fail = fmt.Errorf("output does not name mode %q: %q", mode, text)
				case name != "shipped level" && !strings.Contains(text, "not the shipped mode"):
					fail = fmt.Errorf("wide-level build reads as shipped: %q", text)
				case name == "shipped level" && strings.Contains(text, "not the shipped mode"):
					fail = fmt.Errorf("shipped-level build wrongly denied: %q", text)
				}
				if fail != nil {
					probeMu.Lock()
					probeErrs[name+" "+arg] = fail
					probeMu.Unlock()
				}
			}(name, arg, bin, build.mode)
		}
	}
	probeWG.Wait()
	for key, fail := range probeErrs {
		if fail != nil {
			t.Fatalf("%s: %v", key, fail)
		}
	}
}

// buildError carries a failed `go build`'s combined output to the test
// goroutine that reports it, so a parallel build worker need not call
// t.Fatal.
type buildError struct {
	out []byte
	err error
}

func (e *buildError) Error() string {
	return "go build: " + e.err.Error() + "\n" + string(e.out)
}

func TestBuildModeLineIsPrintedByVersionFlag(t *testing.T) {
	// -version must name the build mode without needing custody, a
	// token or an engine: a timing from a -race build must not be
	// read as the shipped mode, and neither may one from a build with
	// optimizations or inlining off. Exercised through the built binary
	// so the shipped entry point, not a helper, is what is asserted.
	builds := map[string]struct {
		flags []string
		mode  string
	}{
		"plain":       {nil, "optimized (shipped mode"},
		"unoptimized": {[]string{"-gcflags=all=-N -l"}, "unoptimized (-gcflags all=-N -l"},
		// A valued -l is recorded verbatim ("-gcflags=all=-l=1"): the
		// version line must name it unoptimized, not shipped. Both
		// binaries are built for real, so a parser that only matches
		// the bare "-l" spelling fails here.
		"valued l": {[]string{"-gcflags=all=-l=1"}, "unoptimized (-gcflags all=-l=1"},
		"race":     {[]string{"-race"}, "race-instrumented (not the shipped mode"},
		"cover":    {[]string{"-cover"}, "coverage-instrumented (-cover=true) (not the shipped mode"},
	}
	// Build the remaining binaries in parallel (per-build TempDir, as
	// above): the sequential loop paid the slowest-mode build five
	// times over (~5.7s of this package's ~7.5s), while the modes share
	// no state. Errors are collected and reported on the test goroutine
	// after the joins, never via t.Fatal from a worker. The plain build
	// is the shared plainServiceBin, so four builds fan out here.
	bins := make(map[string]string, len(builds))
	errs := make(map[string]error, len(builds))
	var mu sync.Mutex
	var wg sync.WaitGroup
	// Shared plain build before the fan-out, as above: its map write
	// must not race a worker's locked write.
	if _, ok := builds["plain"]; ok {
		bins["plain"] = plainServiceBin(t)
	}
	for name, build := range builds {
		if name == "plain" {
			continue
		}
		wg.Add(1)
		go func(name string, build struct {
			flags []string
			mode  string
		}) {
			defer wg.Done()
			bin := filepath.Join(t.TempDir(), "resembl-service-testbin")
			command := exec.Command("go", append(append([]string{"build"}, build.flags...), "-o", bin, ".")...)
			cgo := "CGO_ENABLED=0"
			if name == "race" {
				// -race requires cgo; the race verdict already names
				// this build not-shipped, so the level is moot here.
				cgo = "CGO_ENABLED=1"
			}
			command.Env = append(scrubbedBuildEnv(), "GOFLAGS=-mod=readonly", "GOTOOLCHAIN=local", cgo)
			if out, err := command.CombinedOutput(); err != nil {
				mu.Lock()
				errs[name] = &buildError{out: out, err: err}
				mu.Unlock()
				return
			}
			mu.Lock()
			bins[name] = bin
			mu.Unlock()
		}(name, build)
	}
	wg.Wait()
	for name := range builds {
		if err := errs[name]; err != nil {
			t.Fatalf("%s: %v", name, err)
		}
	}
	// Probe concurrently as in the wide-level test above: independent
	// binaries × spellings, failures collected for the test goroutine.
	var probeMu sync.Mutex
	probeErrs := make(map[string]error)
	var probeWG sync.WaitGroup
	// Vacuity guard: a truncated builds table would judge fewer
	// modes and pass, letting a timing from a mode the gate never
	// checked (unoptimized, race, cover) merge as the shipped mode.
	// Pin bins against the five named cases above, as the
	// bad-configuration table pins its count.
	if len(bins) != 5 {
		t.Fatalf("judged %d build-mode builds, want 5 (table truncated?)", len(bins))
	}
	for name, build := range builds {
		bin := bins[name]
		for _, arg := range []string{"-version", "--version"} {
			probeWG.Add(1)
			go func(name, arg, bin, mode string) {
				defer probeWG.Done()
				out, err := exec.Command(bin, arg).CombinedOutput()
				text := string(out)
				var fail error
				switch {
				case err != nil:
					fail = fmt.Errorf("%s: %v\n%s", arg, err, out)
				case !strings.Contains(text, "resembl-service build: go "):
					fail = fmt.Errorf("output does not name the build: %q", text)
				case !strings.Contains(text, mode):
					fail = fmt.Errorf("output does not name mode %q: %q", mode, text)
				}
				// Fail-closed complement: a non-shipped mode must carry
				// the not-comparable verdict, and the shipped mode must
				// not. Without this a reason string could name the
				// instrumentation yet let the figure pass as the shipped mode.
				if fail == nil {
					if name == "plain" && (strings.Contains(text, "not the shipped mode") || strings.Contains(text, "unknown mode")) {
						fail = fmt.Errorf("shipped build wrongly denied: %q", text)
					} else if name != "plain" && !strings.Contains(text, "not the shipped mode") {
						fail = fmt.Errorf("non-shipped build lacks not-comparable verdict: %q", text)
					}
				}
				if fail != nil {
					probeMu.Lock()
					probeErrs[name+" "+arg] = fail
					probeMu.Unlock()
				}
			}(name, arg, bin, build.mode)
		}
	}
	probeWG.Wait()
	for key, fail := range probeErrs {
		t.Fatalf("%s: %v", key, fail)
	}
}

// TestVersionFlagGrammarForms pins the valued forms at the shipped
// entry point: `-version=true` names the mode and exits 0, while
// `-version=false` and `-version=banana` refuse through the flag
// grammar (exit 1, no mode line) instead of dying as an undefined
// flag. A raw exact-args check passed `-version=true` as undefined,
// so a figure taken with that spelling named no mode at all.
func TestVersionFlagGrammarForms(t *testing.T) {
	// The plain binary is the shared build: this test judged the
	// same bytes the shipped-level and plain-mode sides already built.
	bin := plainServiceBin(t)
	// Probe the grammar cases concurrently (one process per case,
	// independent args over the shared read-only binary) as the two
	// version tests above fan out their probes: ten sequential
	// spawn+exec pairs paid serially for no added coverage. Failures
	// are collected and reported on the test goroutine after the
	// joins, never via t.Fatal from a worker.
	type grammarCase struct {
		label    string
		args     []string
		wantOK   bool
		wantMode bool
		wantText string
		notText  string
	}
	cases := []grammarCase{
		{"-version=true", []string{"-version=true"}, true, true, "", ""},
		{"--version=true", []string{"--version=true"}, true, true, "", ""},
		{"-version=false", []string{"-version=false"}, false, false, "", ""},
		{"-version=banana", []string{"-version=banana"}, false, false, "", ""},
		// A leading -version must not shadow the remaining flags:
		// `-version=false -listen ...` continues into normal
		// validation (here: no -resource) instead of dying as an
		// undefined flag on a version-only probe set.
		{"-version=false -listen 127.0.0.1:9", []string{"-version=false", "-listen", "127.0.0.1:9"}, false, false, "", "flag provided but not defined"},
		// Mixed forms: a -version token followed by other flags must
		// still name the mode (true forms) or fall through to the full
		// flag set (false form), never die in the probe on the second
		// token (undefined flag, no mode line) -- a figure timed with
		// `-version=true -listen ...` then carried no verdict. The
		// false form is judged by its missing-resource refusal: the
		// full set parsed -listen and validated instead.
		{"-version=true -listen 127.0.0.1:9", []string{"-version=true", "-listen", "127.0.0.1:9"}, true, true, "optimized (shipped mode", "flag provided but not defined"},
		{"--version=true -listen 127.0.0.1:9", []string{"--version=true", "-listen", "127.0.0.1:9"}, true, true, "optimized (shipped mode", "flag provided but not defined"},
		{"-version -listen 127.0.0.1:9", []string{"-version", "-listen", "127.0.0.1:9"}, true, true, "optimized (shipped mode", "flag provided but not defined"},
		{"-version=false -listen 127.0.0.1:9 (mixed)", []string{"-version=false", "-listen", "127.0.0.1:9"}, false, false, "-resource is required", "flag provided but not defined"},
		{"-version=banana -listen 127.0.0.1:9", []string{"-version=banana", "-listen", "127.0.0.1:9"}, false, false, "", "optimized (shipped mode"},
	}
	// Vacuity guard: a truncated table would judge fewer cases and
	// pass having judged no grammar form, letting a figure timed
	// with an unprobed spelling carry no verdict. Pin the table
	// against the cases named above, as the sibling tables do.
	if len(cases) != 10 {
		t.Fatalf("judged %d grammar-form cases, want 10 (table truncated?)", len(cases))
	}
	var probeMu sync.Mutex
	probeErrs := make(map[string]error, len(cases))
	var probeWG sync.WaitGroup
	for _, tc := range cases {
		probeWG.Add(1)
		go func(tc grammarCase) {
			defer probeWG.Done()
			out, err := exec.Command(bin, tc.args...).CombinedOutput()
			text := string(out)
			var fail error
			switch {
			case strings.Contains(tc.label, "-listen") && strings.Contains(text, "flag provided but not defined") && tc.notText == "flag provided but not defined":
				fail = fmt.Errorf("leading -version shadowed -listen: %s", text)
			case tc.wantOK && err != nil:
				fail = fmt.Errorf("%v: %v\n%s", tc.args, err, out)
			case !tc.wantOK && err == nil:
				fail = fmt.Errorf("%v: exit 0, want refusal\n%s", tc.args, out)
			default:
				namesMode := strings.Contains(text, "resembl-service build: go ")
				switch {
				case namesMode != tc.wantMode:
					fail = fmt.Errorf("%v: names mode %v, want %v: %q", tc.args, namesMode, tc.wantMode, text)
				case tc.wantOK && tc.wantText == "" && !strings.Contains(text, "optimized (shipped mode"):
					fail = fmt.Errorf("%v: plain build does not name shipped mode: %q", tc.args, text)
				case tc.wantText != "" && !strings.Contains(text, tc.wantText):
					fail = fmt.Errorf("%v: output lacks %q: %q", tc.args, tc.wantText, text)
				case tc.notText != "" && strings.Contains(text, tc.notText):
					fail = fmt.Errorf("%v: output carries %q: %q", tc.args, tc.notText, text)
				}
			}
			if fail != nil {
				probeMu.Lock()
				probeErrs[tc.label] = fail
				probeMu.Unlock()
			}
		}(tc)
	}
	probeWG.Wait()
	for _, tc := range cases {
		if fail := probeErrs[tc.label]; fail != nil {
			t.Fatal(fail)
		}
	}
	if len(probeErrs) != 0 {
		t.Fatalf("grammar probes: %v", probeErrs)
	}
}
