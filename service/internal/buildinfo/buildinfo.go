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
// instrumentation, -gcflags -N/-l/-B/…, any -gcflags spelling whose
// recorded name is not a known diagnostic-only flag, a non-exe
// -buildmode such as pie) or on a different
// instruction-set level (GOAMD64/GOARM64 or any other arch's
// recorded level key — GO386, GOARM, GORISCV64, GOPPC64,
// GOMIPS/GOMIPS64, GOWASM — not exactly that arch's shipped default:
// below-default levels such as v0 are levels no shipped build
// takes either, so only the defaults are comparable — or any
// recorded GOEXPERIMENT — the shipped builds record none, so
// an experiment such as simd is codegen this tree never shipped) or
// under a non-shipped link (any -ldflags spelling outside the
// shipped -s/-w/-X/-linkmode=internal allow-list, or a recorded
// CGO_*FLAGS value) is named "not the shipped mode … timings are
// not comparable"; an
// empty settings list is "unknown mode", also not comparable. Only a
// recorded clean build may claim "optimized (shipped mode …)". A
// recorded -pgo, -asmflags, GOFIPS140 or DefaultGODEBUG is named
// too: a profile-guided build lays out hot code differently,
// assembler flags can pick different asm, a GOFIPS140 value built
// the FIPS module this tree never ships, and a go.mod godebug
// directive changes runtime behavior (verified go1.27.4: a -pgo
// build, an -asmflags build and a go.mod `godebug` line each
// record their key; a default build records none of them, and
// -pgo=off likewise records nothing). A recorded "-toolexec"
// names the wrapper the go tool ran in place of each toolchain
// program: the wrapper can inject flags the recorded -gcflags
// never shows (verified go1.27.4: a toolexec wrapper adding -N to
// every compile invocation timed unoptimized code while recording
// only GOAMD64=v1, so the shipped claim above would have credited
// it shipped without this case) or rewrite an invocation's
// arguments outright, so presence alone names it not-shipped
// however clean the recorded settings otherwise read.
// debug.ReadBuildInfo reports ok=true with an empty Settings slice
// for a binary built without recorded build settings, so ok alone
// never proves the shipped mode.
// The shipped instruction-set levels are the Go defaults (GOAMD64=v1,
// GOARM64=v8.0, and for the arches the Dockerfile's TARGETARCH can
// reach: GO386=sse2, GOARM=7, GORISCV64=rva20u64, GOPPC64=power8,
// GOMIPS/GOMIPS64=hardfloat, GOWASM=none recorded — verified
// go1.27.4: a default build
// records exactly these, a shifted one the shifted value): the
// Dockerfile and Makefile builds pin the shipped levels explicitly
// (GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT=), so an ambient wider level
// or experiment in the builder's env cannot widen the shipped
// binary; a v2/v3, a softfloat GO386, a GOARM=5, a rva22u64/power9
// build or an arm64 level above v8.0 is a different build measured
// on different code. s390x/loong64 record no level key at all;
// a default wasm build records none, a feature-enabled one records
// GOWASM.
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
// every exposition. The once is shared with String() (buildOnce):
// each entry point had its own Once but both scanned the same
// settings list for the same verdict, so the first String+Shipped
// pair paid the settings scan (and the per-setting classification)
// twice. One computation now serves both.
func Shipped() bool {
	buildOnce.Do(computeBuildMode)
	if snap := buildSnapshot.Load(); snap != nil {
		return snap.shipped
	}
	// Unreachable while buildOnce.Do above stores the snapshot (Do
	// runs its func before returning, and the func always stores),
	// but a bare false here would read as a computed not-shipped
	// beside a line nobody can name: fail closed the same way.
	return false
}

// computeBuildMode is the one buildOnce body behind both Shipped and
// String: it scans the recorded settings once, publishes the verdict,
// and renders the line from that same scan's first non-shipped reason
// (previously the verdict scan and the line's reason scan each walked
// the settings list and re-classified every setting).
func computeBuildMode() {
	info, ok := readBuildInfo()
	var settings []debug.BuildSetting
	if info != nil {
		settings = info.Settings
	}
	// One scan: the first bad setting's reason both decides the
	// verdict (shipped only when readable, non-empty and reason-free,
	// race aside) and names a non-shipped line, so neither the verdict
	// nor the line re-walks the settings list.
	reason := ""
	if !raceEnabled && ok && info != nil {
		reason = firstNonShippedReason(settings)
	}
	shipped := !raceEnabled && ok && len(settings) > 0 && reason == ""
	// Publish line and verdict as ONE atomic snapshot, not two:
	// storing stringAtomic then shippedAtomic (the previous shape)
	// still tore under concurrent String/Shipped — a reader could
	// load the old line beside the new verdict, or a metrics fast
	// path could read Shipped()=true before String() stored its
	// line at all (the old line-then-verdict order only guaranteed
	// that for a reader who sampled the line AFTER the verdict; the
	// cross-polarity pair (new verdict, empty line) remained
	// observable to any caller sampling in the opposite order, and
	// pinning both orders in tests left that window untestable).
	// One pointer whose pointee carries both fields makes the pair
	// atomic in either sampling order, exactly as
	// buildInfoSnapshot carries (info, ok) above.
	buildSnapshot.Store(&buildReading{
		line:    buildStringWith(info, ok, shipped, reason),
		shipped: shipped,
	})
}

