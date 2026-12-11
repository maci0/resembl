package lambdaproxy

import (
	"context"
	"encoding/base64"
	"net/http"
	"strings"
	"sync"
	"testing"
	"time"

	service "github.com/maci0/resembl/service"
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

// TestHandleConcurrentThroughService pins concurrent Handle calls
// through the real service handler (authorizer, slot accounting, engine)
// sharing one custody-claimed handler. The fixture engine counter is
// atomic; a plain increment lost updates under -race (1279 of 1280).
// Slots are sized to the fan-out so every invocation reaches Find.
func TestHandleConcurrentThroughService(t *testing.T) {
	e := &engine{}
	h, err := service.New(fixtureAuth{}, e, "index", 64, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := h.SetCustody(fixtureCustody{}); err != nil {
		t.Fatal(err)
	}
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			ev := event(http.MethodPost, "/v1/find")
			ev.Headers = map[string]string{"Authorization": "Bearer fixture"}
			ev.Body = `{"query":"needle"}`
			for j := 0; j < 20; j++ {
				out, err := Handle(context.Background(), h, ev)
				if err != nil || out.StatusCode != http.StatusOK {
					t.Errorf("concurrent find: status=%d err=%v", out.StatusCode, err)
					return
				}
			}
		}()
	}
	wg.Wait()
	if got := e.calls.Load(); got != 64*20 {
		t.Errorf("engine calls = %d, want %d (lost update under concurrency)", got, 64*20)
	}
}

// TestHandleDoesNotAliasCallerCookies pins that the Cookie header
// handed to the handler does not share its backing array with the
// caller's event: a handler mutating its request header must not
// corrupt the caller's Cookies, and concurrent Handle calls reusing
// one event must not race through it.
func TestHandleDoesNotAliasCallerCookies(t *testing.T) {
	cookies := []string{"a=b", "c=d"}
	e := event("GET", "/healthz")
	e.Cookies = cookies
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if vals := r.Header.Values("Cookie"); len(vals) > 0 {
			vals[0] = "MUTATED"
		}
	})
	if _, err := Handle(context.Background(), h, e); err != nil {
		t.Fatal(err)
	}
	if cookies[0] != "a=b" || cookies[1] != "c=d" {
		t.Fatalf("caller cookies aliased handler header: %q", cookies)
	}
}

// TestHandleConcurrentBodyReads pins that joined helper goroutines
// concurrently reading r.Body cannot tear either body branch under
// -race: the base64 reader's decoder/count/error and the plain
// branch's string-reader offset are each serialized by a mutex, so
// every byte lands exactly once across the readers. Before the locks
// the detector reported races in the base64 decoder source and in
// the plain string reader on the two branches respectively.
func TestHandleConcurrentBodyReads(t *testing.T) {
	const body = "hello world hello world"
	for _, encoded := range []bool{true, false} {
		var mu sync.Mutex
		var got []byte
		h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			var wg sync.WaitGroup
			for i := 0; i < 4; i++ {
				wg.Add(1)
				go func() {
					defer wg.Done()
					buf := make([]byte, 7)
					for {
						n, err := r.Body.Read(buf)
						if n > 0 {
							mu.Lock()
							got = append(got, buf[:n]...)
							mu.Unlock()
						}
						if err != nil {
							break
						}
					}
				}()
			}
			wg.Wait()
			w.WriteHeader(http.StatusOK)
		})
		e := event(http.MethodPost, "/v1/find")
		e.Body = body
		e.IsBase64Encoded = encoded
		if encoded {
			e.Body = base64.StdEncoding.EncodeToString([]byte(body))
		}
		out, err := Handle(context.Background(), h, e)
		if err != nil || out.StatusCode != http.StatusOK {
			t.Fatalf("encoded=%v: status=%d err=%v", encoded, out.StatusCode, err)
		}
		if len(got) != len(body) {
			t.Fatalf("encoded=%v: read %d bytes %q, want %d (torn concurrent reads)", encoded, len(got), got, len(body))
		}
		sortedGot := append([]byte(nil), got...)
		sortedWant := append([]byte(nil), body...)
		for i := 0; i < len(sortedGot); i++ {
			for j := i + 1; j < len(sortedGot); j++ {
				if sortedGot[j] < sortedGot[i] {
					sortedGot[i], sortedGot[j] = sortedGot[j], sortedGot[i]
				}
			}
			for j := i + 1; j < len(sortedWant); j++ {
				if sortedWant[j] < sortedWant[i] {
					sortedWant[i], sortedWant[j] = sortedWant[j], sortedWant[i]
				}
			}
		}
		if string(sortedGot) != string(sortedWant) {
			t.Fatalf("encoded=%v: bytes %q, want permutation of %q", encoded, got, body)
		}
	}
}
