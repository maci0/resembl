package service

import (
	"context"
	"encoding/json"
	"errors"
	"math"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type okEngine struct{}

// TestReadCappedBodyRefusesNegativeCap pins the cap arithmetic:
// a negative cap would make LimitReader read nothing and report a
// false EOF (an empty reply reads as success), and cap+1 at
// MaxInt64 would wrap to a negative limit with the same verdict.
func TestReadCappedBodyRefusesNegativeCap(t *testing.T) {
	if _, _, err := readCappedBody(strings.NewReader("x"), -1, -1); err == nil {
		t.Fatal("negative cap: want refusal, got a complete empty reply")
	}
	data, atEOF, err := readCappedBody(strings.NewReader("x"), math.MaxInt, -1)
	if err != nil || !atEOF || string(data) != "x" {
		t.Fatalf("max cap: data=%q atEOF=%v err=%v, want the body at EOF", data, atEOF, err)
	}
}

func (okEngine) Find(_ context.Context, _ json.RawMessage) (json.RawMessage, error) {
	return json.RawMessage(`{"matches":[]}`), nil
}

type errBody struct{ err error }

func (e *errBody) Read([]byte) (int, error) { return 0, e.err }
func (e *errBody) Close() error             { return nil }

func TestBodyReadErrorIsNot413(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
	req.Body = &errBody{errors.New("connection reset")}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 400 {
		t.Fatalf("read error gave %d, want 400 (not misreported as 413)", w.Code)
	}
}

func TestReleaseErrorSurfaces(t *testing.T) {
	custody := &failReleaseCustody{}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(custody); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != 503 {
		t.Fatalf("release failure gave %d, want 503 (capacity unaccounted)", w.Code)
	}
}

type failReleaseCustody struct{}

func (*failReleaseCustody) Claim() (func() error, error) {
	return func() error { return errors.New("slot remove failed") }, nil
}

func TestEngineClientErrorIsRelayedAsItsStatus(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"top_n must be at most 1000"}`))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret","top_n":99999}`))
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != http.StatusBadRequest {
		t.Fatalf("engine 400 gave %d, want 400 (not masked as 503)", w.Code)
	}
	var env map[string]string
	if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil || env["error"] != "top_n must be at most 1000" {
		t.Fatalf("relayed envelope differs: %s", w.Body.String())
	}
}

