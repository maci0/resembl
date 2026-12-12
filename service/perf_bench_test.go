package service

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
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
	// figures spoken for the shipped level stand beside it. The
	// scan parses each file (parser.ParseComments off) and credits
	// only real calls: the old bytes.Contains scan over raw source
	// credited a credit named in a comment or a string literal, so
	// a planted empty timed loop carrying "// benchLevel() eng.calls
	// benchSink" passed this gate while naming nothing and sinking
	// nothing. Comments and strings carry no calls, so an AST scan
	// cannot credit them.
	entries, err := os.ReadDir(".")
	if err != nil {
		t.Fatal(err)
	}
	// Parse each _test.go and walk real call/selector nodes, not raw
	// bytes: the old bytes.Contains scan credited a benchmark whose
	// body mentioned benchLevel()/benchSvcLog/benchSink only in a
	// comment (or a string literal), so a body that dropped the call
	// but kept the word passed while its figure stayed unnamed (or
	// deletable). It also cut bodies at the next "\nfunc ", so a raw
	// string holding that text truncated the body and hid a real
	// sink after it. The AST names each Benchmark body exactly,
	// comments and strings excluded. SawBenchmark keeps the vacuity
	// guard: a package with no Benchmark at all still fails here.
	//
	// Only a call that actually emits benchLevel()'s ISA naming
	// counts: benchMode( alone credits a benchmark whose figure
	// never names its level (buildinfo.String names mode, never
	// GOAMD64/GOARM64 on the shipped lane), so a benchMode-only
	// benchmark passed this test while its figure read as a known
	// level it never named. benchSvcLog emits the level; a direct
	// benchLevel() call emits it too.
	//
	// A benchmark body must also sink its result or count its work:
	// a loop whose call returns into nothing lets the compiler delete
	// it as dead code and times an empty loop under the bench name.
	// benchSinkBytes contains benchSink, so the byte sink credits too.
	sawBenchmark := false
	for _, entry := range entries {
		if entry.IsDir() || !strings.HasSuffix(entry.Name(), "_test.go") {
			continue
		}
		fset := token.NewFileSet()
		file, parseErr := parser.ParseFile(fset, entry.Name(), nil, 0)
		if parseErr != nil {
			t.Fatal(parseErr)
		}
		for _, decl := range file.Decls {
			fn, ok := decl.(*ast.FuncDecl)
			if !ok || fn.Recv != nil || fn.Body == nil || !strings.HasPrefix(fn.Name.Name, "Benchmark") {
				continue
			}
			sawBenchmark = true
			// Level naming: only a real call counts. benchMode
			// alone never names GOAMD64/GOARM64 (buildinfo.String
			// names mode only on the shipped lane), so it does
			// not credit; benchSvcLog emits the level, as does
			// benchLevel directly.
			namesLevel := false
			// Sink/work proof must land inside the timed loop:
			// a post-loop eng.calls.Load() proves the count
			// after the clock stopped but does not keep the
			// timed call observable, and ServeHTTP benches sink
			// per iteration through w.Body/w.Code instead. So
			// require, inside a `for ... b.N ...` loop body, one
			// of: a write to benchSink/benchSinkBytes, a
			// .Body.Bytes()/.Body.String() read, a snapshot(
			// call, or a hits.Load/eng.calls load. A benchmark
			// with no b.N loop or none of those reads timed an
			// empty path under its name.
			namesLevel = benchNamesLevel(fn)
			sinksInLoop := benchSinksInTimedLoop(fn)
			timerCovers := benchTimerCoversTimedLoop(fn)
			if !namesLevel {
				t.Errorf("Benchmark%s never names its ISA level (no benchLevel/benchSvcLog call)", fn.Name.Name[len("Benchmark"):])
			}
			if !sinksInLoop {
				t.Errorf("Benchmark%s has no result sink or work counter inside its timed (b.N) loop (no benchSink write, Body.Bytes/String read, snapshot, hits.Load or eng.calls): compiler may delete the timed call", fn.Name.Name[len("Benchmark"):])
			}
			if !timerCovers {
				t.Errorf("Benchmark%s has no b.ResetTimer before its timed (b.N) loop (setup inside the measured region moves the figure with the run bound, not the code)", fn.Name.Name[len("Benchmark"):])
			}
		}
	}
	if !sawBenchmark {
		t.Fatal("no Benchmark found; level-naming coverage is vacuous")
	}
}

// benchNamesLevel reports whether fn names its ISA level at an
// unconditional point: a benchSvcLog call (it logs the level
// itself) or a benchLevel() value passed to b.Log/Logf, directly or
// through a variable assigned from it earlier in the same
// unconditional flow. A call discarded as `_ = benchLevel()`,
// assigned to a variable never logged, kept inside an if/loop body
// that may never run, or placed after a return emits nothing
// beside the figure and never credits.
func benchNamesLevel(fn *ast.FuncDecl) bool {
	return levelInBlock(fn.Body, map[string]bool{})
}

