package buildinfo

import (
	"runtime/debug"
	"strings"
	"sync"
	"testing"
)

// TestStringConcurrent pins the sync.Once lazy init: concurrent callers
// must all observe the one computed line, with no torn read of
// stringValue. Under `go test -race` a missing Once races here: the
// unlocked form re-writes stringValue/shippedValue on every call.
//
// Do NOT rely on test order to make this the first caller: the go tool
// presents files to the compiler in lexical order, so
// buildinfo_test.go's TestStringNamesBuildMode (which calls String and
// Shipped) runs before this file in a full-suite run, and concurrent_test.go
// is not first. The verdict each goroutine observes is therefore compared
// against shippedVerdict computed directly here (the same rule
// String/Shipped share), never against a warmed Shipped() call. Run
// alone (`-run TestStringConcurrent`) this test is still the first caller.
func TestStringConcurrent(t *testing.T) {
	// One expected verdict for all goroutines: settings are immutable
	// after start, so re-reading/re-scanning them per goroutine was
	// 64 identical parses. Hoisted; the race pin (concurrent String/
	// Shipped agreeing) is unchanged.
	info, ok := debug.ReadBuildInfo()
	// Guard nil before Settings: an unreadable build reports
	// (nil, false), and shippedVerdict correctly denies it -- reading
	// info.Settings unconditionally panics on exactly that fail-closed
	// path instead of pinning its verdict.
	var settings []debug.BuildSetting
	if info != nil {
		settings = info.Settings
	}
	wantShipped := shippedVerdict(raceEnabled, ok, settings)
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			got := String()
			if !strings.HasPrefix(got, "resembl-service build: go ") || !strings.Contains(got, "race=") {
				t.Errorf("concurrent String() = %q", got)
				return
			}
			// Every goroutine must observe the one verdict
			// shippedVerdict computes; before the Once existed two
			// first callers could publish different verdicts.
			if Shipped() != wantShipped {
				t.Errorf("concurrent Shipped() = %v, want %v for line %q", Shipped(), wantShipped, got)
			}
			_ = RaceEnabled()
		}()
	}
	wg.Wait()
}