var buildOnce sync.Once

// buildReading is the one published (line, verdict) pair.
type buildReading struct {
	line    string
	shipped bool
}

// buildSnapshot publishes computeBuildMode's result atomically with
// its verdict: a reader loading one pointer sees the line and the
// verdict computed from the same scan, never one from this
// computation beside the other from a previous (or not-yet) one.
var buildSnapshot atomic.Pointer[buildReading]

// readBuildInfo shares the one ReadBuildInfo parse between Shipped
// and String: each had its own sync.Once but both called
// ReadBuildInfo, so the embedded build-info block was parsed twice
// (once per entry point) on first use. Build settings are immutable
// after process start, so a single shared read serves both. The pair
// is one atomic snapshot, not two atomics: storing value and ok in
// separate atomics let a reader interleave between the stores and
// observe a torn (info, ok) pair — (nil, true) or (info, false) —
// and a future unlocked fast-path read would act on that torn pair
// (naming an unreadable build shipped, or dropping a readable one).
// One pointer whose pointee carries ok makes the pair atomic.
func readBuildInfo() (*debug.BuildInfo, bool) {
	buildInfoOnce.Do(func() {
		v, ok := debug.ReadBuildInfo()
		buildInfoSnapshot.Store(&buildInfoReading{info: v, ok: ok})
	})
	snap := buildInfoSnapshot.Load()
	return snap.info, snap.ok
}

type buildInfoReading struct {
	info *debug.BuildInfo
	ok   bool
}

var (
	buildInfoOnce sync.Once
	// info is nil exactly when ok is false, so callers guard on ok
	// (or nil) before dereferencing Settings/Main. The atomic makes
	// the Once publication explicit for any future unlocked read,
	// and the single pointee makes (info, ok) one snapshot.
	buildInfoSnapshot atomic.Pointer[buildInfoReading]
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
	return firstNonShippedReason(settings) == ""
}

// firstNonShippedReason returns the name of the first recorded setting
// that makes this build not the shipped mode, or "" when none does
// (every bad verdict in nonShippedReason names a non-empty reason, so
// the empty string is exactly "no bad setting").
func firstNonShippedReason(settings []debug.BuildSetting) string {
	for _, setting := range settings {
		if reason, bad := nonShippedReason(setting.Key, setting.Value); bad {
			return reason
		}
	}
	return ""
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
	// Settings scan + line build happen once in buildOnce (shared
	// with Shipped, via computeBuildMode): the verdict this line
	// branches on is the same snapshot Shipped() reads, so the line
	// and the metrics label can never disagree.
	buildOnce.Do(computeBuildMode)
	if snap := buildSnapshot.Load(); snap != nil {
		return snap.line
	}
	// Unreachable while buildOnce.Do above stores the snapshot (Do
	// runs its func before returning, and the func always stores),
	// but a bare "" here would read as no mode named at all beside a
	// timed figure: name the refusal so a reader cannot credit it
	// shipped.
	return "resembl-service build: unknown mode (no build settings recorded; not known to be the shipped mode); race=false; module devel"
}

// buildStringWith renders the one startup line from an already-read
// build info, the already-computed shipped verdict, and that same
// computation's first non-shipped reason ("" for a shipped build);
// the verdict and reason are never recomputed here, so the boolean
// and the named reason cannot disagree.
func buildStringWith(info *debug.BuildInfo, ok bool, shipped bool, reason string) string {
	version := "devel"
	if ok && info != nil && info.Main.Version != "" {
		version = info.Main.Version
	}
	var mode string
	switch {
	case raceEnabled:
		mode = "race-instrumented (not the shipped mode; timings are not comparable)"
	case !ok || info == nil || len(info.Settings) == 0:
		mode = "unknown mode (no build settings recorded; not known to be the shipped mode)"
	case shipped:
		mode = "optimized (shipped mode: no race detector)"
	default:
		// Not shipped with readable settings: name the first
		// recorded reason ("-cover" included -- nonShippedReason
		// owns it, so no second rule here can drift from it), as
		// recovered by the shared verdict scan. The fallback text
		// names the refusal, never the shipped claim: reaching here
		// with shipped=false and no recorded reason means the scans
		// disagreed, and crediting the shipped mode would pass a
		// wrong-mode figure as shipped.
		mode = "unknown mode (no build settings recorded; not known to be the shipped mode)"
		if reason != "" {
			mode = fmt.Sprintf("%s (not the shipped mode; timings are not comparable)", reason)
		}
	}
	return fmt.Sprintf("resembl-service build: go %s %s/%s %s; race=%v; module %s",
		runtime.Version(), runtime.GOOS, runtime.GOARCH, mode, raceEnabled, version)
}

