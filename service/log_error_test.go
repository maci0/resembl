package service

import (
	"bytes"
	"context"
	"encoding/json"
	"log"
	"net/http"
	"net/http/httptest"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

// logCapture is safe for concurrent log writes and reads: the stdlib
// logger serializes its own writes, but a bare bytes.Buffer read here
// would race any goroutine still logging after ServeHTTP returns.
type logCapture struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (c *logCapture) Write(p []byte) (int, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.buf.Write(p)
}

func (c *logCapture) String() string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.buf.String()
}

func TestEngineErrorsCannotForgeLogRecords(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		_ = json.NewEncoder(w).Encode(map[string]string{"error": "worker\r\nforged\t\x1b[31m\x7f"})
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	handler, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := handler.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	var captured logCapture
	// Inject a per-service logger instead of swapping the process-global
	// log output: log.SetOutput races every other goroutine still logging
	// through the standard logger (and captures unrelated tests' lines),
	// while handler.logger is read-only after construction, so this
	// capture is scoped to exactly this handler's goroutines.
	handler.logger.Store(log.New(&captured, "", 0))
	response := httptest.NewRecorder()
	handler.ServeHTTP(response, httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("status=%d, body=%s", response.Code, response.Body)
	}
	text := captured.String()
	if strings.ContainsAny(text, "\r\t\x1b\x7f") || strings.Count(text, "\n") != 2 {
		t.Fatalf("engine error escaped its log record: %q", text)
	}
	if !strings.Contains(text, "workerforged[31m") {
		t.Fatalf("engine detail missing from log: %q", text)
	}
}

