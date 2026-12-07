package buildinfo

import (
	"strings"
	"testing"
)

func TestStringNamesBuildMode(t *testing.T) {
	line := String()
	if !strings.HasPrefix(line, "resembl-service build: go ") {
		t.Fatalf("version line does not name the build: %q", line)
	}
	if raceEnabled {
		if !strings.Contains(line, "race-instrumented") || !strings.Contains(line, "race=true") {
			t.Fatalf("race build not named as such: %q", line)
		}
	} else {
		if !strings.Contains(line, "optimized") || !strings.Contains(line, "race=false") {
			t.Fatalf("shipped mode not named as such: %q", line)
		}
	}
	if RaceEnabled() != raceEnabled {
		t.Fatalf("RaceEnabled disagrees with the compiled build tag")
	}
}