// optimizationDisabled reports whether a recorded -gcflags value
// changes the code that runs versus the shipped build, for any
// package pattern ("all=-N -l", "-N", "example.com/pkg=-l"). All
// such values change the code that runs, so a timing from such a
// build is not a timing of the shipped build. The rule is
// allow-list, fail-closed: a flag name is clean only when it is a
// known diagnostic-only spelling (a dump/debug print, or the
// toolchain's own off-spelling of a -d check) or a benign
// concurrency setting (-c); any other name — -N/-l/-B/-spectre,
// -wb, -smallframes, -clobberdead/-clobberdeadreg, -e, or a -d
// subflag that alters codegen (softfloat, loopvar, tailcall,
// escapealiascheck, rangefunccheck, libfuzzer, …) — fails closed.
// The compiler also accepts a value on each flag ("-l=1" caps the
// inline budget, "-l=-1" disables inlining, "-N=true" disables
// optimization): the flag name is the field up to its first "=", so
// a valued form is judged by the same name. A separate-word value
// ("-c 4", recorded verbatim like "-c=4" — verified go1.27.4) is
// judged with its next field, as externalLink judges a
// space-separated -linkmode. Only the package-pattern
// prefix is stripped, once: a valued flag's own "=" must survive to
// be split off. A "=false" spelling still names the flag —
// fail-closed, as with -asan: whether the compiler reads it as off
// is toolchain wording the shipped builds never use. A -d field
// carries a comma-separated subflag list ("-d=checkptr,disablenil"),
// each entry optionally "name=value": checkptr at any level but 0
// instruments and disablenil at any spelling enables, so both fail
// closed; a pure dump subflag (-d=astdump) stays clean. Verified
// go1.27.4: "-d=softfloat", "-wb=false", "-d=loopvar=0",
// "-smallframes", "-d=gcstart=64" and "-clobberdead" all build and
// record verbatim, and softfloat/wb/loopvar/smallframes/clobberdead
// change emitted code, so each must fail closed; gcstart is a heap
// knob, not codegen, and its "-d=gcstart=64" spelling stays clean
// only because it carries an explicit numeric value (see
// gcflagClean). A future -d subflag this list does not know fails
// closed until it is classified — the cost is a false "not shipped"
// on a new diagnostic flag, never a shipped claim on new codegen.
func optimizationDisabled(gcflags string) bool {
	fields := strings.Fields(gcflags)
	for i, field := range fields {
		// Hoisted verbatim per iteration: flagName(field) is judged
		// up to three times below (-d, -wb, gcflagClean's name via
		// its own Cut) and whether the field carries "=" is tested
		// for the -d/-wb separate-word lanes. Both are pure facts
		// of this field, fixed for the iteration, so computing them
		// once removes repeat scans of the same string with no
		// verdict change (pinned by the buildinfo_mode cases for
		// -c/-d/-wb valued, bare and separate-word spellings).
		name := flagName(field)
		// "=" of the stripped flag, not the raw field: after the
		// pattern cut below, a valued flag's own "=" survives, so
		// "all=-d=astdump" reads hasEq=true exactly as the old
		// in-loop Contains(stripped field) did.
		hasEqField := strings.Contains(field, "=")
		// A field that does not lead with "-" carries a package
		// pattern ("all=-l=1", "example.com/pkg=-N"): drop up to its
		// first "=" only, so a valued flag's own "=" survives. A
		// dash-led field ("-l=1") has no pattern to drop. A bare
		// value field left by a separate-word flag ("4" after "-c")
		// carries no "=" to strip and is judged with its flag
		// below, never on its own.
		if !strings.HasPrefix(field, "-") {
			if _, flag, ok := strings.Cut(field, "="); ok {
				field = flag
				name = field
				if beforeEq, _, hasEq := strings.Cut(field, "="); hasEq {
					name = beforeEq
					hasEqField = true
				} else {
					hasEqField = false
				}
			} else if i > 0 && isSeparateWordValue(fields[i-1]) {
				// Separate-word values ("4" after "-c", "false"
				// after bare "-wb") are judged with their flag
				// on that flag's own iteration, never alone.
				// The bare-"-wb" branch carries the no-"=" guard
				// so a valued "-wb=" field's following token is
				// never skipped as its separate-word value.
				continue
			}
		}
		// Separate-word -d ("-d checkptr", recorded verbatim --
		// verified go1.27.4): judged with its next field as one
		// flag, exactly as "-c 4" is, so a bare "-d" followed by a
		// codegen subflag cannot pass as no flag at all. The value
		// field is skipped on the next iteration by the branch
		// above, extended to -d for exactly this shape.
		if name == "-d" && !hasEqField &&
			i+1 < len(fields) && !strings.HasPrefix(fields[i+1], "-") {
			if !gcflagClean(field + "=" + fields[i+1]) {
				return true
			}
			continue
		}
		// Separate-word -wb ("-wb false"): the compiler reads
		// -wb as a boolean, so the next field is its value, not a
		// separate flag (a trailing "false" is never a package
		// pattern). gcflagClean allows only the bare valueless
		// "-wb", so a following value field must fail closed
		// exactly as "-wb=false" does; judging the bare "-wb"
		// clean here read a barrier-off build as shipped while
		// the following "false" was skipped as -wb's value
		// above -- the same spelling through the glued lane was
		// already named. A trailing "-wb" with no value field
		// stays clean (the shipped barrier stays on).
		if name == "-wb" && !hasEqField &&
			i+1 < len(fields) && !strings.HasPrefix(fields[i+1], "-") {
			return true
		}
		if !gcflagClean(field) {
			// "-c" takes its value as the next field ("-c 4"): the
			// bare flag judged alone would fail closed on a clean
			// build, so a following value field makes it clean
			// exactly as "-c=4" is. A trailing "-c" with no value
			// field still fails closed; "-c" followed by another
			// flag is likewise no value.
			if field == "-c" && i+1 < len(fields) && !strings.HasPrefix(fields[i+1], "-") {
				if n, ok := concurrencyValue(fields[i+1]); ok && n >= 1 {
					continue
				}
			}
			return true
		}
	}
	return false
}

