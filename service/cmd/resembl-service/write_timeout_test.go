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

// TestWriteTimeoutSaturatesAtMaxDuration pins the overflow guard:
// time.Duration is int64 nanoseconds, so timeout+5s at a near-max
// timeout wraps negative. Max duration is ~2562047h47m16.85s.
func TestWriteTimeoutSaturatesAtMaxDuration(t *testing.T) {
	for _, timeout := range []string{"2562047h47m16.854775807s", "2562047h47m16s"} {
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
