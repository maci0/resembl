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
// smallest timeout whose +5s wraps (MaxInt64-5s+1ns) is pinned by
// TestWriteTimeoutOneNanosecondEachSide, which judges the same
// saturated verdict from both sides of the fit edge; repeating it
// here would only rebuild the same server.
func TestWriteTimeoutSaturatesAtMaxDuration(t *testing.T) {
	judged := 0
	for _, timeout := range []string{"2562047h47m16.854775807s", "2562047h47m16s"} {
		judged++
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
			t.Fatalf(
				"timeout %s: WriteTimeout %v, want saturated max", timeout, server.WriteTimeout,
			)
		}
	}
	// Vacuity guard: an emptied table would judge no saturated timeout
	// and pass, letting a wrapping WriteTimeout merge unchecked.
	if judged != 2 {
		t.Fatalf("judged %d saturated-timeout cases, want 2 (table truncated?)", judged)
	}
}

// TestReadHeaderTimeoutNeverExceedsRequestTimeout pins the header-read
// bound against the per-request timeout: the fixed 5s header window is
// a ceiling for ordinary timeouts, but a -timeout below 5s (here 1s)
// must not let the header phase outlive the per-request deadline the
// operator asked for -- http.Server uses ReadHeaderTimeout in place of
// ReadTimeout for the header phase, so 5s there silently stretches a
// 1s request bound to 5s.  At and above 5s the window stays exactly 5s.
func TestReadHeaderTimeoutNeverExceedsRequestTimeout(t *testing.T) {
	judged := 0
	for _, tc := range []struct {
		timeout string
		want    time.Duration
	}{
		{"1s", time.Second},
		{"5s", 5 * time.Second},
		{"30s", 5 * time.Second},
	} {
		judged++
		server, engine, err := newServer(args(t, map[string]string{
			"listen": "127.0.0.1:9", "timeout": tc.timeout,
		}))
		if engine != nil {
			defer engine.CloseIdleConnections()
		}
		if err != nil {
			t.Fatalf("timeout %s rejected: %v", tc.timeout, err)
		}
		if server.ReadHeaderTimeout != tc.want {
			t.Fatalf(
				"timeout %s: ReadHeaderTimeout %v, want %v (never above the per-request timeout, capped at 5s)",
				tc.timeout, server.ReadHeaderTimeout, tc.want,
			)
		}
		if server.ReadHeaderTimeout > server.ReadTimeout {
			t.Fatalf(
				"timeout %s: ReadHeaderTimeout %v exceeds ReadTimeout %v",
				tc.timeout, server.ReadHeaderTimeout, server.ReadTimeout,
			)
		}
	}
	// Vacuity guard, as above: pin the three judged windows so a
	// truncated table cannot pass on no header bound at all.
	if judged != 3 {
		t.Fatalf("judged %d read-header-timeout cases, want 3 (table truncated?)", judged)
	}
}

// TestShutdownDrainCoversRequestTimeout pins the shutdown drain
// window against the per-request timeout: main()'s drain context was
// a fixed 30s, so with -timeout=1h a SIGTERM landing mid-query cut
// the in-flight request at 30s -- Shutdown returned on the expired
// drain context and the process exited with most of the handler's
// budget unused, contradicting the drain-instead-of-kill contract.
// The drain must cover at least one full per-request timeout, and
// keep the historical 30s floor for shorter timeouts.
func TestShutdownDrainCoversRequestTimeout(t *testing.T) {
	judged := 0
	for _, tc := range []struct {
		timeout string
		want    time.Duration
	}{
		{"1s", 30 * time.Second},
		{"30s", 30 * time.Second},
		{"1h", time.Hour},
	} {
		judged++
		server, engine, err := newServer(args(t, map[string]string{
			"listen": "127.0.0.1:9", "timeout": tc.timeout,
		}))
		if engine != nil {
			defer engine.CloseIdleConnections()
		}
		if err != nil {
			t.Fatalf("timeout %s rejected: %v", tc.timeout, err)
		}
		if got := shutdownDrainTimeout(server); got != tc.want {
			t.Fatalf(
				"timeout %s: drain %v, want %v (covers the per-request timeout, floored at 30s)",
				tc.timeout, got, tc.want,
			)
		}
	}
	// Vacuity guard, as above: pin the three judged windows so a
	// truncated table cannot pass on no drain bound at all.
	if judged != 3 {
		t.Fatalf("judged %d shutdown-drain cases, want 3 (table truncated?)", judged)
	}
}
