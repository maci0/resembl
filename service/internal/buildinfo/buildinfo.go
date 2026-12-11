// Package buildinfo names the build mode a binary was linked in.
//
// The deployment builds strip symbol/DWARF info (-ldflags '-s -w') and
// trim paths (-trimpath), so a profile or timing taken from such a
// binary cannot be read back from the artifact alone. Naming the mode
// on the version line and in the startup log keeps a figure from a
// stripped, race-instrumented or plain build being compared as if it
// were the shipped mode. Race mode is reported from the build itself
// (the race detector cannot be removed at runtime), never guessed.
//
// Naming is fail-closed: any recorded setting that makes code run
// slower than the shipped build (race, address sanitizer, coverage
// instrumentation, -gcflags -N/-l/-B/…, a non-exe -buildmode such as
// pie) or on a different
// instruction-set level (GOAMD64/GOARM64 or any other arch's
// recorded level key — GO386, GOARM, GORISCV64, GOPPC64,
// GOMIPS/GOMIPS64 — not exactly that arch's shipped default:
// below-default levels such as v0 are levels no shipped build
// takes either, so only the defaults are comparable — or any
// recorded GOEXPERIMENT — the shipped builds record none, so
// an experiment such as simd is codegen this tree never shipped)
// is named "not the shipped mode … timings are not comparable"; an
// empty settings list is "unknown mode", also not comparable. Only a
// recorded clean build may claim "optimized (shipped mode …)".
// debug.ReadBuildInfo reports ok=true with an empty Settings slice
// for a binary built without recorded build settings, so ok alone
// never proves the shipped mode.
// The shipped instruction-set levels are the Go defaults (GOAMD64=v1,
// GOARM64=v8.0, and for the arches the Dockerfile's TARGETARCH can
// reach: GO386=sse2, GOARM=7, GORISCV64=rva20u64, GOPPC64=power8,
// GOMIPS/GOMIPS64=hardfloat — verified go1.27.4: a default build
// records exactly these, a shifted one the shifted value): the
// Dockerfile and Makefile builds pin the shipped levels explicitly
// (GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT=), so an ambient wider level
// or experiment in the builder's env cannot widen the shipped
// binary; a v2/v3, a softfloat GO386, a GOARM=5, a rva22u64/power9
// build or an arm64 level above v8.0 is a different build measured
// on different code. s390x/loong64/wasm record no level key at all.
package buildinfo

import (
	"fmt"
	"runtime"
	"runtime/debug"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
)

// RaceEnabled reports whether this binary was built with the race
// detector. It is a compile-time fact of the build, not a runtime
// setting: a -race build of the same sources behaves (and times)
// differently from the shipped build.
func RaceEnabled() bool {
	return raceEnabled
}

// Shipped reports whether this binary records as the shipped mode:
// the same verdict String names ("optimized (shipped mode…)"),
// factored out so a metrics exposition can label its latency series
// with the mode its samples were timed in, beside the figures a gate
// or record reads, instead of only in the startup log. The verdict
// is computed once, like String's: build settings do not change
// after process start, and a metrics scrape was re-reading them on
// every exposition.
func Shipped() bool {
	shippedOnce.Do(func() {
		info, ok := readBuildInfo()
		var settings []debug.BuildSetting
		if info != nil {
			settings = info.Settings
		}
		shippedAtomic.Store(shippedVerdict(raceEnabled, ok, settings))
	})
	return shippedAtomic.Load()
}

var shippedOnce sync.Once

// shippedAtomic makes the shipped verdict's publication explicit:
// sync.Once already synchronizes the write before any Do return, so
// a plain bool would be race-free for Shipped callers, but the atomic
// keeps any future unlocked read (a metrics fast path) from
// reintroducing an unsynchronized read of the verdict.
var shippedAtomic atomic.Bool

