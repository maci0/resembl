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
	// The verdict under test is agreement, not the shipped claim
	// itself: a plain `go test` on a host whose default is CGO on (or
	// any other non-shipped setting) correctly names its own build
	// not-shipped. Demanding "optimized (shipped…)" whenever race
	// and coverage are absent fails such a clean build for naming
	// itself truthfully — a gate failing an unchanged build. The
	// cases name their reason; shipped-ness is whatever the line
	// says, cross-checked against Shipped() below.
	if raceEnabled {
		if !strings.Contains(line, "race-instrumented") || !strings.Contains(line, "race=true") {
			t.Fatalf("race build not named as such: %q", line)
		}
	} else if strings.Contains(line, "coverage-instrumented") {
		// A `go test -cover` run (Makefiles and CI run `go test -race`,
		// which implies coverage, but a plain `go test -cover` compiles
		// this package instrumented): the line must name that, not the
		// shipped mode, or a timing from it passes as shipped.
		if !strings.Contains(line, "race=false") {
			t.Fatalf("coverage build not named as such: %q", line)
		}
	} else if Shipped() {
		if !strings.Contains(line, "optimized") || !strings.Contains(line, "race=false") {
			t.Fatalf("shipped mode not named as such: %q", line)
		}
	} else if !strings.Contains(line, "not the shipped mode") && !strings.Contains(line, "unknown mode") {
		t.Fatalf("non-shipped build not named as such: %q", line)
	}
	if RaceEnabled() != raceEnabled {
		t.Fatalf("RaceEnabled disagrees with the compiled build tag")
	}
	// Shipped must agree with the verdict the line names: a metrics
	// exposition labels its latency series from it, so the two must
	// never disagree.
	if Shipped() && (raceEnabled || strings.Contains(line, "not the shipped mode") || strings.Contains(line, "unknown mode")) {
		t.Fatalf("Shipped claims shipped but the line names otherwise: %q", line)
	}
	if !Shipped() && !raceEnabled && !strings.Contains(line, "not the shipped mode") && !strings.Contains(line, "unknown mode") {
		t.Fatalf("Shipped denies shipped but the line claims it: %q", line)
	}
}