func levelInBlock(body *ast.BlockStmt, candidates map[string]bool) bool {
	if body == nil {
		return false
	}
	for _, stmt := range body.List {
		if levelInStmt(stmt, candidates) {
			return true
		}
		if endsIteration(stmt) {
			return false
		}
	}
	return false
}

func levelInStmt(stmt ast.Stmt, candidates map[string]bool) bool {
	switch s := stmt.(type) {
	case *ast.BlockStmt:
		return levelInBlock(s, candidates)
	case *ast.ExprStmt:
		return exprEmitsLevel(s.X, candidates)
	case *ast.AssignStmt:
		if isAllBlankAssign(s) {
			return false
		}
		for _, rhs := range s.Rhs {
			if exprEmitsLevel(rhs, candidates) {
				return true
			}
		}
		for i, lhs := range s.Lhs {
			id, ok := lhs.(*ast.Ident)
			if !ok || i >= len(s.Rhs) {
				continue
			}
			// A later assignment overwrites the candidate: keep it
			// only while this RHS still carries the level value.
			// `lvl := benchLevel(); lvl = "x"; b.Log(lvl)` emits the
			// constant, never the level, so the stale candidate
			// must not credit the log that follows.
			if rhsNamesLevel(s.Rhs[i]) || exprIsCandidate(s.Rhs[i], candidates) {
				candidates[id.Name] = true
			} else if id.Name != "_" {
				candidates[id.Name] = false
			}
		}
		return false
	case *ast.DeclStmt:
		gen, ok := s.Decl.(*ast.GenDecl)
		if !ok {
			return false
		}
		for _, spec := range gen.Specs {
			vs, ok := spec.(*ast.ValueSpec)
			if !ok {
				continue
			}
			for _, value := range vs.Values {
				if exprEmitsLevel(value, candidates) {
					return true
				}
			}
			for i, name := range vs.Names {
				if i < len(vs.Values) && (rhsNamesLevel(vs.Values[i]) || exprIsCandidate(vs.Values[i], candidates)) {
					candidates[name.Name] = true
				} else if name.Name != "_" {
					candidates[name.Name] = false
				}
			}
		}
		return false
	case *ast.IfStmt:
		return s.Init != nil && levelInStmt(s.Init, candidates)
	case *ast.ForStmt:
		return s.Init != nil && levelInStmt(s.Init, candidates)
	default:
		return false
	}
}

func isAllBlankAssign(assign *ast.AssignStmt) bool {
	if len(assign.Lhs) == 0 {
		return false
	}
	for _, lhs := range assign.Lhs {
		if id, ok := lhs.(*ast.Ident); !ok || id.Name != "_" {
			return false
		}
	}
	return true
}

func rhsNamesLevel(expr ast.Expr) bool {
	found := false
	ast.Inspect(expr, func(n ast.Node) bool {
		if call, ok := n.(*ast.CallExpr); ok {
			if id, ok := call.Fun.(*ast.Ident); ok && id.Name == "benchLevel" {
				found = true
			}
		}
		return !found
	})
	return found
}

func exprIsCandidate(expr ast.Expr, candidates map[string]bool) bool {
	if id, ok := expr.(*ast.Ident); ok && candidates[id.Name] {
		return true
	}
	found := false
	ast.Inspect(expr, func(n ast.Node) bool {
		if id, ok := n.(*ast.Ident); ok && candidates[id.Name] {
			found = true
		}
		return !found
	})
	return found
}

func exprEmitsLevel(expr ast.Expr, candidates map[string]bool) bool {
	found := false
	ast.Inspect(expr, func(n ast.Node) bool {
		if found {
			return false
		}
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		if id, ok := call.Fun.(*ast.Ident); ok && id.Name == "benchSvcLog" {
			found = true
			return false
		}
		if sel, ok := call.Fun.(*ast.SelectorExpr); ok && (sel.Sel.Name == "Log" || sel.Sel.Name == "Logf") {
			for _, arg := range call.Args {
				if isLevelCall(arg) || exprIsCandidate(arg, candidates) {
					found = true
					return false
				}
			}
		}
		return !found
	})
	return found
}

// isLevelCall reports whether expr is (or contains) a benchLevel
// or benchSvcLog call.
func isLevelCall(expr ast.Expr) bool {
	found := false
	ast.Inspect(expr, func(n ast.Node) bool {
		if found {
			return false
		}
		if call, ok := n.(*ast.CallExpr); ok {
			if id, ok := call.Fun.(*ast.Ident); ok && (id.Name == "benchLevel" || id.Name == "benchSvcLog") {
				found = true
			}
		}
		return !found
	})
	return found
}

// benchesSnapshotInLoop reports whether fn sinks inside its timed
// loop via a snapshot( call; it delegates to benchSinksInTimedLoop
// so the level-naming scan credits snapshot only as in-loop work
// proof, never as a post-loop count check.
func benchesSnapshotInLoop(fn *ast.FuncDecl, _ *ast.CallExpr) bool {
	return benchSinksInTimedLoop(fn)
}

