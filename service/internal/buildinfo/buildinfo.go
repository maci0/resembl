// Package buildinfo names the build mode a binary was linked in.
//
// The deployment builds strip symbol/DWARF info (-ldflags '-s -w') and
// trim paths (-trimpath), so a profile or timing taken from such a
// binary cannot be read back from the artifact alone. Naming the mode
// on the version line and in the startup log keeps a figure from a
// stripped, race-instrumented or plain build being compared as if it
// were the shipped mode. Race mode is reported from the build itself
// (the race detector cannot be removed at runtime), never guessed.
package buildinfo

import (
	"fmt"
	"runtime"
	"runtime/debug"
	"strings"
)

// RaceEnabled reports whether this binary was built with the race
// detector. It is a compile-time fact of the build, not a runtime
// setting: a -race build of the same sources behaves (and times)
// differently from the shipped build.
func RaceEnabled() bool {
	return raceEnabled
}

// String returns one line naming the toolchain and build mode, for a
// version line or a log header. The -s -w / stripped fact is not
// recoverable from debug.ReadBuildInfo (it records settings, not
// linker symbol stripping), so it is not claimed here; the line names
// race mode, the recorded -gcflags and the module version.
func String() string {
	version := "devel"
	info, ok := debug.ReadBuildInfo()
	if ok && info.Main.Version != "" {
		version = info.Main.Version
	}
	var mode string
	switch {
	case raceEnabled:
		mode = "race-instrumented (not the shipped mode; timings are not comparable)"
	case !ok:
		mode = "unknown mode (no build settings recorded; not known to be the shipped mode)"
	default:
		mode = "optimized (shipped mode: no race detector)"
		for _, setting := range info.Settings {
			if setting.Key == "-gcflags" && optimizationDisabled(setting.Value) {
				mode = fmt.Sprintf("unoptimized (-gcflags %s; not the shipped mode; timings are not comparable)", setting.Value)
			}
		}
	}
	return fmt.Sprintf("resembl-service build: go %s %s/%s %s; race=%v; module %s",
		runtime.Version(), runtime.GOOS, runtime.GOARCH, mode, raceEnabled, version)
}

// optimizationDisabled reports whether a recorded -gcflags value turns
// off optimization (-N) or inlining (-l) for any package pattern
// ("all=-N -l", "-N", "example.com/pkg=-l").
func optimizationDisabled(gcflags string) bool {
	for _, field := range strings.Fields(gcflags) {
		if _, flag, found := strings.Cut(field, "="); found {
			field = flag
		}
		if field == "-N" || field == "-l" {
			return true
		}
	}
	return false
}
