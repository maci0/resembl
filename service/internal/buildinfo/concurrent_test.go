package buildinfo

import (
	"runtime/debug"
	"strings"
	"sync"
	"testing"
)

// TestStringConcurrent pins the sync.Once lazy init: concurrent first
// callers must all observe the one computed line, with no torn read of
// stringValue. Under `go test -race` a missing Once would race here.
//
// Test order matters for that claim: this test is declared first in
// the package, so `go test` runs it before any other test in this
// package has called String/Shipped, and its concurrent first callers
// are the ones that fire the Once. Calling want := String() above
// would warm the cache single-threaded and the goroutines below
// would only re-read the published value, racing with nothing even
// if the Once were dropped. The verdict each goroutine observes is
// therefore compared against shippedVerdict computed directly here
// (the same rule String/Shipped share), never against a warmed
// Shipped() call.
func TestStringConcurrent(t *testing.T) {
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
			info, ok := debug.ReadBuildInfo()
			wantShipped := shippedVerdict(raceEnabled, ok, info.Settings)
			if Shipped() != wantShipped {
				t.Errorf("concurrent Shipped() = %v, want %v for line %q", Shipped(), wantShipped, got)
			}
			_ = RaceEnabled()
		}()
	}
	wg.Wait()
}