// benchSinksInTimedLoop reports whether fn's body contains, inside
// a for loop bounded by b.N, a sink write (benchSink/benchSinkBytes)
// of a call, a `.Body.Bytes()`/`.Body.String()` read, a snapshot(
// call, or a hits.Load/eng.calls load. Post-loop counter reads do
// not count: they prove a total after the clock stopped, not that
// the timed call stayed observable every iteration. Only the
// benchmark's own b.N bounds the timed loop (any receiver's .N
// credited a hand loop that never runs b.N times), the sink write
// must carry a call (a constant store keeps nothing observable),
// the Body read must be rejected if its result is discarded
// (`_ = w.Body.Bytes()` observes nothing, and a bare expression
// statement is legal Go only for calls with a side-effect-shaped
// signature, so a discarded read is the only silent form), and
// Load/snapshot only credit on the bench's own counters. A sink
// nested only inside a non-timed inner loop does not count: it
// can be skipped entirely while the timed loop still runs. Only
// an unconditional sink credits: a sink under an if (or past a
// continue/return) may never run while the timed loop still runs
// b.N times, so a conditional Body read or sink write proves
// nothing; the if-init/cond shape `if got := w.Body.Bytes(); ...`
// runs on every iteration and still credits. A call variable
// credits only when assigned from a call earlier in the same
// timed-loop iteration (in program order): a pre-loop
// `raw := f()` sunk per iteration keeps the timed call deletable
// while the loop times a memoised copy. `for range b.N` (Go 1.22+
// integer range) is a timed loop like `i < b.N`.
func benchSinksInTimedLoop(fn *ast.FuncDecl) bool {
	param := ""
	if fn.Type != nil && fn.Type.Params != nil && len(fn.Type.Params.List) > 0 && len(fn.Type.Params.List[0].Names) > 0 {
		param = fn.Type.Params.List[0].Names[0].Name
	}
	return sinksInBlock(fn.Body, false, false, param, map[string]bool{})
}

// sinksInBlock walks stmts in program order, crediting only an
// unconditional sink while inTimed. seenCallVar is non-nil only
// while inTimed and collects identifiers assigned from a call
// earlier in this iteration (seeded empty per timed loop, so a
// pre-loop call var never credits). A terminator (continue,
// return, break to the enclosing loop, goto, panic-closed
// branch) ends credit for the rest of the block: statements
// after it never run in that iteration.
func sinksInBlock(body *ast.BlockStmt, inTimed, unconditional bool, param string, seenCallVar map[string]bool) bool {
	if body == nil {
		return false
	}
	for _, stmt := range body.List {
		if sinksInStmt(stmt, inTimed, unconditional, param, seenCallVar) {
			return true
		}
		if endsIteration(stmt) {
			return false
		}
		// A conditional continue before any sink skips every
		// sink below it on the iterations it fires: nothing
		// after it in this block proves those iterations. A
		// continue after an earned sink is safe: that iteration
		// already did the work the sink proves.
		if inTimed && stmtMayContinue(stmt, 0) {
			return false
		}
	}
	return false
}

// endsIteration reports whether stmt unconditionally leaves the
// enclosing iteration/block, so later statements in the same
// block never run: continue, break, return, goto.
func endsIteration(stmt ast.Stmt) bool {
	switch stmt.(type) {
	case *ast.BranchStmt, *ast.ReturnStmt:
		return true
	}
	return false
}

// isTimedRange reports whether a range statement ranges over
// the benchmark's own b.N (integer range, Go 1.22+).
func isTimedRange(loop *ast.RangeStmt, param string) bool {
	if loop == nil || loop.X == nil || param == "" {
		return false
	}
	// Single-variable integer range `for range b.N` / `for i := range b.N`.
	if sel, ok := loop.X.(*ast.SelectorExpr); ok && sel.Sel.Name == "N" {
		if id, ok := sel.X.(*ast.Ident); ok && id.Name == param {
			return true
		}
	}
	return false
}

// timedLoopEarlyExit reports whether a timed-loop body can leave
// before finishing b.N iterations: a break of the timed loop, a
// return, or a goto at any nesting depth. A bare break after the
// sink still ends the loop after one iteration, so the figure
// divides that one call by b.N; a conditional early exit ends it
// on whichever iteration fires. A continue after the sink is
// safe; one before the sink is judged by sinksInBlock. Labelled
// breaks to an outer loop do not end the timed loop; unlabelled
// breaks inside a nested loop/switch/select end only that
// construct. label is the timed loop label (empty when unlabelled).
func timedLoopEarlyExit(body *ast.BlockStmt, label string) bool {
	return earlyExitInBlock(body, 0, label)
}

func earlyExitInBlock(body *ast.BlockStmt, depth int, label string) bool {
	if body == nil {
		return false
	}
	for _, stmt := range body.List {
		if earlyExitInStmt(stmt, depth, label) {
			return true
		}
	}
	return false
}

