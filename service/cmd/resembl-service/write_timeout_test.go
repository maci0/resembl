package main

import (
	"math"
	"testing"
	"time"
)

// TestWriteTimeoutExactFit pins the guard's boundary from below: a
// timeout exactly MaxInt64-5s adds 5s to exactly MaxInt64 with no wrap,
// so the result is the max by arithmetic, not by saturation. Together
// with the saturation cases this pins both sides of the fit.
func TestWriteTimeoutExactFit(t *testing.T) {
	server, engine, err := newServer(args(t, map[string]string{
		"listen": "127.0.0.1:9", "timeout": "2562047h47m11.854775807s",
	}))
	if engine != nil {
		defer engine.CloseIdleConnections()
	}
	if err != nil {
		t.Fatalf("exact-fit timeout rejected: %v", err)
	}
	if server.WriteTimeout != time.Duration(math.MaxInt64) {
		t.Fatalf("WriteTimeout %v, want exactly max", server.WriteTimeout)
	}
}

// TestWriteTimeoutOneNanosecondEachSide pins the fit to the
// nanosecond: MaxInt64-5s-1ns must reach MaxInt64-1ns by plain
// addition (no saturation -- the value is one ns short of the max),
// and MaxInt64-5s+1ns must saturate, since the +5s sum wraps by
// exactly 1ns to MinInt64. A guard written with <=, or with the
// slack off by any amount, flips one of the two.
func TestWriteTimeoutOneNanosecondEachSide(t *testing.T) {
	maximum := time.Duration(math.MaxInt64)
	below, belowEngine, err := newServer(args(t, map[string]string{
		"listen": "127.0.0.1:9", "timeout": "2562047h47m11.854775806s",
	}))
	if belowEngine != nil {
		defer belowEngine.CloseIdleConnections()
	}
	if err != nil {
		t.Fatalf("one-ns-below-fit timeout rejected: %v", err)
	}
	if below.WriteTimeout != maximum-1 {
		t.Fatalf("WriteTimeout %v, want max-1ns (plain addition, no saturation)", below.WriteTimeout)
	}
	above, aboveEngine, err := newServer(args(t, map[string]string{
		"listen": "127.0.0.1:9", "timeout": "2562047h47m11.854775808s",
	}))
	if aboveEngine != nil {
		defer aboveEngine.CloseIdleConnections()
	}
	if err != nil {
		t.Fatalf("one-ns-above-fit timeout rejected: %v", err)
	}
	if above.WriteTimeout != maximum {
		t.Fatalf("WriteTimeout %v, want saturated max", above.WriteTimeout)
	}
}

// TestWriteTimeoutSaturatesAtMaxDuration pins the overflow guard:
// time.Duration is int64 nanoseconds, so timeout+5s at a near-max
// timeout wraps negative. Max duration is ~2562047h47m16.85s.  The
// first case is one nanosecond past the exact-fit boundary
// (MaxInt64-5s+1ns): the smallest timeout whose +5s wraps, so a guard
// with an off-by-one at the fit edge fails here.
func TestWriteTimeoutSaturatesAtMaxDuration(t *testing.T) {
	for _, timeout := range []string{"2562047h47m11.854775808s", "2562047h47m16.854775807s", "2562047h47m16s"} {
		server, engine, err := newServer(args(t, map[string]string{
			"listen": "127.0.0.1:9", "timeout": timeout,
		}))
		if engine != nil {
			defer engine.CloseIdleConnections()
		}
		if err != nil {
			t.Fatalf("timeout %s rejected: %v", timeout, err)
		}
		if server.WriteTimeout < server.ReadTimeout || server.WriteTimeout <= 0 {
			t.Fatalf("timeout %s: WriteTimeout %v wrapped", timeout, server.WriteTimeout)
		}
		if server.WriteTimeout != time.Duration(math.MaxInt64) {
			t.Fatalf("timeout %s: WriteTimeout %v, want saturated max", timeout, server.WriteTimeout)
		}
	}
}