func TestEngineServerErrorStays503(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadGateway)
		_, _ = w.Write([]byte(`{"error":"engine unavailable"}`))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`))
	w := httptest.NewRecorder()
	s.ServeHTTP(w, req)
	if w.Code != http.StatusServiceUnavailable {
		t.Fatalf("engine 502 gave %d, want 503", w.Code)
	}
	var env map[string]string
	if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil || env["error"] != "engine unavailable" {
		t.Fatalf("503 envelope differs: %s", w.Body.String())
	}
}

func TestInvalidUTF8BodyIsRejected(t *testing.T) {
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), fuzzEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	for path, body := range map[string]string{
		"/v1/find":       "{\"query\":\"ret\xff\"}",
		"/v1/find-batch": "{\"queries\":[\"ret\xff\"]}",
	} {
		t.Run(path, func(t *testing.T) {
			request := httptest.NewRequest(http.MethodPost, path, strings.NewReader(body))
			response := httptest.NewRecorder()
			s.ServeHTTP(response, request)
			if response.Code != http.StatusBadRequest {
				t.Fatalf("invalid UTF-8: status=%d body=%s", response.Code, response.Body)
			}
			var envelope map[string]string
			if err := json.Unmarshal(response.Body.Bytes(), &envelope); err != nil || envelope["error"] != "bad request body" {
				t.Fatalf("bad request envelope: %s, %v", response.Body, err)
			}
		})
	}
}

func TestInvalidUTF8EngineResponseIsRejected(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_, _ = w.Write([]byte("{\"matches\":[],\"note\":\"\xff\"}"))
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	response := httptest.NewRecorder()
	s.ServeHTTP(response, httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if response.Code != http.StatusBadGateway {
		t.Fatalf("invalid UTF-8 result: status=%d body=%q", response.Code, response.Body.Bytes())
	}
	var envelope map[string]string
	if err := json.Unmarshal(response.Body.Bytes(), &envelope); err != nil || envelope["error"] != "invalid engine response" {
		t.Fatalf("bad gateway envelope: %s, %v", response.Body, err)
	}
}

// TestCustodyClaimWrapsPastOccupiedSlots pins the slot probe lap:
// with capacity 3 and slot-00 held by another replica (pre-created
// on disk), two claims land on the remaining slots and a third is
// refused only after a full lap of exist failures. The wrap from
// the last slot back to 00 is where the modulo form and the
// counting form must agree, slot for slot.
func TestCustodyClaimWrapsPastOccupiedSlots(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.Mkdir(filepath.Join(dir, "slot-00"), 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 3)
	if err != nil {
		t.Fatal(err)
	}
	var releases []func() error
	for _, want := range []string{"slot-01", "slot-02"} {
		release, err := c.Claim()
		if err != nil {
			t.Fatalf("claim for %s: %v", want, err)
		}
		releases = append(releases, release)
		if st, err := os.Stat(filepath.Join(dir, want)); err != nil || !st.IsDir() {
			t.Fatalf("claim did not occupy %s: stat err=%v", want, err)
		}
	}
	if _, err := c.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatalf("third claim past full custody: %v, want ErrCapacity", err)
	}
	if err := releases[0](); err != nil {
		t.Fatal(err)
	}
	again, err := c.Claim()
	if err != nil {
		t.Fatalf("claim after freeing slot-01: %v", err)
	}
	if st, err := os.Stat(filepath.Join(dir, "slot-01")); err != nil || !st.IsDir() {
		t.Fatalf("re-claim did not re-occupy slot-01: %v", err)
	}
	if err := again(); err != nil {
		t.Fatal(err)
	}
	if err := releases[1](); err != nil {
		t.Fatal(err)
	}
}

// TestLocalEngineLoopbackGateUnchanged pins the construction-time
// loopback verdict for every hostname spelling the gate distinguishes:
// the hoisted hostname must give the same accept/refuse bits as the
// three-call form, including a Unicode fold lookalike and a non-loopback
// name. httptest servers supply the loopback cases; refuse cases carry
// no dial, so the endpoint string alone decides.
func TestLocalEngineLoopbackGateUnchanged(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	}))
	defer backend.Close()
	accept := []string{backend.URL, "http://LOCALHOST:9", "http://localhost:9", "http://127.0.0.1:9", "http://[::1]:9"}
	for _, endpoint := range accept {
		engine, err := NewLocalEngine(endpoint)
		if err != nil {
			t.Fatalf("accept %q: %v", endpoint, err)
		}
		engine.CloseIdleConnections()
	}
	refuse := []string{
		"https://127.0.0.1:9",      // scheme
		"http://example.test:9",    // non-loopback name
		"http://10.0.0.5:9",        // non-loopback IP
		"http://user@127.0.0.1:9",  // userinfo
		"http://127.0.0.1:9/find",  // path
		"http://127.0.0.1:9/?q=1",  // query
		"http://127.0.0.1:9/#frag", // fragment
		"http://ſocalhost:9",       // long-s fold lookalike, must not pass
		"http://łocalhost:9",       // non-ASCII letter, must not pass
		"http://",                  // empty host
	}
	for _, endpoint := range refuse {
		if _, err := NewLocalEngine(endpoint); err == nil {
			t.Fatalf("refuse %q: engine accepted", endpoint)
		}
	}
}

type completedCancelEngine struct{ cancel context.CancelFunc }

func (e completedCancelEngine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	e.cancel()
	return json.RawMessage(`{"matches":[]}`), nil
}

func TestCompletedEngineResponseReleasesCancelledRequestSlot(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), completedCancelEngine{cancel}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	request := httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)).WithContext(ctx)
	response := httptest.NewRecorder()
	s.ServeHTTP(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("completed query: %d %s", response.Code, response.Body)
	}
	second := httptest.NewRecorder()
	s.ServeHTTP(second, httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if second.Code != http.StatusOK {
		t.Fatalf("completed request quarantined capacity: next status=%d body=%s", second.Code, second.Body)
	}
	if len(s.slots) != 0 {
		t.Fatal("completed request retained an in-memory slot after cancellation")
	}
}

// TestCustodyZeroValueRefusedNotPanic pins the zero-capacity guard: a
// zero-value FileCustody (slots never built) must refuse a claim with
// an error, not panic integer-divide-by-zero at start%n.
func TestCustodyZeroValueRefusedNotPanic(t *testing.T) {
	c := &FileCustody{directory: t.TempDir()}
	release, err := c.Claim()
	if err == nil || release != nil {
		t.Fatalf("zero-value custody claim: release=%v err=%v, want refusal", release != nil, err)
	}
}

// TestAdvanceHintNeverRewinds pins hint monotonicity: a late release
// of a long-held claim used to Store(start+k) unconditionally,
// rewinding the round-robin behind arbitrarily many concurrent claims.
func TestAdvanceHintNeverRewinds(t *testing.T) {
	c := &FileCustody{directory: t.TempDir(), slots: make([]string, 3)}
	c.hint.Store(100)
	c.advanceHint(50)
	if got := c.hint.Load(); got != 100 {
		t.Fatalf("hint rewound to %d, want 100", got)
	}
	c.advanceHint(101)
	if got := c.hint.Load(); got != 101 {
		t.Fatalf("hint = %d, want 101", got)
	}
}

// TestAdvanceHintLateAdvanceAfterPeerWrapDoesNotRePoison pins the
// interleaved wrap: hintTargets guards the wrapping claim itself, but
// a peer whose advance is still pending when another claim wraps the
// hint (Add at MaxUint64 leaves 0) re-poisons it -- the late
// advanceHint sees cur=0 below its pre-wrap target and CAS-es the
// hint back across the wrap, so the next claim restarts at
// MaxUint64%n. advanceHint must compare in wrap-aware (serial)
// arithmetic: a pre-wrap target is behind a post-wrap hint.
func TestAdvanceHintLateAdvanceAfterPeerWrapDoesNotRePoison(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 3)
	if err != nil {
		t.Fatal(err)
	}
	// Claim A starts at MaxUint64-1 ((2^64-2)%3 == 2, so slot-02 at
	// k=0; advance target MaxUint64, no wrap for this claim).
	c.hint.Store(math.MaxUint64 - 1)
	release, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if got := c.hint.Load(); got != math.MaxUint64 {
		t.Fatalf("hint after claim A = %d, want MaxUint64", got)
	}
	// Peer claim B consumes the wrap: its Add leaves the hint at 0
	// and its own targets wrap, so B advances nothing. Landing B's
	// Add here stands in for that interleave.
	c.hint.Add(1)
	if got := c.hint.Load(); got != 0 {
		t.Fatalf("hint after peer wrap = %d, want 0", got)
	}
	// A's pending advance now lands at its pre-wrap target
	// (MaxUint64: the claim-time advance past slot-02). Plain
	// cur>=target CAS-es 0 back to MaxUint64; serial comparison
	// reads MaxUint64 as behind the post-wrap hint 0 and no-ops.
	// Drive advanceHint directly: the release closure no longer
	// advances (see TestCustodyReleaseDoesNotAdvanceHint), so
	// routing this through release() alone would pass even with a
	// plain comparison -- the hint would stay 0 because nothing
	// CAS-es at all, and a serial-compare regression would ship
	// green. The release below still pins that A's own release
	// leaves the post-wrap hint untouched.
	c.advanceHint(math.MaxUint64)
	if got := c.hint.Load(); got != 0 {
		t.Fatalf("late advance re-poisoned hint to %d across the wrap, want 0", got)
	}
	if err := release(); err != nil {
		t.Fatal(err)
	}
	if got := c.hint.Load(); got != 0 {
		t.Fatalf("release re-poisoned hint to %d across the wrap, want 0", got)
	}
	// The next claim starts post-wrap at 0 and advances normally.
	release, err = c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = release() }()
	if got := c.hint.Load(); got != 1 {
		t.Fatalf("hint after post-wrap claim = %d, want 1", got)
	}
}

// TestAdvanceHintAtUint64WrapDoesNotRePoison pins the hint arithmetic
// at the uint64 wrap: a claim starting at MaxUint64 lands k probes
// from a start whose start+k+1 wraps to a small value. Advancing to
// the unwrapped release target (start+k = MaxUint64) CAS-ed the hint
// back to MaxUint64 after the claim's Add had already wrapped it
// to 0, so every later claim restarted at MaxUint64 % n and the
// round-robin spread collapsed onto one slot permanently. The skip
// loses only the wrap claim's hint; the next claim advances normally.
func TestAdvanceHintAtUint64WrapDoesNotRePoison(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 3)
	if err != nil {
		t.Fatal(err)
	}
	c.hint.Store(math.MaxUint64)
	// MaxUint64 % 3 == 0, so the wrap claim lands slot-00 at k=0.
	release, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(filepath.Join(dir, "slot-00")); err != nil {
		t.Fatalf("wrap claim did not land slot-00: %v", err)
	}
	if err := release(); err != nil {
		t.Fatal(err)
	}
	if got := c.hint.Load(); got == math.MaxUint64 {
		t.Fatal("release re-poisoned hint to MaxUint64 across the wrap")
	}
	if got := c.hint.Load(); got != 0 {
		t.Fatalf("hint after wrap release = %d, want 0 (the claim's wrapped Add)", got)
	}
	// The next claim starts at the wrapped hint and advances
	// normally: start=0, lands slot-00 at k=0, hint moves to 1.
	release, err = c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = release() }()
	if got := c.hint.Load(); got != 1 {
		t.Fatalf("hint after post-wrap claim = %d, want 1", got)
	}
}

func TestConcurrentCustodyClaimReleaseChurn(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 4)
	if err != nil {
		t.Fatal(err)
	}
	// heldMu pairs each counter move with the custody operation it
	// counts: increment after Claim returns, decrement under the
	// same lock held across rel(). The old decrement-before-release
	// ordering let the counter interval end while the slot was
	// still held, masking a real over-capacity claim; decrementing
	// after rel() without holding the lock lets a peer re-claim the
	// freed slot and increment before the releaser decrements,
	// reading capacity+1 against a correct custody. Holding heldMu
	// across rel()+decrement closes that gap; increments stay
	// outside rel()/Claim.
	var heldMu sync.Mutex
	var held int64
	var maxHeld int64
	var acquired int64
	var wg sync.WaitGroup
	for w := 0; w < 16; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := 0; i < 100; i++ {
				rel, err := c.Claim()
				if err != nil {
					continue
				}
				atomic.AddInt64(&acquired, 1)
				heldMu.Lock()
				held++
				if held > maxHeld {
					maxHeld = held
				}
				heldMu.Unlock()
				// Hold heldMu across rel()+decrement so no peer
				// increment can land in the gap between this
				// slot's Remove and the decrement (a peer
				// re-claiming the freed slot would otherwise
				// read capacity+1 against a correct custody).
				heldMu.Lock()
				releaseErr := rel()
				held--
				heldMu.Unlock()
				if releaseErr != nil {
					t.Errorf("release: %v", releaseErr)
					return
				}
			}
		}()
	}
	wg.Wait()
	heldMu.Lock()
	defer heldMu.Unlock()
	if held != 0 {
		t.Fatalf("held = %d after churn, want 0", held)
	}
	if maxHeld > 4 {
		t.Fatalf("held peak %d exceeds capacity 4 (double claim)", maxHeld)
	}
	// The churn must have reached Claim at all: a Claim that always
	// refused (ErrCapacity or an error arm) left held/maxHeld at 0,
	// under the ceiling above, so the peak verdict passed over a
	// loop that never held a slot. Under 16 racers on 4 slots some
	// claims must land; refuse a churn that acquired nothing.
	if got := atomic.LoadInt64(&acquired); got == 0 {
		t.Fatal("concurrent churn acquired no slot in 1600 attempts (Claim never landed; peak verdict vacuous)")
	}
	var releases []func() error
	for i := 0; i < 4; i++ {
		rel, err := c.Claim()
		if err != nil {
			t.Fatalf("post-churn claim %d: %v", i, err)
		}
		releases = append(releases, rel)
	}
	if _, err := c.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatalf("5th claim: %v, want ErrCapacity", err)
	}
	for _, rel := range releases {
		if err := rel(); err != nil {
			t.Fatal(err)
		}
	}
}

func TestCustodyConcurrentDoubleRelease(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	rel, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	// Pin the release closure's contract under concurrent calls:
	// sync.Once runs Remove+sync exactly once, and every caller
	// observes the same releaseErr written inside that Once (the
	// Once's completion synchronizes the write before any Do
	// returns). A closure that removed without Once, or returned a
	// per-call error, would double-remove the slot under the eight
	// racing callers below.
	var wg sync.WaitGroup
	errs := make([]error, 8)
	for w := 0; w < 8; w++ {
		wg.Add(1)
		go func(w int) { defer wg.Done(); errs[w] = rel() }(w)
	}
	wg.Wait()
	for w, relErr := range errs {
		if relErr != nil {
			t.Fatalf("concurrent release %d: %v, want nil (one Remove, shared verdict)", w, relErr)
		}
	}
	again, err := c.Claim()
	if err != nil {
		t.Fatalf("reclaim after concurrent double release: %v", err)
	}
	if _, err := c.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatalf("second claim while held: %v, want ErrCapacity", err)
	}
	_ = again()
	if err := c.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}
	if err := c.Close(); err != nil {
		t.Fatalf("second Close: %v, want nil (idempotent)", err)
	}
	// Claim/release stay usable after Close via syncDirFile's
	// per-call open fallback (dirFile is nil from here on).
	rel2, err := c.Claim()
	if err != nil {
		t.Fatalf("claim after Close: %v, want per-call fallback", err)
	}
	if err := rel2(); err != nil {
		t.Fatalf("release after Close: %v", err)
	}
}

// TestCustodyConcurrentCloseWithClaim pins Close racing Claim and
// release: dirMu guards the dirFile snapshot only, and Stat+Sync
// runs on the snapshot unlocked (Go's os.File pins the descriptor
// until its last in-flight call returns, so a Close landing
// between the snapshot and its Sync cannot sync an unrelated
// file -- at worst that one sync reads closed and the next claim
// takes the per-call open fallback). No fd leaks past Close, and
// claims after Close must keep every verdict nil.
func TestCustodyConcurrentCloseWithClaim(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 4)
	if err != nil {
		t.Fatal(err)
	}
	var wg sync.WaitGroup
	for w := 0; w < 8; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for range 25 {
				rel, err := c.Claim()
				if err != nil {
					if errors.Is(err, ErrCapacity) {
						continue
					}
					t.Errorf("concurrent claim: %v", err)
					return
				}
				if err := rel(); err != nil {
					t.Errorf("concurrent release: %v", err)
					return
				}
			}
		}()
	}
	var closeWg sync.WaitGroup
	for range 4 {
		closeWg.Add(1)
		go func() {
			defer closeWg.Done()
			if err := c.Close(); err != nil {
				t.Errorf("concurrent Close: %v", err)
			}
		}()
	}
	closeWg.Wait()
	wg.Wait()
	c.dirMu.Lock()
	held := c.dirFile
	c.dirMu.Unlock()
	if held != nil {
		t.Fatalf("dirFile still held after Close, want nil (fd released)")
	}
	rel, err := c.Claim()
	if err != nil {
		t.Fatalf("claim after concurrent Close: %v", err)
	}
	if err := rel(); err != nil {
		t.Fatalf("release after concurrent Close: %v", err)
	}
}

// TestCustodySyncHeldDirCloseRaceRetriesFallback pins the
// snapshot/Close interleave syncHeldDir must survive: Close lands
// between the dirMu snapshot and the unlocked Stat/Sync, so the
// snapshot sync fails with ErrClosed on the handle this call took.
// Close's contract is that Claim/release stay usable via the
// per-call fallback, so the racing sync must retry through it and
// succeed, never surfacing ErrClosed as a claim refusal. The
// interleave is staged deterministically: snapshotting exactly as
// syncHeldDir does, closing via the public Close, then restoring
// the closed handle as the snapshot syncHeldDir would see.
func TestCustodySyncHeldDirCloseRaceRetriesFallback(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	c.dirMu.Lock()
	snapshot := c.dirFile
	c.dirMu.Unlock()
	if snapshot == nil {
		t.Skip("no held dirFile on this platform (per-call fallback from construction)")
	}
	if err := c.Close(); err != nil {
		t.Fatal(err)
	}
	c.dirMu.Lock()
	c.dirFile = snapshot
	c.dirMu.Unlock()
	if err := c.syncHeldDir(); err != nil {
		t.Fatalf("syncHeldDir after racing Close: %v, want nil via per-call fallback", err)
	}
	rel, err := c.Claim()
	if err != nil {
		t.Fatalf("claim racing closed snapshot: %v", err)
	}
	if err := rel(); err != nil {
		t.Fatalf("release racing closed snapshot: %v", err)
	}
}

// TestHintTargetsPinsWrapBoundaries pins the exact advance
// arithmetic hintTargets hands advanceHint, including probe counts
// k > 0 at the wrap. The integration pins above land their claims
// at k=0 only: an advance computed as start+k (one short) passes
// both -- the next claim then re-probes the just-landed slot first
// -- and a wrap check at k>0 (start=MaxUint64-1 landing at k=1,
// where start+k+1 wraps to 0) is exercised by none of them.
func TestHintTargetsPinsWrapBoundaries(t *testing.T) {
	max := uint64(math.MaxUint64)
	cases := []struct {
		name     string
		start, k uint64
		advance  uint64
		ok       bool
	}{
		{"ordinary claim", 10, 0, 11, true},
		{"ordinary probes", 10, 3, 14, true},
		{"advance lands exactly on max", max - 2, 1, max, true},
		{"advance max from max-1 k0", max - 1, 0, max, true},
		{"wrap at max k0", max, 0, 0, false},
		{"wrap past max-1 at k1", max - 1, 1, 0, false},
		{"wrap past max-2 at k2", max - 2, 2, 0, false},
		{"wrap at max k2", max, 2, 2, false},
		// Full-circle wraps: advance=start+k+1 lands back at or
		// above start, so a bare advance<start check misses them
		// and reports ok with a target advanceHint can only no-op
		// or misread serially. Claim passes only k<capacity, but
		// hintTargets' own contract is no wrap for every input.
		{"full circle from max", max, max, 0, false},
		{"full circle from ordinary start", 10, max, 0, false},
		{"wrap twice lands above start", max - 1, max, 0, false},
	}
	for _, tc := range cases {
		advance, ok := hintTargets(tc.start, tc.k)
		if ok != tc.ok {
			t.Fatalf("%s: hintTargets(%d, %d) ok=%v, want %v (advance %d)", tc.name, tc.start, tc.k, ok, tc.ok, advance)
		}
		if !ok {
			continue
		}
		// On the ok lane the target is the exact serial value:
		// one past the landed probe, with no wrap anywhere
		// between start and advance.
		if advance != tc.advance {
			t.Fatalf("%s: hintTargets(%d, %d) = %d, want %d", tc.name, tc.start, tc.k, advance, tc.advance)
		}
		if advance != tc.start+tc.k+1 {
			t.Fatalf("%s: advance %d not start+k+1 for start=%d k=%d", tc.name, advance, tc.start, tc.k)
		}
	}
}

// TestCustodyReleaseDoesNotAdvanceHint pins the dropped release
// advance: with the hint already past a claim's landed probe, the
// release closure must leave the hint untouched (the old release
// target start+k could only no-op against a hint already at
// start+k+1 or beyond). The freed slot is still claimed on the
// next lap, which the wrap test above already drives.
func TestCustodyReleaseDoesNotAdvanceHint(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 3)
	if err != nil {
		t.Fatal(err)
	}
	release, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	before := c.hint.Load()
	if err := release(); err != nil {
		t.Fatal(err)
	}
	if got := c.hint.Load(); got != before {
		t.Fatalf("release moved hint %d -> %d, want unchanged (release target could only no-op past the claim advance)", before, got)
	}
	// The freed slot-00 is re-claimable: one lap from the hint
	// (now past slot-00, at slot-01) still finds it, at slot-01
	// first.
	again, err := c.Claim()
	if err != nil {
		t.Fatalf("claim after release: %v", err)
	}
	if st, err := os.Stat(filepath.Join(dir, "slot-01")); err != nil || !st.IsDir() {
		t.Fatalf("re-claim did not occupy slot-01: %v", err)
	}
	if err := again(); err != nil {
		t.Fatal(err)
	}
}

// TestCustodyCapacityBandBoundary pins the custody lane width at its
// exact edges: capacity must admit 64 (the one-slot-per-wave width
// the bound exists for) and refuse 65 before any file is touched,
// 0 and negative capacities likewise. An off-by-one in the guard
// (admitting 65, or refusing 64) passes every small-capacity custody
// pin in service and is visible only here, where the band edge is
// exercised directly. Refusal must leave no custody file behind, so
// a rejected width cannot be mistaken for a live band on reopen.
func TestCustodyCapacityBandBoundary(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	for _, capacity := range []int{0, -1, 65, 6400} {
		custody, err := NewFileCustody(dir, capacity)
		if err == nil {
			t.Fatalf("capacity %d admitted (%v), want refusal before any file is touched", capacity, custody)
		}
		entries, readErr := os.ReadDir(dir)
		if readErr != nil {
			t.Fatal(readErr)
		}
		if len(entries) != 0 {
			names := make([]string, 0, len(entries))
			for _, entry := range entries {
				names = append(names, entry.Name())
			}
			t.Fatalf("capacity %d refusal left files %v behind, want none", capacity, names)
		}
	}
	if _, err := NewFileCustody(dir, 64); err != nil {
		t.Fatalf("capacity 64 refused: %v (band edge must stay admitted)", err)
	}
	// One slot must also stay admitted at the narrow edge.
	narrowDir := t.TempDir()
	if err := os.Chmod(narrowDir, 0o700); err != nil {
		t.Fatal(err)
	}
	if _, err := NewFileCustody(narrowDir, 1); err != nil {
		t.Fatalf("capacity 1 refused: %v", err)
	}
}