func earlyExitInStmt(stmt ast.Stmt, depth int, label string) bool {
	switch s := stmt.(type) {
	case *ast.ReturnStmt:
		return true
	case *ast.BranchStmt:
		if s.Tok == token.GOTO {
			return true
		}
		return s.Tok == token.BREAK && depth == 0 && (s.Label == nil || (label != "" && s.Label.Name == label))
	case *ast.LabeledStmt:
		return earlyExitInStmt(s.Stmt, depth, s.Label.Name)
	case *ast.BlockStmt:
		return earlyExitInBlock(s, depth, label)
	case *ast.IfStmt:
		return (s.Body != nil && earlyExitInBlock(s.Body, depth, label)) ||
			(s.Else != nil && earlyExitInStmt(s.Else, depth, label))
	case *ast.ForStmt:
		return earlyExitInBlock(s.Body, depth+1, label)
	case *ast.RangeStmt:
		return earlyExitInBlock(s.Body, depth+1, label)
	case *ast.SwitchStmt:
		for _, c := range s.Body.List {
			if cs, ok := c.(*ast.CaseClause); ok && earlyExitInList(cs.Body, depth+1, label) {
				return true
			}
		}
		return false
	case *ast.TypeSwitchStmt:
		return s.Body != nil && earlyExitInBlock(s.Body, depth+1, label)
	case *ast.SelectStmt:
		for _, c := range s.Body.List {
			if cs, ok := c.(*ast.CommClause); ok && earlyExitInList(cs.Body, depth+1, label) {
				return true
			}
		}
		return false
	default:
		return false
	}
}

func earlyExitInList(list []ast.Stmt, depth int, label string) bool {
	for _, stmt := range list {
		if earlyExitInStmt(stmt, depth, label) {
			return true
		}
	}
	return false
}

// stmtMayContinue reports whether executing stmt can reach a
// continue of the enclosing timed loop (depth 0). A conditional
// continue counts: iterations where it fires never reach a sink
// below it.
func stmtMayContinueList(list []ast.Stmt, depth int) bool {
	for _, stmt := range list {
		if stmtMayContinue(stmt, depth) {
			return true
		}
		if endsIteration(stmt) {
			return false
		}
	}
	return false
}

func stmtMayContinue(stmt ast.Stmt, depth int) bool {
	switch s := stmt.(type) {
	case *ast.BranchStmt:
		return s.Tok == token.CONTINUE && depth == 0
	case *ast.LabeledStmt:
		return stmtMayContinue(s.Stmt, depth)
	case *ast.BlockStmt:
		return stmtMayContinueBlock(s, depth)
	case *ast.IfStmt:
		return (s.Body != nil && stmtMayContinueBlock(s.Body, depth)) || (s.Else != nil && stmtMayContinue(s.Else, depth))
	case *ast.ForStmt:
		return stmtMayContinueBlock(s.Body, depth+1)
	case *ast.RangeStmt:
		return stmtMayContinueBlock(s.Body, depth+1)
	case *ast.SwitchStmt:
		for _, c := range s.Body.List {
			if cs, ok := c.(*ast.CaseClause); ok && stmtMayContinueList(cs.Body, depth+1) {
				return true
			}
		}
		return false
	case *ast.TypeSwitchStmt:
		return s.Body != nil && stmtMayContinueBlock(s.Body, depth+1)
	case *ast.SelectStmt:
		for _, c := range s.Body.List {
			if cs, ok := c.(*ast.CommClause); ok && stmtMayContinueList(cs.Body, depth+1) {
				return true
			}
		}
		return false
	default:
		return false
	}
}

func stmtMayContinueBlock(body *ast.BlockStmt, depth int) bool {
	if body == nil {
		return false
	}
	for _, stmt := range body.List {
		if stmtMayContinue(stmt, depth) {
			return true
		}
		if endsIteration(stmt) {
			return false
		}
	}
	return false
}

// benchTimerCoversTimedLoop reports whether fn calls
// b.ResetTimer() on the benchmark receiver before its first
// timed (b.N) loop: without it, one-time setup sits inside the
// measured region, so a short bound reports mostly setup and
// the figure moves with the requested bound, not the code.
func benchTimerCoversTimedLoop(fn *ast.FuncDecl) bool {
	param := ""
	if fn.Type != nil && fn.Type.Params != nil && len(fn.Type.Params.List) > 0 && len(fn.Type.Params.List[0].Names) > 0 {
		param = fn.Type.Params.List[0].Names[0].Name
	}
	if param == "" {
		return false
	}
	return timerInBlock(fn.Body, param, false)
}

// timerInBlock walks stmts in program order: resetSeen records an
// unconditional b.ResetTimer() on the benchmark receiver. A timed
// loop credits only as the FIRST timed loop and only with a reset
// already seen, so a reset bought by a later loop never covers
// the loop the figure times. Statements after a terminator never
// run and never reset.
func timerInBlock(body *ast.BlockStmt, param string, resetSeen bool) bool {
	if body == nil {
		return false
	}
	seenTimed := false
	for _, stmt := range body.List {
		var covered bool
		covered, resetSeen, seenTimed = timerInStmt(stmt, param, resetSeen, seenTimed)
		if covered {
			return true
		}
		if endsIteration(stmt) {
			return false
		}
	}
	return false
}

