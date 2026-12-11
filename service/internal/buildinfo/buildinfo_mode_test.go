package buildinfo

import (
	"runtime/debug"
	"testing"
)

func TestShippedVerdictFailsClosedOnEmptySettings(t *testing.T) {
	clean := []debug.BuildSetting{{Key: "-trimpath", Value: "true"}}
	cases := []struct {
		name     string
		race     bool
		readable bool
		settings []debug.BuildSetting
		want     bool
	}{
		{"clean recorded build", false, true, clean, true},
		{"ok but no settings recorded", false, true, nil, false},
		{"unreadable build info", false, false, clean, false},
		{"race build", true, true, clean, false},
		{"recorded unoptimized setting", false, true, []debug.BuildSetting{{Key: "-gcflags", Value: "all=-N"}}, false},
	}
	for _, tc := range cases {
		if got := shippedVerdict(tc.race, tc.readable, tc.settings); got != tc.want {
			t.Errorf("%s: shippedVerdict race=%v readable=%v settings=%v = %v, want %v", tc.name, tc.race, tc.readable, tc.settings, got, tc.want)
		}
	}
}

// TestNonShippedReasonPinsFailClosedModeNaming pins the verdict the
// -version/startup line gives a timing: every recorded setting that
// changes the code that runs (or the instruction-set level it runs
// on) must be named not-the-shipped-mode, and a clean, default-level
// build must keep the shipped claim. A regression here reads an
// instrumented or differently-leveled build's figure as the shipped
// build's — the comparison §1/§6 forbids.
func TestNonShippedReasonPinsFailClosedModeNaming(t *testing.T) {
	cases := []struct {
		name string
		key  string
		val  string
		want bool
	}{
		{"clean gcflags empty", "-gcflags", "", false},
		{"clean gcflags benign", "-gcflags", "all=-c=1", false},
		{"clean gcflags debug dump only", "-gcflags", "all=-d=astdump", false},
		{"simd print flag stays clean", "-gcflags", "all=-d=simd", false},
		{"fmahash print flag stays clean", "-gcflags", "all=-d=fmahash", false},
		{"converthash print flag stays clean", "-gcflags", "all=-d=converthash", false},
		{"simd print beside softfloat still flagged", "-gcflags", "all=-d=simd,softfloat", true},
		{"goexperiment simd enables autovectorization named", "GOEXPERIMENT", "simd", true},
		{"checkptr instruments unsafe conversions", "-gcflags", "all=-d=checkptr", true},
		{"checkptr level 2", "-gcflags", "all=-d=checkptr=2", true},
		{"checkptr off spelling stays clean", "-gcflags", "all=-d=checkptr=0", false},
		{"checkptr padded zero level stays clean", "-gcflags", "all=-d=checkptr=00", false},
		{"checkptr padded one level named", "-gcflags", "all=-d=checkptr=01", true},
		{"disablenil drops nil checks", "-gcflags", "all=-d=disablenil", true},
		{"checkptr and disablenil comma list", "-gcflags", "all=-d=checkptr,disablenil", true},
		{"dump beside checkptr still flagged", "-gcflags", "all=-d=astdump,checkptr=1", true},
		{"softfloat forces soft-float code", "-gcflags", "all=-d=softfloat", true},
		{"wb off drops write barrier", "-gcflags", "all=-wb=false", true},
		{"wb on spelling fails closed", "-gcflags", "all=-wb=true", true},
		{"wb bare leaves shipped barrier clean", "-gcflags", "all=-wb", false},
		{"wb d-spelling fails closed on ambiguity", "-gcflags", "all=-d=wb", true},
		{"wb separate-word false stays flagged", "-gcflags", "all=-wb false", true},
		{"wb separate-word true stays flagged", "-gcflags", "all=-wb true", true},
		{"loopvar shared differs from default", "-gcflags", "all=-d=loopvar=0", true},
		{"loopvar default spelling still fails closed", "-gcflags", "all=-d=loopvar=1", true},
		{"tailcall changes emitted calls", "-gcflags", "all=-d=tailcall", true},
		{"smallframes changes stack layout", "-gcflags", "all=-smallframes", true},
		{"clobberdead changes stack codegen", "-gcflags", "all=-clobberdead", true},
		{"clobberdeadreg changes register codegen", "-gcflags", "all=-clobberdeadreg", true},
		{"escapealiascheck inserts validation", "-gcflags", "all=-d=escapealiascheck", true},
		{"rangefunccheck inserts checks", "-gcflags", "all=-d=rangefunccheck", true},
		{"libfuzzer instruments comparisons", "-gcflags", "all=-d=libfuzzer", true},
		{"pgodevirtualize changes devirtualization", "-gcflags", "all=-d=pgodevirtualize=1", true},
		{"pgoinline changes inlining", "-gcflags", "all=-d=pgoinline", true},
		{"pgoinlinebudget changes inline budget", "-gcflags", "all=-d=pgoinlinebudget=100", true},
		{"pgoinlinebudget valueless fails closed", "-gcflags", "all=-d=pgoinlinebudget", true},
		{"pgoinlinecdfthreshold changes inlining", "-gcflags", "all=-d=pgoinlinecdfthreshold=50", true},
		{"alignhot changes block layout", "-gcflags", "all=-d=alignhot", true},
		{"compressinstructions changes encoding", "-gcflags", "all=-d=compressinstructions", true},
		{"noopendefer disables open-coded defers", "-gcflags", "all=-d=noopendefer", true},
		{"nodeadlocals disables deadlocals pass", "-gcflags", "all=-d=nodeadlocals", true},
		{"mergelocals changes merging", "-gcflags", "all=-d=mergelocals", true},
		{"zerocopy changes conversions", "-gcflags", "all=-d=zerocopy", true},
		{"freeappend changes append codegen", "-gcflags", "all=-d=freeappend=2", true},
		{"wrapglobalmapctl stress changes codegen", "-gcflags", "all=-d=wrapglobalmapctl=1", true},
		{"inlbudgetslack default spelling fails closed", "-gcflags", "all=-d=inlbudgetslack=80", true},
		{"inlbudgetslack raised budget fails closed", "-gcflags", "all=-d=inlbudgetslack=500", true},
		{"inlscoreadj setting inliner scores fails closed", "-gcflags", "all=-d=inlscoreadj=panicPathAdj:-90", true},
		{"inlfuncswithclosures allows closure inlining", "-gcflags", "all=-d=inlfuncswithclosures", true},
		{"inlstaticinit allows static-init inlining", "-gcflags", "all=-d=inlstaticinit", true},
		{"interfacecycles allows cycles the shipped build rejects", "-gcflags", "all=-d=interfacecycles", true},
		{"variablemakethreshold allocation threshold fails closed", "-gcflags", "all=-d=variablemakethreshold=1", true},
		{"loopvarhash overrides loopvar fails closed", "-gcflags", "all=-d=loopvarhash=1", true},
		{"maxshapelen hash-string length stays clean", "-gcflags", "all=-d=maxshapelen=10", false},
		{"unknown d subflag fails closed", "-gcflags", "all=-d=nosuchsubflag", true},
		{"unknown gcflag fails closed", "-gcflags", "all=-nosuchflag", true},
		{"bare d fails closed", "-gcflags", "all=-d", true},
		{"gcstart heap knob with value stays clean", "-gcflags", "all=-d=gcstart=64", false},
		{"gcstart without value fails closed", "-gcflags", "all=-d=gcstart", true},
		{"gcstart non-numeric value fails closed", "-gcflags", "all=-d=gcstart=abc", true},
		{"gcstart overflowing value fails closed", "-gcflags", "all=-d=gcstart=999999999999999999999", true},
		{"concurrency with value stays clean", "-gcflags", "all=-c=4", false},
		{"concurrency zero value fails closed", "-gcflags", "all=-c=0", true},
		{"concurrency non-numeric value fails closed", "-gcflags", "all=-c=abc", true},
		{"concurrency separate-word value stays clean", "-gcflags", "all=-c 4", false},
		{"concurrency separate-word value unscoped stays clean", "-gcflags", "-c 4", false},
		{"concurrency separate-word then dump stays clean", "-gcflags", "all=-c 4 -d=astdump", false},
		{"concurrency without value fails closed", "-gcflags", "all=-c", true},
		{"concurrency separate-word zero fails closed", "-gcflags", "all=-c 0", true},
		{"concurrency separate-word non-numeric fails closed", "-gcflags", "all=-c abc", true},
		{"concurrency followed by flag fails closed", "-gcflags", "all=-c -N", true},
		{"concurrency hex value stays clean", "-gcflags", "all=-c=0x4", false},
		{"concurrency binary value stays clean", "-gcflags", "all=-c=0b101", false},
		{"concurrency octal-prefixed value stays clean", "-gcflags", "all=-c=0o10", false},
		{"concurrency underscore value stays clean", "-gcflags", "all=-c=1_0", false},
		{"concurrency separate-word hex value stays clean", "-gcflags", "all=-c 0x4", false},
		{"concurrency hex zero value fails closed", "-gcflags", "all=-c=0x0", true},
		{"concurrency invalid octal value fails closed", "-gcflags", "all=-c=08", true},
		{"concurrency overflowing value fails closed", "-gcflags", "all=-c=999999999999999999999", true},
		{"checkptr hex zero fails closed", "-gcflags", "all=-d=checkptr=0x0", true},
		{"gcstart hex value fails closed", "-gcflags", "all=-d=gcstart=0x40", true},
		{"dump beside softfloat still flagged", "-gcflags", "all=-d=astdump,softfloat", true},
		{"spectre mitigations change codegen", "-gcflags", "all=-spectre=all", true},
		{"unoptimized N", "-gcflags", "all=-N -l", true},
		{"unoptimized N only", "-gcflags", "all=-N", true},
		{"unoptimized l only", "-gcflags", "-l", true},
		{"pkg-scoped l", "-gcflags", "example.com/pkg=-l", true},
		{"bounds-check off", "-gcflags", "all=-B", true},
		{"bounds-check off with l", "-gcflags", "all=-B -l", true},
		{"unoptimized l budget 1", "-gcflags", "all=-l=1", true},
		{"unoptimized l disabled", "-gcflags", "all=-l=-1", true},
		{"unoptimized l budget 0", "-gcflags", "-l=0", true},
		{"unoptimized l budget 2 pkg-scoped", "-gcflags", "example.com/pkg=-l=2", true},
		{"unoptimized N valued", "-gcflags", "all=-N=true", true},
		{"unoptimized B valued", "-gcflags", "all=-B=1", true},
		{"asan true", "-asan", "true", true},
		{"asan recorded empty", "-asan", "", true},
		{"msan recorded", "-msan", "true", true},
		{"cover true", "-cover", "true", true},
		{"cover recorded empty", "-cover", "", true},
		{"cover false is recorded nowhere but must not misname", "-cover", "false", false},
		{"race true", "-race", "true", true},
		{"race false is not a race build", "-race", "false", false},
		{"goamd64 default", "GOAMD64", "v1", false},
		{"goamd64 v2", "GOAMD64", "v2", true},
		{"goamd64 v3", "GOAMD64", "v3", true},
		{"goamd64 v0 below default differs from shipped", "GOAMD64", "v0", true},
		{"goamd64 unparseable named", "GOAMD64", "bogus", true},
		{"goamd64 signed major named", "GOAMD64", "v-1", true},
		{"goamd64 plus major named", "GOAMD64", "v+1", true},
		{"goamd64 signed minor named", "GOAMD64", "v1.-1", true},
		{"goarm64 signed minor named", "GOARM64", "v8.-1", true},
		{"goarm64 empty minor named", "GOARM64", "v8.", true},
		{"goarm64 overflowing major named", "GOARM64", "v99999999999999999999999", true},
		{"goarm64 default", "GOARM64", "v8.0", false},
		{"goarm64 above", "GOARM64", "v8.2", true},
		{"goarm64 minor ten above lexicographically-below spelling", "GOARM64", "v8.10", true},
		{"goamd64 v10 above v1 numerically", "GOAMD64", "v10", true},
		{"goamd64 v1.0 is the shipped level spelled with minor", "GOAMD64", "v1.0", false},
		{"goamd64 v1.1 above shipped", "GOAMD64", "v1.1", true},
		{"goarm64 v8.00 is the shipped level with padded minor", "GOARM64", "v8.00", false},
		{"goarm64 three-component level unparseable named", "GOARM64", "v8.0.1", true},
		{"goarm64 major above", "GOARM64", "v9.0", true},
		{"goarm64 v8 spelling of v8.0 is the shipped level", "GOARM64", "v8", false},
		{"goarm64 below differs from shipped", "GOARM64", "v7.9", true},
		{"go386 default", "GO386", "sse2", false},
		{"go386 softfloat differs from shipped", "GO386", "softfloat", true},
		{"go386 empty named", "GO386", "", true},
		{"goarm default", "GOARM", "7", false},
		{"goarm padded default stays clean", "GOARM", "07", false},
		{"goarm 5 differs from shipped", "GOARM", "5", true},
		{"goarm 6 differs from shipped", "GOARM", "6", true},
		{"goriscv64 default", "GORISCV64", "rva20u64", false},
		{"goriscv64 rva22 differs from shipped", "GORISCV64", "rva22u64", true},
		{"goppc64 default", "GOPPC64", "power8", false},
		{"goppc64 power9 differs from shipped", "GOPPC64", "power9", true},
		{"gomips default", "GOMIPS", "hardfloat", false},
		{"gomips softfloat differs from shipped", "GOMIPS", "softfloat", true},
		{"gomips64 default", "GOMIPS64", "hardfloat", false},
		{"gomips64 softfloat differs from shipped", "GOMIPS64", "softfloat", true},
		{"goexperiment absent is not recorded", "GOEXPERIMENT", "", false},
		{"goexperiment simd named", "GOEXPERIMENT", "simd", true},
		{"goexperiment simd among others named", "GOEXPERIMENT", "arenas,simd", true},
		{"goexperiment nosimd named", "GOEXPERIMENT", "nosimd", true},
		{"goexperiment arenas named", "GOEXPERIMENT", "arenas", true},
		{"tags select different files", "-tags", "foo,bar", true},
		{"tags empty is recorded nowhere but must not misname", "-tags", "", false},
		{"buildmode default exe is the shipped link mode", "-buildmode", "exe", false},
		{"buildmode pie is a different link mode", "-buildmode", "pie", true},
		{"buildmode empty named not default", "-buildmode", "", true},
		{"trimpath clean", "-trimpath", "true", false},
		{"ldflags clean", "-ldflags", "-s -w", false},
		{"ldflags -X value clean", "-ldflags", "-X=example.com/pkg.var=hello", false},
		{"ldflags internal linkmode clean", "-ldflags", "-linkmode=internal", false},
		{"ldflags external linkmode named", "-ldflags", "-linkmode=external", true},
		{"ldflags external linkmode with -s -w named", "-ldflags", "-s -w -linkmode=external", true},
		{"ldflags space-separated external named", "-ldflags", "-linkmode external", true},
		{"ldflags space-separated internal clean", "-ldflags", "-linkmode internal", false},
		{"ldflags space internal after stripped flags clean", "-ldflags", "-s -w -linkmode internal", false},
		{"ldflags space internal before stripped flags clean", "-ldflags", "-linkmode internal -s -w", false},
		{"ldflags valueless linkmode named", "-ldflags", "-linkmode", true},
		{"ldflags empty linkmode value named", "-ldflags", "-linkmode=", true},
		{"cgo unclassified spelling named", "CGO_ENABLED", "1 ", true},
		{"cgo recorded empty named", "CGO_ENABLED", "", true},
		{"race unclassified spelling named", "-race", "True", true},
		{"race recorded false clean", "-race", "false", false},
		{"ldflags space internal then extld named", "-ldflags", "-linkmode internal -extld=gcc", true},
		{"ldflags extld named", "-ldflags", "-extld=gcc", true},
		{"ldflags extldflags named", "-ldflags", "-extldflags=-static", true},
		{"ldflags linkshared named", "-ldflags", "-linkshared", true},
		{"ldflags funcalign named", "-ldflags", "-funcalign=32", true},
		{"ldflags randlayout named", "-ldflags", "-randlayout=1", true},
		{"ldflags symbol tracking named", "-ldflags", "-k symbol", true},
		{"ldflags bindnow named", "-ldflags", "-bindnow", true},
		{"ldflags asan at link named", "-ldflags", "-asan", true},
		{"ldflags double-dash external named", "-ldflags", "--linkmode=external", true},
		{"ldflags layout knob named", "-ldflags", "-T=0x1000", true},
		{"ldflags -s off spelling stays clean", "-ldflags", "-s=false -w=false", false},
		{"ldflags -X separate-word value clean", "-ldflags", "-X example.com/pkg.var=-linkmode=external", false},
		{"ldflags unknown flag fails closed", "-ldflags", "-nosuchflag", true},
		{"cgo cflags recorded named", "CGO_CFLAGS", "-O2", true},
		{"cgo cppflags recorded empty clean", "CGO_CPPFLAGS", "", false},
		{"cgo ldflags recorded named", "CGO_LDFLAGS", "-s", true},
		{"gccgoflags recorded named", "-gccgoflags", "-x", true},
		{"gcflags separate-word checkptr named", "-gcflags", "all=-d checkptr", true},
		{"gcflags separate-word dump stays clean", "-gcflags", "all=-d astdump", false},
		{"compiler gc clean", "-compiler", "gc", false},
		{"compiler gccgo named", "-compiler", "gccgo", true},
		{"compiler empty named", "-compiler", "", true},
		{"cgo disabled is shipped", "CGO_ENABLED", "0", false},
		{"cgo enabled is not shipped", "CGO_ENABLED", "1", true},
		{"pgo profile applied is not shipped", "-pgo", "/build/prof.out", true},
		{"pgo recorded empty fails closed", "-pgo", "", true},
		{"asmflags recorded is not shipped", "-asmflags", "all=-S", true},
		{"asmflags recorded empty fails closed", "-asmflags", "", true},
		{"godebug directive recorded is not shipped", "DefaultGODEBUG", "http2client=0", true},
		{"godebug recorded empty is not a directive", "DefaultGODEBUG", "", false},
	}
	for _, tc := range cases {
		if _, got := nonShippedReason(tc.key, tc.val); got != tc.want {
			t.Errorf("%s: nonShippedReason(%q, %q) bad=%v, want %v", tc.name, tc.key, tc.val, got, tc.want)
		}
	}
	// The reason text must keep the not-comparable contract visible.
	reason, bad := nonShippedReason("-gcflags", "all=-N -l")
	if !bad || reason != "unoptimized (-gcflags all=-N -l)" {
		t.Fatalf("unoptimized reason = %q bad=%v", reason, bad)
	}
}