// readBuildInfo shares the one ReadBuildInfo parse between Shipped
// and String: each had its own sync.Once but both called
// ReadBuildInfo, so the embedded build-info block was parsed twice
// (once per entry point) on first use. Build settings are immutable
// after process start, so a single shared read serves both.
func readBuildInfo() (*debug.BuildInfo, bool) {
	buildInfoOnce.Do(func() {
		v, ok := debug.ReadBuildInfo()
		buildInfoValue.Store(v)
		buildInfoOK.Store(ok)
	})
	return buildInfoValue.Load(), buildInfoOK.Load()
}

var (
	buildInfoOnce sync.Once
	// Value is nil exactly when OK is false, so callers guard on ok
	// (or nil) before dereferencing Settings/Main. Atomics make the
	// Once publication explicit for any future unlocked read.
	buildInfoValue atomic.Pointer[debug.BuildInfo]
	buildInfoOK    atomic.Bool
)

// shippedVerdict is the single shipped-mode rule: race, unreadable
// build info, or no recorded settings all deny it; only a clean
// recorded settings list of a non-race build claims it. String's
// mode text branches on the same predicate, so the line and the
// metrics label can never disagree.
func shippedVerdict(race, readable bool, settings []debug.BuildSetting) bool {
	if race || !readable || len(settings) == 0 {
		return false
	}
	for _, setting := range settings {
		if _, bad := nonShippedReason(setting.Key, setting.Value); bad {
			return false
		}
	}
	return true
}

// String returns one line naming the toolchain and build mode, for a
// version line or a log header. The -s -w / stripped fact is not
// recoverable from debug.ReadBuildInfo (it records settings, not
// linker symbol stripping), so it is not claimed here; the line names
// race mode, coverage instrumentation, the recorded -gcflags and the
// module version. A -cover build records -cover=true, so it is named
// instrumented rather than shipped even though optimization is on.
// A binary with no recorded build settings (ReadBuildInfo ok but an
// empty Settings slice) takes the unknown-mode branch, never the
// shipped claim. The line is computed once: build settings do not
// change after process start, so re-reading them was pure repeat work.
func String() string {
	stringOnce.Do(func() { stringAtomic.Store(buildString()) })
	if v := stringAtomic.Load(); v != nil {
		return v.(string)
	}
	return ""
}

var (
	stringOnce   sync.Once
	stringAtomic atomic.Value // holds string
)

func buildString() string {
	version := "devel"
	info, ok := readBuildInfo()
	if ok && info != nil && info.Main.Version != "" {
		version = info.Main.Version
	}
	var mode string
	switch {
	case raceEnabled:
		mode = "race-instrumented (not the shipped mode; timings are not comparable)"
	case !ok || len(info.Settings) == 0:
		mode = "unknown mode (no build settings recorded; not known to be the shipped mode)"
	default:
		mode = "optimized (shipped mode: no race detector)"
		// First recorded reason wins. Order is fixed so the line is
		// stable for a given build regardless of setting order.
		// nonShippedReason owns -cover too, so no second rule here
		// can drift from it.
		for _, setting := range info.Settings {
			if reason, bad := nonShippedReason(setting.Key, setting.Value); bad {
				mode = fmt.Sprintf("%s (not the shipped mode; timings are not comparable)", reason)
				break
			}
		}
	}
	return fmt.Sprintf("resembl-service build: go %s %s/%s %s; race=%v; module %s",
		runtime.Version(), runtime.GOOS, runtime.GOARCH, mode, raceEnabled, version)
}