// isSeparateWordValue reports whether prev is a separate-word
// flag whose following bare field is its value ("-c"/"-d" always,
// bare "-wb" only when it carries no "="), exactly the branch
// optimizationDisabled inlined per bare field. Hoisted so the
// previous field's flagName and "=" test run once per bare field
// instead of up to three times; verdict identical, pinned by the
// -c/-d/-wb separate-word cases in buildinfo_mode_test.go.
func isSeparateWordValue(prev string) bool {
	prevName := flagName(prev)
	if prevName == "-c" || prevName == "-d" {
		return true
	}
	return prevName == "-wb" && !strings.Contains(prev, "=")
}

// flagName returns field with any package pattern stripped (the
// text after its first "=" when it does not lead with "-"), as
// optimizationDisabled strips it inline. The separate-word
// helper below shares this one strip so its per-field verdict
// cannot drift from the loop's.
func flagName(field string) string {
	if !strings.HasPrefix(field, "-") {
		if _, flag, ok := strings.Cut(field, "="); ok {
			return flag
		}
	}
	return field
}

// gcflagClean reports whether one recorded -gcflags field (package
// pattern already stripped) is a known diagnostic-only spelling.
// The allow-list is the fail-closed half of optimizationDisabled:
// any name not listed here — including a future compiler flag —
// is judged codegen-changing. -c is build concurrency, not codegen.
// A -d subflag is clean only when listed below as dump-only, or
// when it is checkptr at a zero numeric level (the toolchain's
// off-spelling) or gcstart with an explicit numeric value (a
// heap-size knob, verified
// go1.27.4); every other -d subflag fails closed.
func gcflagClean(field string) bool {
	name, value, hasValue := strings.Cut(field, "=")
	switch name {
	case "-wb":
		// The compiler reads -wb as a boolean (verified
		// go1.27.4: "-wb=true" builds, "-wb=1" is rejected --
		// "invalid boolean value \"1\""), so the only clean
		// spelling is the bare "-wb" with no value at all, which
		// leaves the shipped default barrier on. Every valued
		// spelling fails closed ("-wb=false" drops the barrier,
		// "-wb=true"/"-wb=on" name the on state, "-wb=off" is the
		// barrier off under a name that reads like on): a
		// barrier-touching build must never be credited shipped
		// on spelling alone. This mirrors the -d=wb removal from
		// diagnosticDebugSubflags: the same barrier knob judged
		// consistently under both spellings.
		return !hasValue
	case "-c":
		// The compiler reads -c as an integer of at least 1
		// ("-c=0"/"-c=abc" are rejected), so only that numeric
		// spelling is the clean concurrency knob; any other
		// recorded value fails closed rather than reading clean
		// on presence alone. The value is parsed by
		// concurrencyValue (the compiler flag parser's base-0
		// integer), not intValue: -c is a standard flag while
		// the -d values intValue serves are hand-parsed decimal.
		n, ok := concurrencyValue(value)
		return hasValue && ok && n >= 1
	case "-d":
		if !hasValue || value == "" {
			return false
		}
		for _, sub := range strings.Split(value, ",") {
			if !debugSubflagClean(sub) {
				return false
			}
		}
		return true
	}
	return false
}