// TestSafeLogPathLanesMatchScalarMapOracle pins every safeLogPath lane
// to the strings.Map spelling its docstring calls byte-identical:
// the clean fast path returns p unchanged, the valid-UTF-8 byte arm
// strips controls without decoding, and invalid UTF-8 routes to Map
// (whose U+FFFD replacement sizes differ from the valid arm). Exact
// output contract: a stripped control reaching a log line forges a
// record, and a clean id reaching the keep path must round-trip
// verbatim. Inputs mix dirty valid text (C0, DEL, C1 as C2 80..9F,
// U+2028/2029), clean text, invalid bytes alone and beside controls,
// and every single byte plus lead-byte pairs, so a byte-arm fault
// (a dropped C1 upper bound, a U+2028 tail misread, an invalid byte
// copied verbatim) fails here rather than shipping behind the
// spot checks above. The dirty count is asserted nonzero per shape
// class the lanes branch on, so the pin cannot pass by refusing
// every input or by never taking the valid-strip arm.
func TestSafeLogPathLanesMatchScalarMapOracle(t *testing.T) {
	mapOracle := func(p string) string {
		return strings.Map(func(ch rune) rune {
			if ch < 0x20 || (ch >= 0x7f && ch <= 0x9f) || ch == '\u2028' || ch == '\u2029' {
				return -1
			}
			return ch
		}, p)
	}
	inputs := []string{
		"", "abc", "a\x00b", "a\x1fb", "a\x7fb", "a\rb\nc\td",
		"é", "aéb", "\u0080", "\u009f", "a\u0085b", "\u2028", "\u2029", "x\u2028y",
		"\xff", "a\xffb", "\xc2\x80", "\xc2\x9f", "\xc2\xa0", "\xe2\x80\xa8", "\xe2\x80\xa9", "\xe2\x80\xaa",
		"\xc2", "\xe2\x80", "ok\xc2\x80mid\xfftail\u2028end\x01",
		"\xed\xa0\x80", "\xf0\x9f\x98\x80", "mix\u0080\xff\u2029\x7f\x1fend",
	}
	for b := 0; b < 256; b++ {
		inputs = append(inputs, string([]byte{byte(b)}), "a"+string([]byte{byte(b)})+"z")
	}
	for _, lead := range []byte{0xc2, 0xe2, 0xff, 0x80} {
		for b := 0; b < 256; b++ {
			inputs = append(inputs, string([]byte{lead, byte(b)}))
			inputs = append(inputs, string([]byte{lead, byte(b), 'x'}))
		}
	}
	cleanCount, validStrip, invalidCount := 0, 0, 0
	for _, in := range inputs {
		want := mapOracle(in)
		if got := safeLogPath(in); got != want {
			t.Fatalf("safeLogPath(%q) = %q, want Map oracle %q", in, got, want)
		}
		clean, valid := classifyLogPath(in)
		switch {
		case clean:
			if !valid || !safeLogPathClean(in) {
				t.Fatalf("classifyLogPath(%q) = clean,valid=%v,%v but safeLogPathClean disagrees", in, clean, valid)
			}
			cleanCount++
		case valid:
			if got := safeLogPath(in); got == in {
				t.Fatalf("safeLogPath(%q) left a control rune in place on the valid-strip arm", in)
			}
			validStrip++
		default:
			invalidCount++
		}
		if safeLogPathClean(in) != (safeLogPath(in) == in) {
			t.Fatalf("safeLogPathClean(%q)=%v but safeLogPath changed=%v", in, safeLogPathClean(in), safeLogPath(in) != in)
		}
	}
	if cleanCount == 0 || validStrip == 0 || invalidCount == 0 {
		t.Fatalf("lane coverage vacuous: clean=%d validStrip=%d invalid=%d", cleanCount, validStrip, invalidCount)
	}
	// asciiEqualFold is the fused gate+fold every protocol-token
	// comparison (bearer, localhost, application/json) now runs: its
	// oracle is the gate it replaced, isASCII(s) && EqualFold(s,want)
	// for the lower-case ASCII literals callers pass. Unicode folds
	// into ASCII (long s, Kelvin sign) must reject exactly as the
	// gate rejected them; a byte-arm that only folded case would
	// admit them. The expected verdict is computed from the oracle,
	// never from the fold itself.
	for _, want := range []string{"bearer", "application/json", "localhost"} {
		candidates := []string{want, strings.ToUpper(want), want + " ", " " + want, "", "\xff" + want}
		for b := 0; b < 256; b++ {
			candidates = append(candidates, string([]byte{byte(b)})+want[1:])
		}
		candidates = append(candidates, "bearſ", "K", "K", "ſ", "bearer\x7f")
		for _, s := range candidates {
			oracle := isASCII(s) && strings.EqualFold(s, want)
			if got := asciiEqualFold(s, want); got != oracle {
				t.Fatalf("asciiEqualFold(%q, %q) = %v, want gate oracle %v", s, want, got, oracle)
			}
		}
	}
	// appendJSONString's contract is Marshal's spelling (HTML
	// escaping included); writeError's envelope pin only sampled
	// four messages. Drive every byte lane: printable runs, the
	// escaped controls and quote/backslash, HTML metacharacters,
	// DEL, valid multibyte (kept verbatim), U+2028/2029 (escaped),
	// and invalid bytes (U+FFFD) alone and beside escapes, so a
	// lane fault in the run-copy bounds ships here first.
	jsonInputs := []string{"", "abc", "a<b>&c", "quote \" backslash \\", "nl\n cr\r tab\t bs\b ff\f", "é\u2028\u2029", "\x00\x01\x1f\x7f", "\xff\xfe invalid", "emoji \xf0\x9f\x98\x80", "<script>", "&amp;"}
	for b := 0; b < 256; b++ {
		jsonInputs = append(jsonInputs, string([]byte{byte(b)}))
	}
	for _, lead := range []byte{0xc2, 0xe2, 0xff} {
		for b := 0; b < 256; b++ {
			jsonInputs = append(jsonInputs, string([]byte{lead, byte(b)}))
		}
	}
	for _, in := range jsonInputs {
		want, err := json.Marshal(in)
		if err != nil {
			t.Fatal(err)
		}
		if got := appendJSONString(nil, in); string(got) != string(want) {
			t.Fatalf("appendJSONString(%q) = %q, want Marshal %q", in, got, want)
		}
	}
	// appendQuoted and the pre-quoted label tables: the fast copy
	// lane is valid only for printable ASCII without quote or
	// backslash, and quotedLabelsOf's table lane must spell exactly
	// what the strconv.Quote fallback spells for the same pair.
	for _, s := range []string{"", "/v1/find", "2xx", "other", "a\"b", "a\\b", "tab\t", "é", "\x7f", "plain-._~"} {
		want := strconv.Quote(s)
		if got := string(appendQuoted(nil, s)); got != want {
			t.Fatalf("appendQuoted(%q) = %q, want Quote %q", s, got, want)
		}
	}
	for li, label := range latencyLabels {
		for ci, class := range latencyClasses {
			qLabel, qClass := quotedLabelsOf(label, class, li, ci)
			if qLabel != strconv.Quote(label) || qClass != strconv.Quote(class) {
				t.Fatalf("quotedLabelsOf(%q,%q,%d,%d) = (%q,%q), want Quote spellings", label, class, li, ci, qLabel, qClass)
			}
			fLabel, fClass := quotedLabelsOf("foreign\"label", "5xx", li, ci)
			if fLabel != strconv.Quote("foreign\"label") || fClass != strconv.Quote("5xx") {
				t.Fatalf("quotedLabelsOf fallback at (%d,%d) = (%q,%q)", li, ci, fLabel, fClass)
			}
		}
	}
}