// optimizationDisabled reports whether a recorded -gcflags value turns
// off optimization (-N), inlining (-l) or bounds checking (-B), or
// otherwise changes the code that runs (-spectre mitigations, and the
// -d subflags checkptr/disablenil that instrument unsafe.Pointer
// conversions or drop nil checks), for any package pattern
// ("all=-N -l", "-N", "example.com/pkg=-l"). All
// change the code that runs, so a timing from such a build is not a
// timing of the shipped build. The compiler also accepts a value on
// each flag ("-l=1" caps the inline budget, "-l=-1" disables inlining,
// "-N=true" disables optimization): the flag name is the field up to
// its first "=", so a valued form is judged by the same name. Only the
// package-pattern prefix is stripped, once: a valued flag's own "="
// must survive to be split off. A "=false" spelling still names the
// flag — fail-closed, as with -asan: whether the compiler reads it as
// off is toolchain wording the shipped builds never use. A -d field
// carries a comma-separated subflag list ("-d=checkptr,disablenil"),
// each entry optionally "name=value": checkptr at any level but 0
// instruments and disablenil at any spelling enables, so both fail
// closed above; a pure dump subflag (-d=astdump) stays clean.
func optimizationDisabled(gcflags string) bool {
	for _, field := range strings.Fields(gcflags) {
		// A field that does not lead with "-" carries a package
		// pattern ("all=-l=1", "example.com/pkg=-N"): drop up to its
		// first "=" only, so a valued flag's own "=" survives. A
		// dash-led field ("-l=1") has no pattern to drop.
		if !strings.HasPrefix(field, "-") {
			if _, flag, found := strings.Cut(field, "="); found {
				field = flag
			}
		}
		name, value, _ := strings.Cut(field, "=")
		if name == "-N" || name == "-l" || name == "-B" || name == "-spectre" {
			return true
		}
		if name == "-d" {
			for _, sub := range strings.Split(value, ",") {
				subName, subValue, hasValue := strings.Cut(sub, "=")
				switch subName {
				case "checkptr":
					// "checkptr=0" is the toolchain's own spelling
					// for the instrumentation off; every other
					// recorded form instruments.
					if !hasValue || subValue != "0" {
						return true
					}
				case "disablenil":
					return true
				}
			}
		}
	}
	return false
}

// nonShippedReason names why a recorded build setting makes this build
// not the shipped mode, if it does. Settings with no recorded value
// (a value-less "-asan"/"-race" survives only as an empty value) still
// count: presence, not truthiness, is what matters for the boolean
// instrumentation flags. The go tool records "-asan=false" /
// "-cover=false" not at all (verified on go1.27.4), so a recorded
// instrumentation setting is an enabled one; a recorded "-race=false"
// is the one exception the go tool does emit. GOAMD64/GOARM64 must
// equal the shipped defaults (v1 / v8.0) exactly; unparseable levels
// are named rather than guessed. The other arches' level keys
// (GO386, GOARM, GORISCV64, GOPPC64, GOMIPS/GOMIPS64) must equal
// their shipped defaults exactly too (verified go1.27.4: a default
// GOARCH=386 build records GO386=sse2 and GO386=softfloat records
// softfloat; GOARM defaults to 7; GORISCV64 defaults to rva20u64;
// GOPPC64 to power8; GOMIPS/GOMIPS64 to hardfloat): the Dockerfile
// pins GOARCH only from TARGETARCH, so any of those arches can ship,
// and a softfloat/rva22/power9 build previously read as shipped.
// s390x/loong64/wasm record no level key, so nothing to name there.
// A recorded GOEXPERIMENT is named too:
// the go tool records it only when experiments are set (verified on
// go1.27.4: "-X:simd" in runtime.Version and "GOEXPERIMENT"="simd"
// in Settings, absent entirely in a default build), and the shipped
// builds set none, so any recorded value — simd, nosimd, or any
// other — is a build whose codegen is not the shipped one. A
// recorded -tags value selects different files, so it changes the
// code that runs too (verified on go1.27.4: the go tool records
// "-tags" only when a non-empty value is passed, and the shipped
// builds pass none). A recorded -buildmode other than the default
// "exe" (pie, c-archive, …) links a different artifact whose code
// runs under a different loader/codegen contract, so it is named
// too (verified on go1.27.4: a default build records "-buildmode"="exe"
// and -buildmode=pie records "pie"; the shipped builds pass none). A
// recorded CGO_ENABLED=1 is not the shipped mode: the deployment
// builds pin CGO_ENABLED=0 (Makefile and Dockerfile), so a
// dynamically linked cgo build runs the cgo resolver/net paths the
// shipped static build never takes and its timings are not
// comparable. Every other setting (-trimpath, -ldflags, …) leaves
// codegen unchanged and is ignored.
func nonShippedReason(key, value string) (string, bool) {
	switch key {
	case "-gcflags":
		if optimizationDisabled(value) {
			return fmt.Sprintf("unoptimized (-gcflags %s)", value), true
		}
	case "-asan":
		return "address-sanitizer-instrumented (-asan=true)", true
	case "-msan":
		return "memory-sanitizer-instrumented (-msan=true)", true
	case "-cover":
		if value != "false" {
			return "coverage-instrumented (-cover=true)", true
		}
	case "-race":
		// Defensive: race is a build tag too, so raceEnabled normally
		// wins above; a recorded -race=false (or empty) is not a race
		// build and must not misname a shipped build.
		if value == "true" {
			return "race-instrumented", true
		}
	case "GOAMD64":
		if levelDiffers(value, "v1") {
			return fmt.Sprintf("instruction-set level GOAMD64=%s (shipped level is v1)", value), true
		}
	case "GOARM64":
		if levelDiffers(value, "v8.0") {
			return fmt.Sprintf("instruction-set level GOARM64=%s (shipped level is v8.0)", value), true
		}
	case "GO386":
		if value != "sse2" {
			return fmt.Sprintf("instruction-set level GO386=%s (shipped level is sse2)", value), true
		}
	case "GOARM":
		if value != "7" {
			return fmt.Sprintf("instruction-set level GOARM=%s (shipped level is 7)", value), true
		}
	case "GORISCV64":
		if value != "rva20u64" {
			return fmt.Sprintf("instruction-set level GORISCV64=%s (shipped level is rva20u64)", value), true
		}
	case "GOPPC64":
		if value != "power8" {
			return fmt.Sprintf("instruction-set level GOPPC64=%s (shipped level is power8)", value), true
		}
	case "GOMIPS", "GOMIPS64":
		if value != "hardfloat" {
			return fmt.Sprintf("instruction-set level %s=%s (shipped level is hardfloat)", key, value), true
		}
	case "GOEXPERIMENT":
		if value != "" {
			return fmt.Sprintf("experiment build GOEXPERIMENT=%s (shipped builds record none)", value), true
		}
	case "-tags":
		if value != "" {
			return fmt.Sprintf("tagged build (-tags %s)", value), true
		}
	case "-buildmode":
		if value != "exe" {
			return fmt.Sprintf("link-mode build (-buildmode %s)", value), true
		}
	case "CGO_ENABLED":
		if value == "1" {
			return "cgo-enabled build (CGO_ENABLED=1; shipped builds pin CGO_ENABLED=0)", true
		}
	}
	return "", false
}

