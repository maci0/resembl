package lambdaproxy

import (
	"context"
	"fmt"
	"net/http"
	"sync"
	"testing"
)

// TestResponseConcurrentWriters pins that a handler fanning writes
// out to helper goroutines (joined before returning, as net/http
// permits a handler to use any concurrency internally provided it
// synchronizes its own use of w) cannot tear the recorder: under
// -race the unlocked recorder raced on wroteHeader/status/overflow
// and on the bytes.Buffer backing array, and could lose the
// overflow latch. The handler joins its writers and serializes its
// own Header() map writes (net/http gives the handler that duty,
// as with httptest.ResponseRecorder), so the only recorder-internal
// concurrency left is the writers against each other and Flush.
func TestResponseConcurrentWriters(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fl, _ := w.(http.Flusher)
		var wg sync.WaitGroup
		var headerMu sync.Mutex
		hdr := w.Header()
		for i := 0; i < 16; i++ {
			wg.Add(1)
			go func(n int) {
				defer wg.Done()
				if fl != nil {
					fl.Flush()
				}
				headerMu.Lock()
				hdr.Set(fmt.Sprintf("X-%d", n), "v")
				headerMu.Unlock()
				_, _ = w.Write([]byte("x"))
			}(i)
		}
		wg.Wait()
	})
	out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
	if err != nil {
		t.Fatal(err)
	}
	if out.StatusCode != http.StatusOK {
		t.Fatalf("status=%d want 200", out.StatusCode)
	}
	// Every writer's byte landed exactly once (16 one-byte writes).
	body := out.Body
	// base64 of 16 'x' bytes is 24 chars ending '=='; just count via decode in caller would hide a lost byte as corrupt length, so check encoded length.
	if len(body) != 24 {
		t.Fatalf("encoded body len=%d want 24 (16 bytes lost or duplicated)", len(body))
	}
}

// TestResponseOrphanWriterAfterReturn pins the seal: a handler that
// spawns a writer goroutine and returns without joining it must not
// race Handle's snapshot when the orphan later calls Header or Write.
// The orphan is joined by the test after Handle returns, so under
// -race the only way this passes is Handle freezing the header map
// and the orphan's late Header landing on a throwaway.
func TestResponseOrphanWriterAfterReturn(t *testing.T) {
	var wg sync.WaitGroup
	wg.Add(1)
	// Gate: the orphan's Header read must happen strictly after
	// ServeHTTP returns (and therefore after Handle seals). Without
	// the gate the orphan races the still-unsealed handler goroutine:
	// its X-Late write can land before sealing and leak into the
	// snapshot, making the test flaky without any recorder race.
	release := make(chan struct{})
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Line", "early")
		_, _ = w.Write([]byte("x"))
		go func() {
			defer wg.Done()
			<-release
			w.Header().Set("X-Late", "late")
			_, _ = w.Write([]byte("x"))
		}()
	})
	out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
	if err != nil {
		t.Fatal(err)
	}
	close(release)
	wg.Wait()
	if _, late := out.Headers["X-Late"]; late {
		t.Fatalf("orphan header leaked into response: %v", out.Headers)
	}
	if got := out.Headers["X-Line"]; got != "early" {
		t.Fatalf("X-Line=%q want early (headers=%v)", got, out.Headers)
	}
	if len(out.Body) != 4 {
		t.Fatalf("encoded body len=%d want 4 (one x byte)", len(out.Body))
	}
}

// TestResponseRetainedHeaderMapOrphan pins the retained-map seal: a
// handler that stashes the map Header() returned, latches its status
// with Write, and leaves a goroutine spinning on the retained map
// must not race Handle's post-ServeHTTP snapshot — the orphan's
// writes land on the dropped guarded clone, never the recorder map
// Handle copies. Gated on latch-before-spin deterministically (the
// Write precedes the release), so under -race only the guarded
// clone keeps this clean; handing out the recorder's own map raced
// here (concurrent map iteration and mapassign on the recorder map).
func TestResponseRetainedHeaderMapOrphan(t *testing.T) {
	for iter := 0; iter < 200; iter++ {
		var wg sync.WaitGroup
		wg.Add(1)
		release := make(chan struct{})
		h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			hdr := w.Header()
			hdr.Set("X-Line", "early")
			go func() {
				defer wg.Done()
				<-release
				for i := 0; i < 200; i++ {
					hdr.Set("X-Late", "late")
				}
			}()
			if _, err := w.Write([]byte("x")); err != nil {
				t.Errorf("write: %v", err)
			}
			close(release)
		})
		out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
		if err != nil {
			t.Fatal(err)
		}
		wg.Wait()
		if _, late := out.Headers["X-Late"]; late {
			t.Fatalf("retained-map header leaked into response: %v", out.Headers)
		}
		if got := out.Headers["X-Line"]; got != "early" {
			t.Fatalf("X-Line=%q want early (headers=%v)", got, out.Headers)
		}
	}
}