// debugSubflagClean classifies one comma-separated -d entry. Dump /
// print-only subflags (verified against go1.27.4 `go tool compile
// -d help`: astdump, and the *hash/*dump print family that only
// reports) stay clean; checkptr at a zero numeric level stays
// clean; gcstart with a numeric value stays clean (heap knob).
// Everything else — softfloat,
// loopvar/loopvarhash, tailcall, escapealiascheck, rangefunccheck,
// libfuzzer, pgodevirtualize/pgoinline/alignhot, wrapglobalmapctl,
// converthash/fmahash (hash values for use in debugging changes to
// platform-dependent float-to-int conversion / multiply-add use:
// the hash is a report, not codegen, so they stay clean below even
// though the first names a float conversion), the inliner knobs
// (inlbudgetslack/inlscoreadj expand or re-score the inline budget,
// inlfuncswithclosures/inlstaticinit allow inlining the shipped
// build does not — verified: their help text names a codegen
// permission, not a report, so even the default-valued spelling is
// a different codegen until classified print-only),
// variablemakethreshold (stack-allocation threshold), and any
// unknown subflag — fails closed. wb is likewise absent: as a -d
// subflag ("-d=wb", verified go1.27.4) it prints write-barrier
// information, but the same knob as a top-level -wb flag disables
// the barrier ("-wb=false"), and buildinfo must never credit a
// barrier-touching build shipped on the spelling alone (only the
// bare valueless "-wb" is clean, judged by the top-level -wb
// case in gcflagClean below). interfacecycles is
// likewise absent:
// it allows anonymous interface cycles, a check the shipped
// build runs, so a build permitting them is not the shipped
// codegen even where no cycle is present.
func debugSubflagClean(sub string) bool {
	subName, subValue, hasValue := strings.Cut(sub, "=")
	switch subName {
	case "checkptr":
		// The compiler reads the level numerically and emits
		// instrumentation only at level >= 1 (ShouldCheckPtr:
		// Checkptr >= level, checked at levels 1 and 2), so every
		// non-positive level ("checkptr=0", "checkptr=00",
		// "checkptr=-0", "checkptr=-1") is the off spelling;
		// judging "-1" by != 0 named a build whose object is
		// byte-identical to checkptr=0 as instrumented. An
		// unparseable or overflowing value fails closed.
		n, ok := intValue(subValue)
		return hasValue && ok && n <= 0
	case "gcstart":
		// Clean only with an explicit numeric value, as the
		// compiler reads it: a present-but-unparseable value
		// ("gcstart=abc", an overflowing one) fails closed
		// rather than reading clean on presence alone.
		_, ok := intValue(subValue)
		return hasValue && ok
	case "simd":
		// Print-only (verified go1.27.4 `go tool compile -d
		// help`: "print information about simd analysis and
		// code transformation"; a `-d=simd` build's code is
		// identical to a plain build's, while GOEXPERIMENT=simd
		// is the experiment that enables autovectorization and
		// is named separately). The compiler reads the value
		// numerically (verified go1.27.4: "-d=simd=0"/"=1"/"=2"/
		// "=-1" build and record verbatim, "-d=simd=foo"/"="/"=
		// true" are rejected as "invalid debug value simd"), so
		// a numeric level stays clean and any other valued
		// spelling fails closed rather than reading clean on
		// the name alone, as gcstart does. Judged here, not in
		// diagnosticDebugSubflags, so the valued lane cannot
		// ride the bare-name allow-list.
		if !hasValue {
			return true
		}
		_, ok := intValue(subValue)
		return ok
	}
	if diagnosticDebugSubflags[subName] {
		return true
	}
	return false
}

// diagnosticDebugSubflags are the -d subflags that only print or
// dump compiler state, classified against go1.27.4 `go tool compile
// -d help` (each entry's help text is a print/dump/hash/debug
// report, not a codegen switch): they do not change emitted code.
// A subflag not in this set fails closed in debugSubflagClean until
// it is classified here. checkptr/gcstart are handled in
// debugSubflagClean itself (off-spelling / heap knob), so they are
// not repeated here.
//
// The classification is by effect, not by help text. Measured on
// verified go1.27.4 -a builds (address-normalized objdump
// mnemonic stream against the shipped baseline): most entries
// here are instruction-identical, but dumpinlcallsitescores
// grows the stream (149709 -> 150084 lines: the inliner score
// dump alters inlining decisions), and dumpinlfuncprops,
// escapemutationscalls, literalallochash, the mergelocals*
// family, variablemakehash, wrapglobalmapdbg and maxshapelen
// are knob-shaped (pass toggles and stencil limits whose help
// text happens to contain a dump verb) that this corpus never
// provoked into different code. maxshapelen is a size limit, not
// a report. An allow-listed build carrying dumpinlcallsitescores
// was named shipped, so a figure timed in that grown code could
// be quoted as the shipped mode's; the knob-shaped entries fail
// closed with it until a corpus that exercises their pass proves
// them instruction-identical. Re-admit one only with that proof.
var diagnosticDebugSubflags = map[string]bool{
	"abiwrap":       true,
	"append":        true,
	"astdump":       true,
	"closure":       true,
	"converthash":   true,
	"defer":         true,
	"dumpptrs":      true,
	"dwarfinl":      true,
	"escapealias":   true,
	"escapedebug":   true,
	"export":        true,
	"fipshash":      true,
	"fmahash":       true,
	"gcadjust":      true,
	"gccheck":       true,
	"gcprog":        true,
	"gossahash":     true,
	"locationlists": true,
	"nil":           true,
	"panic":         true,
	"pctab":         true,
	"pgodebug":      true,
	"pgohash":       true,
	"reshape":       true,
	"shapify":       true,
	"simd":          true,
	"slice":         true,
	"staticcopy":    true,
	"syncframes":    true,
	"typeassert":    true,
}