// levelDiffers reports whether an instruction-set level ("v3",
// "v8.2") is not exactly the shipped default ("v1", "v8.0"):
// numeric major, then minor. Above and below both differ — a
// below-default level (v0, v7.9) is still a different codegen than
// shipped, so its timings are not comparable either. An
// unparseable level reports true, so an unrecognized level
// is named not-shipped rather than silently read as the default.
func levelDiffers(level, shipped string) bool {
	major, minor, ok := parseLevel(level)
	if !ok {
		return true
	}
	shipMajor, shipMinor, _ := parseLevel(shipped)
	return major != shipMajor || minor != shipMinor
}

func parseLevel(level string) (major, minor int, ok bool) {
	rest, found := strings.CutPrefix(level, "v")
	if !found {
		return 0, 0, false
	}
	maj, min, hasMinor := strings.Cut(rest, ".")
	major, ok = atoiLevel(maj)
	if !ok {
		return 0, 0, false
	}
	if !hasMinor {
		return major, 0, true
	}
	minor, ok = atoiLevel(min)
	if !ok {
		return 0, 0, false
	}
	return major, minor, true
}

// atoiLevel parses one unsigned decimal level component. A sign is
// rejected rather than read numerically: strconv.Atoi parses "+2"
// and "-1", so "v8.-1" or "v-1" would parse as a level no toolchain
// emits and could match a shipped default numerically.
// An empty or non-digit component (and an overflowing one, via
// Atoi) is likewise unparseable, so levelDiffers names it not-shipped.
func atoiLevel(s string) (int, bool) {
	if s == "" {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	n, err := strconv.Atoi(s)
	if err != nil {
		return 0, false
	}
	return n, true
}