func timerInStmt(stmt ast.Stmt, param string, resetSeen, seenTimed bool) (covered, reset, timed bool) {
	reset, timed = resetSeen, seenTimed
	switch s := stmt.(type) {
	case *ast.ExprStmt:
		if isReceiverReset(s.X, param) {
			reset = true
		}
	case *ast.BlockStmt:
		return timerInBlock(s, param, reset), reset, timed
	case *ast.IfStmt:
		// Only the initializer runs unconditionally with the if.
		if s.Init != nil {
			_, reset, timed = timerInStmt(s.Init, param, reset, timed)
		}
	case *ast.ForStmt:
		if timed {
			break
		}
		if isTimedFor(s, param) {
			covered = reset
			timed = true
			break
		}
		if s.Init != nil {
			_, reset, timed = timerInStmt(s.Init, param, reset, timed)
		}
	case *ast.RangeStmt:
		if !timed && isTimedRange(s, param) {
			covered = reset
			timed = true
		}
	case *ast.AssignStmt:
		if exprHasReceiverReset(s, param) {
			reset = true
		}
	}
	return covered, reset, timed
}

func isReceiverReset(expr ast.Expr, param string) bool {
	call, ok := expr.(*ast.CallExpr)
	if !ok {
		return false
	}
	sel, ok := call.Fun.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "ResetTimer" {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && id.Name == param
}

func exprHasReceiverReset(assign *ast.AssignStmt, param string) bool {
	found := false
	for _, rhs := range assign.Rhs {
		ast.Inspect(rhs, func(n ast.Node) bool {
			if call, ok := n.(*ast.CallExpr); ok && isReceiverReset(call, param) {
				found = true
			}
			return !found
		})
		if found {
			return true
		}
	}
	return false
}

func timedLoopLabelledEarlyExit(labelled *ast.LabeledStmt) bool {
	name := labelled.Label.Name
	var body *ast.BlockStmt
	switch loop := labelled.Stmt.(type) {
	case *ast.ForStmt:
		body = loop.Body
	case *ast.RangeStmt:
		body = loop.Body
	default:
		return false
	}
	return earlyExitInBlock(body, 0, name)
}

// sinksInStmt reports whether a statement sinks inside the timed loop
// (inTimed) unconditionally (unconditional), descending through
// blocks and statements. A nested loop replaces the timed
// context with its own condition and its own per-iteration
// call-var set. seenCallVar tracks, while inTimed, identifiers
// assigned from a call earlier in this iteration; nil outside
// a timed loop. Assignments sink nothing themselves but record
// their targets before later statements are judged, so a
// pre-loop `raw := f()` never enters the set.
func sinksInStmt(stmt ast.Stmt, inTimed, unconditional bool, param string, seenCallVar map[string]bool) bool {
	if labelled, ok := stmt.(*ast.LabeledStmt); ok {
		// A labelled timed loop credits only if no break targets
		// its label; sinksInStmt on the loop itself passes "" so
		// a `break timed` would slip past timedLoopEarlyExit.
		if timedLoopLabelledEarlyExit(labelled) {
			return false
		}
		return sinksInStmt(labelled.Stmt, inTimed, unconditional, param, seenCallVar)
	}
	switch s := stmt.(type) {
	case *ast.ForStmt:
		timed := isTimedFor(s, param)
		inner := map[string]bool(nil)
		bodyUncond := unconditional
		if timed {
			inner = map[string]bool{}
			// Entering the timed loop from outside it, its body
			// runs once per iteration unconditionally; nested
			// inside an already-timed conditional, keep the
			// outer conditionality.
			if !inTimed {
				bodyUncond = true
			}
		}
		// Init never sinks (runs once). Post never sinks either:
		// isTimedFor already refuses a sink post, and a post sink
		// of any other shape proves only the post, not the body.
		_ = s.Init
		_ = s.Post
		if timed && timedLoopEarlyExit(s.Body, "") {
			return false
		}
		return timed && sinksInBlock(s.Body, timed, bodyUncond, param, inner)
	case *ast.RangeStmt:
		timed := isTimedRange(s, param)
		inner := map[string]bool(nil)
		bodyUncond := unconditional
		if timed {
			inner = map[string]bool{}
			if !inTimed {
				bodyUncond = true
			}
		}
		if timed && timedLoopEarlyExit(s.Body, "") {
			return false
		}
		return sinksInBlock(s.Body, timed, bodyUncond, param, inner)
	case *ast.BlockStmt:
		return sinksInBlock(s, inTimed, unconditional, param, seenCallVar)
	case *ast.IfStmt:
		// The initializer and condition run whenever the if
		// statement runs (e.g. `if got := w.Body.Bytes(); ...`):
		// on the timed path they keep the unconditional verdict
		// of the enclosing statement. The then/else bodies run
		// only conditionally, so they never credit on their own.
		if inTimed && unconditional {
			if s.Init != nil && sinksInStmt(s.Init, true, true, param, seenCallVar) {
				return true
			}
			if s.Cond != nil && exprHasObservableRead(s.Cond) {
				return true
			}
		}
		return false
	case *ast.AssignStmt:
		if !inTimed {
			return false
		}
		// Record call-assigned targets first (program order):
		// a later `benchSinkBytes = raw` in this iteration sinks
		// that call's result only once raw was assigned here.
		if hasCallRHS(s) {
			for _, lhs := range s.Lhs {
				if id, ok := lhs.(*ast.Ident); ok && seenCallVar != nil {
					seenCallVar[id.Name] = true
				}
			}
		}
		if !unconditional {
			return false
		}
		for _, lhs := range s.Lhs {
			if id, ok := lhs.(*ast.Ident); ok && (id.Name == "benchSink" || id.Name == "benchSinkBytes") {
				if hasCallRHS(s) || rhsIsCallVar(s, seenCallVar) {
					return true
				}
			}
		}
		// A Body read / snapshot / bench-counter Load used as a
		// value in an assignment (e.g. `got := w.Body.Bytes()`)
		// observes the timed result; only a sink write credits
		// above, but a value read here also proves the loop body
		// called it.
		if stmtHasObservableRead(s) {
			return true
		}
		return false
	case *ast.ExprStmt:
		// A bare expression statement discards the call's result:
		// `w.Body.Bytes()` alone compiles and lets the compiler
		// drop the read, so it never credits the loop.
		return false
	case *ast.DeclStmt:
		if !inTimed || !unconditional {
			return false
		}
		return stmtHasObservableRead(s)
	default:
		// A statement form without a block body (return, defer,
		// go, send) cannot sink on its own; its nested blocks,
		// if any, are visited by the walk through block bodies.
		return false
	}
}

func isTimedFor(loop *ast.ForStmt, param string) bool {
	if loop == nil || loop.Cond == nil || param == "" {
		return false
	}
	// Only the tight shapes the shipped benches use credit:
	// `i < b.N` (optionally swapped `b.N > i`) with an init that
	// does not already sink or short-circuit and a post that is an
	// increment, not a sink. The old "condition merely mentions
	// b.N anywhere" test credited `i < b.N && false` (never runs),
	// `false && i < b.N`, a sink in the for-init, and a post-statement
	// sink that ran once per iteration but after the body it was
	// meant to prove — each timing no work (or one call) under the
	// bench name.
	if sPostHasSink(loop) {
		return false
	}
	cond := loop.Cond
	// Unparenthesised binary comparison only.
	for {
		if paren, ok := cond.(*ast.ParenExpr); ok {
			cond = paren.X
			continue
		}
		break
	}
	bin, ok := cond.(*ast.BinaryExpr)
	if !ok {
		return false
	}
	switch bin.Op {
	case token.LSS, token.GTR:
	default:
		return false
	}
	// One side is exactly b.N; the other names no b.N and no
	// constant-false conjunct (binary shape already excludes &&).
	return isBNSel(bin.X, param) != isBNSel(bin.Y, param)
}

func isBNSel(expr ast.Expr, param string) bool {
	sel, ok := expr.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "N" {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && id.Name == param
}

func sPostHasSink(loop *ast.ForStmt) bool {
	if loop == nil || loop.Post == nil {
		return false
	}
	if assign, ok := loop.Post.(*ast.AssignStmt); ok {
		for _, lhs := range assign.Lhs {
			if id, ok := lhs.(*ast.Ident); ok && (id.Name == "benchSink" || id.Name == "benchSinkBytes") {
				return true
			}
		}
	}
	return false
}

// hasCallRHS reports whether any right-hand side of an assignment is
// or contains a call: a constant store to the sink keeps no timed
// result observable, so it cannot credit the loop.
func hasCallRHS(s *ast.AssignStmt) bool {
	for _, rhs := range s.Rhs {
		found := false
		ast.Inspect(rhs, func(n ast.Node) bool {
			if _, ok := n.(*ast.CallExpr); ok {
				found = true
			}
			return !found
		})
		if found {
			return true
		}
	}
	return false
}

// rhsIsCallVar reports whether any right-hand side is a variable
// assigned from a call (see callVars in benchSinksInTimedLoop).
func rhsIsCallVar(s *ast.AssignStmt, callVars map[string]bool) bool {
	for _, rhs := range s.Rhs {
		if id, ok := rhs.(*ast.Ident); ok && callVars[id.Name] {
			return true
		}
	}
	return false
}

// exprHasObservableRead reports whether expr contains an observable
// read shape.
func exprHasObservableRead(expr ast.Expr) bool {
	found := false
	ast.Inspect(expr, func(n ast.Node) bool {
		if found {
			return false
		}
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		if isObservableShape(call) {
			found = true
		}
		return !found
	})
	return found
}

// stmtHasObservableRead reports whether stmt contains an observable read used as a value.
func stmtHasObservableRead(stmt ast.Stmt) bool {
	if assign, ok := stmt.(*ast.AssignStmt); ok {
		allBlank := len(assign.Lhs) > 0
		for _, lhs := range assign.Lhs {
			if id, ok := lhs.(*ast.Ident); !ok || id.Name != "_" {
				allBlank = false
			}
		}
		if allBlank {
			return false
		}
	}
	found := false
	ast.Inspect(stmt, func(n ast.Node) bool {
		if found {
			return false
		}
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		if isObservableShape(call) {
			found = true
		}
		return !found
	})
	return found
}

// isObservableShape reports whether call is a Body read, snapshot,
// or bench-counter Load, regardless of use.
func isObservableShape(call *ast.CallExpr) bool {
	sel, ok := call.Fun.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	switch sel.Sel.Name {
	case "snapshot":
		return true
	case "Bytes", "String":
		if inner, ok := sel.X.(*ast.SelectorExpr); ok && inner.Sel.Name == "Body" {
			return true
		}
		return false
	case "Load":
		return isBenchCounterLoad(call)
	}
	return false
}

// isObservableRead reports whether x is a used Body read, snapshot,
// or bench-counter Load value.
func isObservableRead(x ast.Expr) bool {
	call, ok := x.(*ast.CallExpr)
	if !ok {
		return false
	}
	sel, ok := call.Fun.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	switch sel.Sel.Name {
	case "snapshot":
		return true
	case "Bytes", "String":
		// Must be a `.Body.Bytes()` / `.Body.String()` chain.
		if inner, ok := sel.X.(*ast.SelectorExpr); ok && inner.Sel.Name == "Body" {
			return true
		}
		return false
	case "Load":
		return isBenchCounterLoad(call)
	}
	return false
}

// isBenchCounterLoad reports whether call is a Load on the bench
// counters the shipped benchmarks verify: hits.Load() or
// eng.calls.Load(). The field lane names the bench engine
// variable itself (eng, as benchSvcLog returns it): an arbitrary
// receiver's .calls.Load() counts some other engine, not the
// timed loop's dispatch, so it proves nothing.
func isBenchCounterLoad(call *ast.CallExpr) bool {
	sel, ok := call.Fun.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Load" {
		return false
	}
	if id, ok := sel.X.(*ast.Ident); ok && id.Name == "hits" {
		return true
	}
	if inner, ok := sel.X.(*ast.SelectorExpr); ok && inner.Sel.Name == "calls" {
		if id, ok := inner.X.(*ast.Ident); ok && id.Name == "eng" {
			return true
		}
	}
	return false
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
	// Clear the memoised RNG so a later reader in this process
	// re-seeds from its own env value instead of drawing
	// mid-sequence from state an earlier bench left behind.
	seedRNGMu.Lock()
	seedInit = false
	seedRNGMu.Unlock()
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
	// b.Setenv restores the caller's RESEMBL_SEED after the bench,
	// but the memoised source-42 RNG stays initialised: the next
	// seeded reader in this process would draw mid-sequence from
	// this bench's stream instead of seeding fresh from its own
	// env value. Clear the memo, as the unseeded bench does.
	seedRNGMu.Lock()
	seedInit = false
	seedRNGMu.Unlock()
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
		if _, n, _ := s.metrics.snapshot([2]string{"/v1/find", "2xx"}); n != int64(i)+1 {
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
// backend. (The batch fan-out runs concurrent waves; this single-item
// figure prices one dispatch, not the fan-out.)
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
//
// The batch spans two fan-out waves (maxBatchFanOut+1 queries): a
// one-wave batch times only the first wave's dispatch, so a wave
// regression (join cost, second-wave dispatch, retained-buffer
// reuse across waves) passes unseen. The extra query is real work
// whose echo the byte-exact wantBatch check still requires.
func BenchmarkFindPinnedBatch(b *testing.B) {
	b.Log("bench level: " + benchLevel())
	benchMode(b)
	pin := strings.Repeat("a", 64)
	const batchSize = maxBatchFanOut + 1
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
// TestBenchScanRejectsConstantAndDiscardedSinks pins the planted
// regressions the level/sink scan must refuse: a constant sink
// write, a discarded Body read, another receiver's .N loop, a sink
// only inside a non-timed inner loop, and a discarded benchLevel
// call each read as a clean figure while timing no work (or an
// unnamed level). Each must stay refused.
func TestBenchScanRejectsConstantAndDiscardedSinks(t *testing.T) {
	cases := []struct {
		name string
		src  string
	}{
		{"const-sink", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ benchSink = \"x\" } }"},
		{"discarded-body", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ _ = fake.Body.Bytes() } }"},
		{"bare-body", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ w.Body.Bytes() } }"},
		{"other-recv-load", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ _ = other.Load() } }"},
		{"other-N", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<other.N;i++{ benchSink = f() } }"},
		{"inner-only", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ for j:=0;j<3;j++{ benchSink = s.metrics.render() } } }"},
		{"post-loop-only", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ s.metrics.record(a,b,c) }; _ = eng.calls.Load() }"},
		{"memoised-preloop", "package p\nfunc BenchmarkX(b *testing.B){ raw := f(); b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSinkBytes = raw } }"},
		{"conditional-sink", "package p\nfunc BenchmarkX(b *testing.B){ enabled:=false; b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ if enabled { benchSink = f() } } }"},
		{"after-continue", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ continue; benchSink = f() } }"},
		{"after-return", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ return; benchSink = f() } }"},
		{"sink-before-call-var", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSinkBytes = raw; raw := f() } }"},
		{"for-init-sink", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for benchSink = f(); i<b.N; i++{ noop() } }"},
		{"any-calls-load", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ if other.calls.Load() == 0 { noop() } } }"},
		{"cond-continue-skip", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ if true { continue }; benchSink = f() } }"},
		{"break-after-sink", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f(); break } }"},
		{"return-after-sink", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f(); return } }"},
		{"cond-break-early", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f(); if true { break } } }"},
		{"labelled-break-sink", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); timed: for i:=0;i<b.N;i++{ benchSink = f(); break timed } }"},
		{"dead-cond-loop", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N && false;i++{ benchSink = f() } }"},
		{"dead-cond-loop-swapped", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;false && i<b.N;i++{ benchSink = f() } }"},
		{"post-sink-only", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N; benchSink = f() { noop() } }"},
	}
	for _, tc := range cases {
		fset := token.NewFileSet()
		file, err := parser.ParseFile(fset, "x.go", tc.src, 0)
		if err != nil {
			t.Fatalf("%s: %v", tc.name, err)
		}
		var fn *ast.FuncDecl
		for _, decl := range file.Decls {
			if fd, ok := decl.(*ast.FuncDecl); ok {
				fn = fd
			}
		}
		if fn == nil {
			t.Fatalf("%s: no func parsed", tc.name)
		}
		if benchSinksInTimedLoop(fn) {
			t.Errorf("%s: constant/discarded sink credited the timed loop", tc.name)
		}
	}
	// Discarded level calls must not credit level naming.
	levelCases := []struct {
		name string
		src  string
	}{
		{"discard-level", "package p\nfunc BenchmarkX(b *testing.B){ _ = benchLevel(); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"discard-svc", "package p\nfunc BenchmarkX(b *testing.B){ _, _ = benchSvcLog(b); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"mode-only", "package p\nfunc BenchmarkX(b *testing.B){ benchMode(b); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"conditional-level", "package p\nfunc BenchmarkX(b *testing.B){ if false { b.Log(benchLevel()) }; for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"unused-var-level", "package p\nfunc BenchmarkX(b *testing.B){ lvl := benchLevel(); _ = lvl; for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"conditional-svc", "package p\nfunc BenchmarkX(b *testing.B){ if false { benchSvcLog(b) }; for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"after-return-level", "package p\nfunc BenchmarkX(b *testing.B){ return; b.Log(benchLevel()); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"level-overwritten", "package p\nfunc BenchmarkX(b *testing.B){ lvl := benchLevel(); lvl = \"x\"; b.Log(lvl); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"level-then-const-assign", "package p\nfunc BenchmarkX(b *testing.B){ lvl := benchLevel(); lvl = f(); b.Log(lvl); b.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f() } }"},
	}
	for _, tc := range levelCases {
		fset := token.NewFileSet()
		file, err := parser.ParseFile(fset, "x.go", tc.src, 0)
		if err != nil {
			t.Fatalf("%s: %v", tc.name, err)
		}
		var fn *ast.FuncDecl
		for _, decl := range file.Decls {
			if fd, ok := decl.(*ast.FuncDecl); ok {
				fn = fd
			}
		}
		if fn == nil {
			t.Fatalf("%s: no func parsed", tc.name)
		}
		if benchNamesLevel(fn) {
			t.Errorf("%s: discarded level call credited level naming", tc.name)
		}
	}
	// A timed loop with no b.ResetTimer before it times the
	// one-time setup ahead of it as well: short bounds then
	// report setup cost (the figure moves with the bound, not
	// the code), and a ResetTimer after the loop covers
	// nothing. The ResetTimer must precede the b.N loop.
	timerCases := []struct {
		name string
		src  string
	}{
		{"no-reset", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"reset-after-loop", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ benchSink = f() }; b.ResetTimer() }"},
		{"reset-other-recv", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); other.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"reset-conditional", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); if false { b.ResetTimer() }; for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"reset-after-return", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); return; b.ResetTimer(); for i:=0;i<b.N;i++{ benchSink = f() } }"},
		{"reset-only-second-loop", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); for i:=0;i<b.N;i++{ benchSink = f() }; b.ResetTimer(); for j:=0;j<b.N;j++{ benchSink = f() } }"},
		{"reset-dead-cond-loop", "package p\nfunc BenchmarkX(b *testing.B){ b.Log(1); b.ResetTimer(); for i:=0;i<b.N && false;i++{ benchSink = f() } }"},
	}
	for _, tc := range timerCases {
		fset := token.NewFileSet()
		file, err := parser.ParseFile(fset, "x.go", tc.src, 0)
		if err != nil {
			t.Fatalf("%s: %v", tc.name, err)
		}
		var fn *ast.FuncDecl
		for _, decl := range file.Decls {
			if fd, ok := decl.(*ast.FuncDecl); ok {
				fn = fd
			}
		}
		if fn == nil {
			t.Fatalf("%s: no func parsed", tc.name)
		}
		if benchTimerCoversTimedLoop(fn) {
			t.Errorf("%s: missing/late ResetTimer credited timed-region coverage", tc.name)
		}
	}
}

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
