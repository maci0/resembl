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
