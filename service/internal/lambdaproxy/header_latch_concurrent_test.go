package lambdaproxy

import (
	"context"
	"net/http"
	"sync"
	"testing"
)

// TestHeaderAfterLatchReturnsThrowaway pins that Header() after
// the snapshot takes no fresh live map: a handler goroutine spins
// on w.Header().Set(...) after another goroutine latches by
// writing, and Handle must neither ship the post-latch header nor
// clone a recreated live map under the spinner at seal. Reaching
// live only through a fresh Header() call per iteration, every
// Set after the latch lands on a throwaway no recorder path
// reads. Before the snapped throwaway, the post-latch Header()
// recreated live under the running writer.
func TestHeaderAfterLatchReturnsThrowaway(t *testing.T) {
	for iter := 0; iter < 200; iter++ {
		var wg sync.WaitGroup
		wg.Add(1)
		release := make(chan struct{})
		h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("X-Line", "early")
			go func() {
				defer wg.Done()
				<-release
				for i := 0; i < 200; i++ {
					w.Header().Set("X-Late", "late")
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
			t.Fatalf("post-latch header leaked into response: %v", out.Headers)
		}
		if got := out.Headers["X-Line"]; got != "early" {
			t.Fatalf("X-Line=%q want early (headers=%v)", got, out.Headers)
		}
	}
}

// TestHeaderAfterLatchSameGoroutineKeepsEarlyHeaders pins the
// non-concurrent half of the throwaway: header writes after the
// latch on the handler's own goroutine (the net/http pattern of
// setting headers after WriteHeader, which a real server does not
// ship) must not reach the response, and headers set before the
// latch must ship unchanged.
func TestHeaderAfterLatchSameGoroutineKeepsEarlyHeaders(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Early", "1")
		w.WriteHeader(http.StatusCreated)
		w.Header().Set("X-Late", "2")
		w.Header().Set("X-Early", "overwritten")
		_, _ = w.Write([]byte("x"))
	})
	out, err := Handle(context.Background(), h, event(http.MethodGet, "/x"))
	if err != nil {
		t.Fatal(err)
	}
	if out.StatusCode != http.StatusCreated {
		t.Fatalf("status=%d want 201", out.StatusCode)
	}
	if _, late := out.Headers["X-Late"]; late {
		t.Fatalf("post-latch header leaked: %v", out.Headers)
	}
	if got := out.Headers["X-Early"]; got != "1" {
		t.Fatalf("X-Early=%q want 1 (post-latch overwrite leaked: %v)", got, out.Headers)
	}
}