// TestSealedRecorderRefusesLateWrites pins the seal on the body and
// status, not only the header map: after ServeHTTP returns, an
// orphan writer's late Write must not grow the frozen body (whose
// length the HEAD snapshot already named, and whose bytes the
// non-HEAD encode re-reads), and its late WriteHeader/Flush must
// not move the latched status. Driven at the recorder level so the
// seal lands before the late calls deterministically -- through
// Handle the same leak needs the orphan to win a race against the
// encode, the intermittent form of this fault.
func TestSealedRecorderRefusesLateWrites(t *testing.T) {
	w := &response{header: make(http.Header)}
	if _, err := w.Write([]byte("x")); err != nil {
		t.Fatal(err)
	}
	w.mu.Lock()
	w.sealed = true
	w.mu.Unlock()
	if n, err := w.Write([]byte("y")); err == nil || n != 0 {
		t.Fatalf("late Write = %d, %v; want refused (0, error)", n, err)
	}
	w.WriteHeader(http.StatusInternalServerError)
	w.Flush()
	if got := w.body.String(); got != "x" {
		t.Fatalf("sealed body = %q, want %q (late Write leaked)", got, "x")
	}
	if w.status != http.StatusOK {
		t.Fatalf("sealed status = %d, want %d (late WriteHeader/Flush moved it)", w.status, http.StatusOK)
	}
}

// TestResponseFlushLatchesStatus pins Flush-before-WriteHeader: a
// handler that flushes first must answer 200, not leave the recorder
// in the unwritten state that Handle would default anyway — pinned
// so Flush cannot be implemented as a pure no-op that skips the latch
// and lets a later WriteHeader(500) override a flushed 200.
func TestResponseFlushLatchesStatus(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if fl, ok := w.(http.Flusher); ok {
			fl.Flush()
		}
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte("hi"))
	})
	out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
	if err != nil || out.StatusCode != http.StatusOK {
		t.Fatalf("flush-then-500: status=%d want 200 err=%v", out.StatusCode, err)
	}
}

// TestResponseFlushAfterInterimDoesNotMerge pins the interim-flush
// race window removed by the latch-only snapshot: a handler that
// retains the Header() map, fires an interim 103, flushes (which
// must neither latch 200 nor snapshot/merge the live map), then
// sets a header and latches 201 must ship that header with 201.
// Before the latch-only snapshot, Flush merged (iterated) the
// retained map on every call even after a 103, racing a joined
// helper goroutine still mutating it under -race (concurrent map
// iteration and mapassign in the merge), and a header set after
// the interim flush could be stranded in a dropped clone. The
// helper here quiesces its map writes (joined) before the final
// latch, so the only remaining live-map read is the latch
// snapshot itself, in the handler-contract window.
func TestResponseFlushAfterInterimDoesNotMerge(t *testing.T) {
	for iter := 0; iter < 200; iter++ {
		h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			hdr := w.Header()
			var wg sync.WaitGroup
			wg.Add(1)
			go func() {
				defer wg.Done()
				for i := 0; i < 200; i++ {
					hdr.Set("X-Helper", "v")
				}
			}()
			w.WriteHeader(http.StatusEarlyHints)
			if fl, ok := w.(http.Flusher); ok {
				fl.Flush()
			}
			wg.Wait()
			hdr.Set("X-Final", "yes")
			w.WriteHeader(http.StatusCreated)
			_, _ = w.Write([]byte("x"))
		})
		out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
		if err != nil {
			t.Fatal(err)
		}
		if out.StatusCode != http.StatusCreated {
			t.Fatalf("interim-flush status=%d want 201", out.StatusCode)
		}
		if got := out.Headers["X-Final"]; got != "yes" {
			t.Fatalf("X-Final=%q want yes (headers=%v)", got, out.Headers)
		}
		if got := out.Headers["X-Helper"]; got != "v" {
			t.Fatalf("X-Helper=%q want v (headers=%v)", got, out.Headers)
		}
	}
}

// TestSealedHeaderSnapshotConcurrentReaders pins that concurrent
// Handle calls sharing one handler do not tear the sealed header
// snapshot: each invocation clones its recorder-owned map under mu
// at seal, so the post-seal header loop ranges a Handle-owned map.
func TestSealedHeaderSnapshotConcurrentReaders(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Line", "early")
		w.Header().Add("Set-Cookie", "a=b")
		_, _ = w.Write([]byte("x"))
	})
	var wg sync.WaitGroup
	for i := 0; i < 32; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 20; j++ {
				out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
				if err != nil || out.StatusCode != http.StatusOK || out.Headers["X-Line"] != "early" || len(out.Cookies) != 1 {
					t.Errorf("status=%d headers=%v cookies=%v err=%v", out.StatusCode, out.Headers, out.Cookies, err)
					return
				}
			}
		}()
	}
	wg.Wait()
}
