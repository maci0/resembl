package service

import (
	"context"
	"testing"
	"time"
)

// Python parse_instant truth table (resembl/clock.py): the Go mirror must
// agree, since the same RESEMBL_NOW validates in one process, fails fast
// in the other.
func TestNewNowValidationAgreesWithPythonOffsets(t *testing.T) {
	valid := []string{
		"2024-06-01T12:00:00+00:00:00",
		"2024-06-01T12:00:00+000000",
		"2024-06-01T12:00:00+00",
		"2024-06-01T12:00:00+0530",
		"2024-06-01T12:00:00+0000",
		"2024-06-01T12:00:00Z",
		"2024-06-01T12:00:00.123456789+00:00",
		// Negative offsets take the same range path as positive ones
		// (the sign byte is preserved, the digits are checked unsigned):
		// -23:59 is in range, and a fractional offset-second on a zero
		// offset is a known small offset, not ISO's unknown -00:00.
		"2024-06-01T12:00:00-05:30",
		"2024-06-01T12:00:00-23:59",
		"2024-06-01T12:00:00-0530",
		"2024-06-01T12:00:00-05",
		"2024-06-01T12:00:00+00:00:00.5",
		"2024-06-01T12:00:00-00:00:00.5",
		"2024-06-01T12:00:00-00:00:00.123",
		// Boundary seconds: 59 is the last valid offset second in both
		// spellings (colon and compact); 60 is in invalid below. A
		// non-zero offset second must not be folded into the unknown
		// -00:00 rejection (Python accepts +00:00:01 as a 1s offset).
		"2024-06-01T12:00:00+23:59:59",
		"2024-06-01T12:00:00+235959",
		"2024-06-01T12:00:00+00:00:01",
		"2024-06-01T12:00:00+00:00:00.9999999",
		// Compact HHMMSS offsets take a fractional offset second in
		// Python (fromisoformat), unlike the hour/minute forms in
		// the divergence block below.
		"2024-06-01T12:00:00+000000.5",
		"2024-06-01T12:00:00-000000.5",
		"2024-06-01T12:00:00+235959.5",
		// Comma fractional separator on the offset second, and on the
		// time part: Python fromisoformat accepts ',' like '.', Go's
		// parsers do not -- commaFractionIndex/fractionSep name both.
		"2024-06-01T12:00:00+000000,5",
		"2024-06-01T12:00:00+00:00:00,5",
		"2024-06-01T12:00:00-000000,5",
		"2024-06-01T12:00:00-00:00:00,5",
		"2024-06-01T12:00:00,5+00:00",
		"2024-06-01T12:00:00,5Z",
		"2024-06-01T12:00:00,5",
		// Shape forms Python's gate accepts: naive (read as UTC by
		// callers), lowercase t/z, and space separator. All were
		// verified valid in Go as well; pinning them stops a future
		// normalizeOffset/layout tightening from silently diverging
		// from parse_instant on these spellings.
		"2024-06-01T12:00:00",
		"2024-06-01t12:00:00Z",
		"2024-06-01t12:00:00z",
		"2024-06-01T12:00:00z",
		"2024-06-01 12:00:00Z",
		"2024-06-01 12:00:00+00:00",
	}
	invalid := []string{
		"2024-06-01T12:00:00+24:00",
		"2024-06-01T12:00:00+23:60",
		"2024-06-01T12:00:00-24:00",
		"2024-06-01T12:00:00-23:60",
		"2024-06-01T12:00:00-2400",
		"2024-06-01T12:00:00+23:59:60",
		"2024-06-01T12:00:00-00:00:60",
		"2024-06-01T12:00:00+235960",
		"2024-06-01T12:00:00+000060",
		"2024-06-01T12:00:00-235960",
		"2024-06-01T12:00:00+24",
		"2024-06-01T12:00:00+2400",
		// Calendar-range rejects both parsers agree on (Feb 30, month
		// 13): pinning them here stops a layout change that normalizes
		// an out-of-range field instead of rejecting it.
		"2024-02-30T12:00:00Z",
		"2024-13-01T12:00:00Z",
		// Fractional hour/minute offsets, a bare trailing dot, and junk
		// after a fractional offset second: Python's parse_instant
		// rejects all of these (fromisoformat refuses the fractional
		// tail on the HH and HHMM spellings, and any non-digit tail on
		// HHMMSS/HH:MM:SS), and Go's validator now does too (it
		// previously truncated at the dot and accepted; Go's
		// normalizeOffset once truncated at the dot and accepted
		// them; rejecting them now). The negative spellings diverge
		// identically, and truncation at the FIRST dot also swallowed
		// a second dot (".5.5", "..5"): all are rejects here now, not
		// a separate known-divergence block.
		"2024-06-01T12:00:00+00.5",
		"2024-06-01T12:00:00+00.",
		"2024-06-01T12:00:00+0000.5",
		"2024-06-01T12:00:00+0000.",
		"2024-06-01T12:00:00+000000.",
		"2024-06-01T12:00:00+00:00:00.",
		"2024-06-01T12:00:00+00:00:00.5junk",
		"2024-06-01T12:00:00+0000.5junk",
		"2024-06-01T12:00:00+000000.5junk",
		// The fraction-tail gate is sign-blind: negative spellings
		// reject identically.
		"2024-06-01T12:00:00-00.5",
		"2024-06-01T12:00:00-00.",
		"2024-06-01T12:00:00-0000.5",
		"2024-06-01T12:00:00-0000.",
		"2024-06-01T12:00:00-000000.",
		"2024-06-01T12:00:00-00:00:00.",
		"2024-06-01T12:00:00-00:00:00.5junk",
		"2024-06-01T12:00:00-000000.5junk",
		"2024-06-01T12:00:00+00.5junk",
		// A second dot (or an empty fraction followed by one) in the
		// fractional offset second rejects too: the tail after the
		// first separator must be digits only.
		"2024-06-01T12:00:00+00:00:00.5.5",
		"2024-06-01T12:00:00+000000.5.5",
		"2024-06-01T12:00:00+00:00:00..5",
		"2024-06-01T12:00:00+000000..5",
		"2024-06-01T12:00:00-00:00:00.5.5",
		"2024-06-01T12:00:00-000000.5.5",
		// Comma spellings of the same rejects: a fraction on HH/HHMM,
		// a bare comma, junk after the fraction, a second separator.
		"2024-06-01T12:00:00+00,5",
		"2024-06-01T12:00:00+0000,5",
		"2024-06-01T12:00:00+00:00,5",
		"2024-06-01T12:00:00+000000,",
		"2024-06-01T12:00:00+00:00:00,",
		"2024-06-01T12:00:00+00:00:00,5junk",
		"2024-06-01T12:00:00+000000,5junk",
		"2024-06-01T12:00:00+00:00:00,5,5",
		"2024-06-01T12:00:00+000000,5,5",
		"2024-06-01T12:00:00+00:00:00,5.5",
		"2024-06-01T12:00:00-00,5",
		"2024-06-01T12:00:00-0000,5",
		"2024-06-01T12:00:00-000000,",
		"2024-06-01T12:00:00-00:00:00,5junk",
		"2024-06-01T12:00:00-000000,5.5",
		"2024-06-01T12:00:00+00,5junk",
		// Time-part comma with a non-digit or empty tail.
		"2024-06-01T12:00:00,+00:00",
		"2024-06-01T12:00:00,5junk+00:00",
		"2024-06-01T12:00:00,5.5+00:00",
	}
	// One stateless allow-all authorizer serves every New below: New only
	// nil-checks it, so hoisting the closure out of the loops avoids a
	// fresh allocation per spelling.
	authority := authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil })
	// -000000: Python accepts, Go rejects -- asserted separately so
	// the known divergence names itself instead of hiding in a list.
	judgedDivergent := 0
	for _, v := range []string{"2024-06-01T12:00:00-000000"} {
		judgedDivergent++
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authority, okEngine{}, "index", 1, time.Second); err == nil {
			t.Errorf("RESEMBL_NOW=%q accepted; Python accepts unknown offset in this spelling -- update the parity note", v)
		}
	}
	if judgedDivergent != 1 {
		t.Fatalf("judged %d divergent spellings, want 1 (table truncated?)", judgedDivergent)
	}
	judgedValid := 0
	for _, v := range valid {
		judgedValid++
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authority, okEngine{}, "index", 1, time.Second); err != nil {
			t.Errorf("RESEMBL_NOW=%q rejected, Python accepts", v)
		}
	}
	if judgedValid != 34 {
		t.Fatalf("judged %d valid spellings, want 34 (table truncated?)", judgedValid)
	}
	judgedInvalid := 0
	for _, v := range invalid {
		judgedInvalid++
		t.Setenv("RESEMBL_NOW", v)
		if _, err := New(authority, okEngine{}, "index", 1, time.Second); err == nil {
			t.Errorf("RESEMBL_NOW=%q accepted, Python rejects", v)
		}
	}
	if judgedInvalid != 57 {
		t.Fatalf("judged %d invalid spellings, want 57 (table truncated?)", judgedInvalid)
	}
}