// externalLink reports whether a recorded -ldflags value names a
// non-shipped link. Shipped builds pass only "-s -w" (and an -X value
// changes a string, not codegen), so the allow-list is fail-closed
// like gcflagClean: -s/-w (with their "=false" off-spellings, which
// only restore symbols/DWARF -- never codegen), -X with its value in
// either spelling, and -linkmode=internal stay clean; every other
// linker flag (external linkmode, -extld*, -linkshared, -funcalign,
// -randlayout, -k, -bindnow, -asan/-msan/-race at the link, layout
// knobs like -T/-D/-R/-E/-H/-I/-L) names a different link whose
// timings are not comparable (verified go1.27.4: each records
// verbatim in -ldflags). A double-dash spelling names the same flag
// (the linker accepts "--linkmode=external", verified go1.27.4:
// "--linkmode=internal" builds and records verbatim), so every
// leading dash is stripped before judging — TrimPrefix once left
// "--linkmode=internal" as "-linkmode" after re-adding one dash,
// which still matched only by accident for the valued form while
// "--linkmode internal" read as a second flag. The check is by flag
// name (up to "="), matching gcflagClean, so a valued
// "-linkmode=external" and a space-separated "-linkmode external"
// are both caught; separate-word values of allow-listed flags that
// take one (-X's definition, -linkmode's mode) are judged with their
// flag and skipped together, never as flags of their own, so an -X
// payload merely containing flag-shaped bytes cannot misname the
// build (and a payload hiding a real flag after -X is -X's value,
// not a linker flag, exactly as the linker reads it). A bare "-X"
// with no following definition still names a non-shipped link: the
// linker refuses it ("flag needs an argument"), so a recorded bare
// "-X" cannot be the shipped -X spelling — judging it clean read a
// truncated record as shipped.
func externalLink(ldflags string) bool {
	fields := strings.Fields(ldflags)
	for i := 0; i < len(fields); i++ {
		field := fields[i]
		name, value, hasEq := strings.Cut(field, "=")
		if !hasEq {
			name = field
		}
		// Judge the dash-stripped name without rebuilding it as
		// "-" + name per field: TrimLeft yields a subslice of the
		// field, and the switch cases are bare names. The extra
		// dash in the old form allocated a fresh string per field
		// and every case compared against it; verdict identical
		// (pinned by the -ldflags cases in buildinfo_mode_test.go,
		// double-dash spellings included).
		name = strings.TrimLeft(name, "-")
		switch name {
		case "linkmode":
			if hasEq {
				// An empty recorded value ("-linkmode=") names
				// no linkmode at all: fail closed and name it
				// rather than read it as the internal default.
				if value != "internal" {
					return true
				}
				continue
			}
			if i+1 < len(fields) {
				if fields[i+1] != "internal" {
					return true
				}
				i++
				continue
			}
			return true
		case "s", "w":
			// Stripping on, or its "=false" off-spelling restoring
			// symbols/DWARF: neither changes emitted code.
			continue
		case "X":
			if hasEq {
				continue
			}
			// "-X def" carries its definition as the next field;
			// it is -X's value, never a linker flag of its own.
			// Skip it together so a flag-shaped payload cannot
			// misname (or hide) the next real flag.
			if i+1 < len(fields) {
				i++
				continue
			}
			return true
		}
		// A bare value field is never a flag: it is the separate-word
		// value of the flag before it (already judged above, e.g.
		// "-X def" or the clean "-linkmode internal" — both now
		// skipped with their flag, so this only covers a value the
		// skip above did not consume).
		if !strings.HasPrefix(field, "-") {
			continue
		}
		return true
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
// (GO386, GOARM, GORISCV64, GOPPC64, GOMIPS/GOMIPS64, GOWASM) must
// equal their shipped defaults exactly too (verified go1.27.4: a
// default GOARCH=386 build records GO386=sse2 and GO386=softfloat
// records softfloat; GOARM defaults to 7; GORISCV64 defaults to
// rva20u64; GOPPC64 to power8; GOMIPS/GOMIPS64 to hardfloat; a
// default js/wasm build records no GOWASM and
// GOWASM=satconv,signext records "satconv,signext"): the Dockerfile
// pins GOARCH only from TARGETARCH, so any of those arches can ship,
// and a softfloat/rva22/power9 build previously read as shipped.
// s390x/loong64 record no level key, so nothing to name there.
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
// comparable. A recorded -compiler other than "gc" is a different
// compiler. A recorded -ldflags naming an external link
// (-linkmode=external, -extld/…) is a different link; a shipped
// "-s -w" / -X value is not. A recorded "-pgo" names a
// profile-guided build (hot layout/inlining chosen from a profile
// the shipped builds never apply), a recorded "-asmflags" passed
// flags to the assembler, a recorded "DefaultGODEBUG" carries
// go.mod godebug directives that change runtime behavior the
// shipped go.mod does not set, and a recorded "-toolexec" or
// "GOFIPS140" names a wrapper run in place of each toolchain
// program (which can inject flags the recorded -gcflags never
// shows, or rewrite arguments outright) or a FIPS module build
// this tree never ships (verified go1.27.4; see the package
// doc). Every other setting (-trimpath, …) leaves codegen
// unchanged and is ignored.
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
		// Only the exact recorded "false" is clean (the go tool
		// records "-cover=false" not at all, verified go1.27.4, so
		// a recorded clean spelling is already unusual): empty,
		// "true", "0" and any unclassified spelling all name the
		// instrumented mode rather than guess clean or instrumented.
		if value != "false" {
			return "coverage-instrumented (-cover=true)", true
		}
	case "-race":
		// Defensive: race is a build tag too, so raceEnabled normally
		// wins above; a recorded -race=false (or empty) is not a race
		// build and must not misname a shipped build. Only the exact
		// recorded spellings the go tool emits ("true"/"false", plus
		// empty for a value-less record) are evidence either way: any
		// other spelling ("True", "1", "TRUE") is a flag the scan
		// cannot classify, so fail closed and name it rather than
		// read it as clean.
		if value == "true" {
			return "race-instrumented", true
		}
		if value != "" && value != "false" {
			return fmt.Sprintf("race-instrumented (-race=%s; recorded value not classified)", value), true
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
		// The go tool records GOARM verbatim (GOARM=07 records
		// "07"), and the level is numeric, so the padded spelling
		// of the shipped level is the shipped level; an
		// unparseable value fails closed via atoiLevel.
		if n, ok := atoiLevel(value); !ok || n != 7 {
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
	case "GOWASM":
		// The go tool records GOWASM only when features are set
		// (verified go1.27.4: GOWASM=satconv,signext records
		// "satconv,signext"; a default js/wasm build records no
		// GOWASM): any recorded value enables wasm extensions the
		// shipped builds never use.
		if value != "" {
			return fmt.Sprintf("instruction-set level GOWASM=%s (shipped builds enable none)", value), true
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
		// Shipped builds pin CGO_ENABLED=0. Only the exact recorded
		// "0" is that build: "1" is named as before, and any other
		// recorded value ("1 ", "true") is a spelling the scan
		// cannot classify as the pinned 0, so fail closed on it
		// too rather than read it as the shipped static build.
		if value == "1" {
			return "cgo-enabled build (CGO_ENABLED=1; shipped builds pin CGO_ENABLED=0)", true
		}
		if value != "0" {
			return fmt.Sprintf("cgo-enabled build (CGO_ENABLED=%s; shipped builds pin CGO_ENABLED=0)", value), true
		}
	case "-compiler":
		// A default build records "-compiler"="gc" (verified
		// go1.27.4); anything else (gccgo, …) is a different
		// compiler, so its figures are not comparable.
		if value != "gc" {
			return fmt.Sprintf("compiler build (-compiler %s; shipped builds use gc)", value), true
		}
	case "-ldflags":
		if externalLink(value) {
			return fmt.Sprintf("non-shipped-link build (-ldflags %s)", value), true
		}
	case "CGO_CFLAGS", "CGO_CPPFLAGS", "CGO_CXXFLAGS", "CGO_LDFLAGS":
		// Recorded only on a cgo build (a CGO_ENABLED=0 build records
		// none of these alongside CGO_ENABLED=0 -- verified
		// go1.27.4), and a non-empty value passes flags to the C
		// compiler/linker that change the code that runs, so a timing
		// from such a build is not a timing of the shipped build.
		// The empty recorded spellings stay clean: they are what a
		// default cgo build records, and CGO_ENABLED itself already
		// names every cgo build not-shipped.
		if value != "" {
			return fmt.Sprintf("cgo-flag build (%s=%s; shipped builds pin CGO_ENABLED=0 and pass none)", key, value), true
		}
	case "-gccgoflags":
		// Recorded only under the gccgo compiler, whose -compiler
		// setting already names that build not-shipped; judged here
		// too so a recorded gccgoflags value never reads clean even
		// if the -compiler record is absent.
		return fmt.Sprintf("gccgo-flag build (-gccgoflags %s)", value), true
	case "-pgo":
		// Recorded only when a profile was applied ("-pgo=off" and
		// auto-with-no-default.pgo record nothing), so presence is
		// the verdict, value included only as the name.
		return fmt.Sprintf("profile-guided build (-pgo %s; shipped builds pass none)", value), true
	case "-asmflags":
		// Recorded only when flags were passed to the assembler;
		// the shipped builds pass none, and assembler flags can
		// select different asm, so presence names it not-shipped.
		return fmt.Sprintf("assembler-flag build (-asmflags %s; shipped builds pass none)", value), true
	case "-toolexec":
		// Recorded when the go tool ran a wrapper program in
		// place of each toolchain program; the shipped builds
		// pass none, and the wrapper can inject flags (e.g. -N
		// into every compile invocation) that the recorded
		// -gcflags never shows or rewrite an invocation's
		// arguments outright — verified go1.27.4: such a build
		// records only GOAMD64=v1 beside this key, so without
		// this case an unoptimized toolexec build reads shipped.
		// Presence is the verdict, value included only as the name.
		return fmt.Sprintf("toolexec build (-toolexec %s; shipped builds pass none)", value), true
	case "GOFIPS140":
		// Recorded only when a FIPS 140-3 module was built
		// (verified go1.27.4: GOFIPS140=inprocess records
		// GOFIPS140=v1.26.0 beside its -tags and DefaultGODEBUG
		// partners, which name it too); the shipped builds set
		// none, so any recorded value names a build this tree
		// never ships rather than guessing clean.
		return fmt.Sprintf("fips build (GOFIPS140=%s; shipped builds set none)", value), true
	case "DefaultGODEBUG":
		if value != "" {
			return fmt.Sprintf("godebug build (DefaultGODEBUG=%s; shipped go.mod sets none)", value), true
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

func parseLevel(level string) (major, minor int64, ok bool) {
	// The prefix is case-insensitive for the shipped level only in
	// effect: verified go1.27.4 builds GOAMD64=V1/V01 with codegen
	// instruction-identical to v1 (mnemonic stream equal), records
	// the spelling verbatim, and GOARM64=V8.0 is rejected outright.
	// Accepting "V" here therefore reads V1 as shipped while V2
	// still parses as major 2 and differs from v1; a V2 build's
	// codegen need not equal v2 (verified: its mnemonic stream
	// differs), so no wider folding is safe than this prefix.
	rest, found := strings.CutPrefix(level, "v")
	if !found {
		rest, found = strings.CutPrefix(level, "V")
	}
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

// concurrencyValue parses a -c value the way the compiler's flag
// parser reads it: strconv.ParseInt base 0 (the flag package's
// integer parsing), so every spelling the compiler accepts judges
// by the value it built with — decimal, 0x/0b/0o prefixes,
// leading-0 octal, digit underscores ("1_0"), and a leading sign
// (verified go1.27.4: -c=0x4, -c=0b101, -c=0o10, -c=1_0 and the
// separate-word "-c 0x4" all build and record verbatim, while
// -c=08 is rejected as invalid octal). Atoi (base 10) read the
// prefixed/underscored spellings as unparseable and named those
// clean-concurrency builds unoptimized, and read 08 as 8. The -d
// values keep intValue's base-10 parse instead: the compiler's
// hand-written -d parser rejects hex and underscore spellings
// (verified: -d=checkptr=0x0 and -d=gcstart=1_0 are invalid debug
// values), so sharing this parser would read a hex checkptr=0
// the compiler never accepted as the off spelling. bitSize 64
// (not 0, the platform int) keeps the verdict arch-independent:
// a value past int32 ("9999999999", which a 64-bit host's compiler
// accepts and records) reads clean here on a 32-bit reader too,
// instead of overflowing int and failing closed on that arch
// alone. Only a value past int64 errors, and its caller fails
// closed.
func concurrencyValue(s string) (int64, bool) {
	if s == "" {
		return 0, false
	}
	n, err := strconv.ParseInt(s, 0, 64)
	if err != nil {
		return 0, false
	}
	return n, true
}

// intValue parses one signed decimal integer the way the compiler
// reads a -d numeric value: an optional sign, then digits.
// strconv.Atoi accepts a leading sign, which the compiler accepts
// too (checkptr=-0 reads as level 0), so signed spellings are
// judged by their numeric value here, unlike atoiLevel level
// components, where a sign names a level no toolchain emits. An
// empty, non-digit or overflowing value is unparseable, so its
// caller fails closed. Parsed at bitSize 64 (ParseInt, not Atoi)
// so a value past int32 judges identically on every arch; the
// Atoi text above names the compiler's base-10 signed reading.
func intValue(s string) (int64, bool) {
	if s == "" {
		return 0, false
	}
	n, err := strconv.ParseInt(s, 10, 64)
	if err != nil {
		return 0, false
	}
	return n, true
}

// atoiLevel parses one unsigned decimal level component. A sign is
// rejected rather than read numerically: strconv.Atoi parses "+2"
// and "-1", so "v8.-1" or "v-1" would parse as a level no toolchain
// emits and could match a shipped default numerically.
// An empty or non-digit component (and an overflowing one, via
// Atoi) is likewise unparseable, so levelDiffers names it not-shipped.
// Parsed at bitSize 64 so a component past int32 compares against
// the shipped level identically on every arch instead of reading
// unparseable on a 32-bit reader alone.
func atoiLevel(s string) (int64, bool) {
	if s == "" {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	n, err := strconv.ParseInt(s, 10, 64)
	if err != nil {
		return 0, false
	}
	return n, true
}