// TestQuotedLabelsOfHalfMatchFallsBackToQuoteBoth pins the
// quotedLabelsOf lane the existing table loop misses. That loop
// only passes fully-matching (label, class, li, ci) tuples plus one
// foreign probe that mismatches BOTH lanes, so a fault returning
// the table spelling for the matching half only (qLabel from
// latencyLabelQuoted, qClass quoted, or vice versa) still passes.
// The resolver's contract is a fused test: the table lane is taken
// only when BOTH lanes match at the supplied indices; a half-match
// must Quote both. Indices are the valid-range precondition render
// supplies (latencyLabelIndex 0..4, statusClassIndexOfLabel 0..3);
// out-of-range indices are outside that contract and not probed.
func TestQuotedLabelsOfHalfMatchFallsBackToQuoteBoth(t *testing.T) {
	for li, label := range latencyLabels {
		for ci, class := range latencyClasses {
			qLabel, qClass := quotedLabelsOf(label, "foreign-class", li, ci)
			if qLabel != strconv.Quote(label) || qClass != strconv.Quote("foreign-class") {
				t.Fatalf("half-match (label ok) at (%d,%d) = (%q,%q), want both Quote", li, ci, qLabel, qClass)
			}
			qLabel, qClass = quotedLabelsOf("foreign\"label", class, li, ci)
			if qLabel != strconv.Quote("foreign\"label") || qClass != strconv.Quote(class) {
				t.Fatalf("half-match (class ok) at (%d,%d) = (%q,%q), want both Quote", li, ci, qLabel, qClass)
			}
			otherLabel := latencyLabels[(li+1)%len(latencyLabels)]
			otherClass := latencyClasses[(ci+1)%len(latencyClasses)]
			qLabel, qClass = quotedLabelsOf(otherLabel, otherClass, li, ci)
			if qLabel != strconv.Quote(otherLabel) || qClass != strconv.Quote(otherClass) {
				t.Fatalf("crossed pair at (%d,%d) = (%q,%q), want both Quote", li, ci, qLabel, qClass)
			}
			// Matching pair stays on the table lane (both Quote
			// spellings, identical bytes — pinned so a half-match
			// fault cannot hide by quoting the matching half too
			// in a way that changes nothing observable here; the
			// half-match cases above are the discriminators).
			qLabel, qClass = quotedLabelsOf(label, class, li, ci)
			if qLabel != latencyLabelQuoted[li] || qClass != latencyClassQuoted[ci] {
				t.Fatalf("match at (%d,%d) = (%q,%q), want table spellings", li, ci, qLabel, qClass)
			}
		}
	}
}
