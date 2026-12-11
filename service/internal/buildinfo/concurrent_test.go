package buildinfo

import (
	"strings"
	"sync"
	"testing"
)

// TestStringConcurrent pins the sync.Once lazy init: concurrent first
// callers must all observe the one computed line, with no torn read of
// stringValue. Under `go test -race` a missing Once would race here.
func TestStringConcurrent(t *testing.T) {
	want := String()
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if got := String(); got != want || !strings.HasPrefix(got, "resembl-service build: go ") {
				t.Errorf("concurrent String() = %q, want %q", got, want)
			}
			_ = Shipped()
			_ = RaceEnabled()
		}()
	}
	wg.Wait()
}
