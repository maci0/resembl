package lambdaproxy

import (
	"context"
	"encoding/base64"
	"net/http"
	"strings"
	"sync"
	"testing"
)

// TestHandleConcurrentInvocations pins that concurrent Handle calls
// sharing one handler do not race: each invocation builds its own
// request, response recorder and header map, so the only shared state
// is the handler itself (which net/http requires to be concurrency-safe).
// Under `go test -race` this fails if any per-request state ever moves
// to a package-level or handler-level shared field. Lambda runtimes may
// dispatch events concurrently, and API Gateway basing is per-invocation.
func TestHandleConcurrentInvocations(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Method", r.Method)
		w.WriteHeader(http.StatusCreated)
		_, _ = w.Write([]byte(r.URL.Path))
	})
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			out, err := Handle(context.Background(), h, event(http.MethodPost, "/v1/find"))
			if err != nil {
				t.Errorf("Handle: %v", err)
				return
			}
			body, decodeErr := base64.StdEncoding.DecodeString(out.Body)
			if decodeErr != nil || out.StatusCode != http.StatusCreated || string(body) != "/v1/find" || out.Headers["X-Method"] != http.MethodPost {
				t.Errorf("concurrent response differs: status=%d body=%q headers=%v err=%v", out.StatusCode, body, out.Headers, decodeErr)
			}
		}()
	}
	wg.Wait()
}

// TestHandleConcurrentOverflowIsolation pins that one invocation's
// oversized response does not poison a concurrent invocation's recorder:
// overflow is per-response state, reset by construction per call.
func TestHandleConcurrentOverflowIsolation(t *testing.T) {
	big := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if strings.HasSuffix(r.URL.Path, "big") {
			_, _ = w.Write(make([]byte, maxResponse+1))
			return
		}
		_, _ = w.Write([]byte("ok"))
	})
	var wg sync.WaitGroup
	for i := 0; i < 32; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			path := "/ok"
			want := http.StatusOK
			if i%2 == 0 {
				path = "/big"
				want = http.StatusBadGateway
			}
			out, err := Handle(context.Background(), big, event(http.MethodGet, path))
			if err != nil || out.StatusCode != want {
				t.Errorf("path %s: status=%d want %d err=%v", path, out.StatusCode, want, err)
			}
		}(i)
	}
	wg.Wait()
}
