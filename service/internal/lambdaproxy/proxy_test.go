package lambdaproxy

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/aws/aws-lambda-go/events"
	service "github.com/maci0/resembl/service"
)

// engine is shared across goroutines whenever a test drives Handle
// concurrently (Lambda may dispatch events concurrently), so its
// counter is atomic: a plain int raced under -race and lost increments.
type engine struct{ calls atomic.Int64 }

func (e *engine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	e.calls.Add(1)
	return json.RawMessage(`{"ok":true}`), nil
}
func event(method, path string) events.APIGatewayV2HTTPRequest {
	return events.APIGatewayV2HTTPRequest{Version: "2.0", RawPath: path, RequestContext: events.APIGatewayV2HTTPRequestContext{HTTP: events.APIGatewayV2HTTPRequestContextHTTPDescription{Method: method}}}
}
func TestActualHandlerRetainsDenyAndLiveness(t *testing.T) {
	e := &engine{}
	h, err := service.New(service.DenyAll{}, e, "fixture", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	q := event("POST", "/v1/find")
	q.Body = `{"query":"secret"}`
	q.Headers = map[string]string{"Authorization": "Bearer forged", "X-Role": "admin"}
	out, err := Handle(context.Background(), h, q)
	if err != nil || out.StatusCode != http.StatusForbidden || e.calls.Load() != 0 {
		t.Fatalf("grant changed: %d %v", out.StatusCode, err)
	}
	out, err = Handle(context.Background(), h, event("GET", "/healthz"))
	if err != nil || out.StatusCode != http.StatusNoContent {
		t.Fatalf("health: %d %v", out.StatusCode, err)
	}
}
func TestBoundariesAndBinary(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.RawQuery != "x=1" || r.Header.Get("Authorization") != "Bearer test" {
			t.Error("request differs")
		}
		w.Header().Add("Set-Cookie", "a=b")
		w.WriteHeader(201)
		_, _ = w.Write([]byte{0, 255})
	})
	e := event("POST", "/v1/find")
	e.RawQueryString = "x=1"
	e.Headers = map[string]string{"Authorization": "Bearer test"}
	e.Body = base64.StdEncoding.EncodeToString([]byte{0, 255})
	e.IsBase64Encoded = true
	out, err := Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != 201 || out.Body != "AP8=" || !out.IsBase64Encoded || len(out.Cookies) != 1 {
		t.Fatalf("response differs: %#v %v", out, err)
	}
	e.RawPath = "//evil"
	out, _ = Handle(context.Background(), h, e)
	if out.StatusCode != 400 {
		t.Fatal("absolute path accepted")
	}
	e.RawPath = "/x"
	e.Headers = map[string]string{"bad\nheader": "x"}
	out, _ = Handle(context.Background(), h, e)
	if out.StatusCode != 400 {
		t.Fatal("invalid header accepted")
	}
	e.Headers = nil
	e.IsBase64Encoded = false
	e.Body = strings.Repeat("x", maxBody+1)
	out, _ = Handle(context.Background(), h, e)
	if out.StatusCode != 413 {
		t.Fatal("oversized body accepted")
	}
}
func TestLowercaseHeaderReachesHandlerCanonical(t *testing.T) {
	// API Gateway lowercases header names; the handler must still see the
	// canonical key and the header must not be read as a duplicate of the
	// capitalized spelling. Pins the single-canonicalization header loop
	// byte for byte: a second authorization alongside Authorization
	// is refused below, never merged.
	var seenAuth, seenCustom string
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seenAuth = r.Header.Get("Authorization")
		seenCustom = r.Header.Get("X-Custom-Header")
		w.WriteHeader(http.StatusNoContent)
	})
	e := event("GET", "/healthz")
	e.Headers = map[string]string{"authorization": "Bearer test", "x-custom-header": "v"}
	out, err := Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusNoContent || seenAuth != "Bearer test" || seenCustom != "v" {
		t.Fatalf("lowercase headers changed: status=%d auth=%q custom=%q err=%v", out.StatusCode, seenAuth, seenCustom, err)
	}
	e.Headers = map[string]string{"Authorization": "Bearer one", "authorization": "Bearer two"}
	out, err = Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusBadRequest {
		t.Fatalf("case-duplicate authorization accepted: status=%d err=%v", out.StatusCode, err)
	}
}

func TestValidHeaderByteVerdicts(t *testing.T) {
	// Every byte value, in a name and in a value: the header-token test
	// must keep the exact verdicts the previous scan gave (token chars
	// and alphanumerics pass; every other name byte fails; value bytes
	// fail only at 127 and below 32 except tab). The expected set is
	// the fifteen specials spelled out here, not derived from
	// headerToken's own switch, so a fault in that switch (a dropped
	// or added special) fails this pin instead of moving with it.
	token := map[byte]bool{}
	for _, c := range []byte("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") {
		token[c] = true
	}
	for _, c := range []byte("!#$%&'*+-.^_`|~") {
		token[c] = true
	}
	bad := 0
	for i := 0; i < 256; i++ {
		c := byte(i)
		if got, want := validHeader(string([]byte{c}), "v"), token[c]; got != want {
			if bad < 5 {
				t.Errorf("validHeader name byte %d = %v, want %v", c, got, want)
			}
			bad++
		}
		if got, want := validHeader("X-Test", string([]byte{c})), !(c == 127 || c < 32 && c != 9); got != want {
			if bad < 5 {
				t.Errorf("validHeader value byte %d = %v, want %v", c, got, want)
			}
			bad++
		}
	}
	if bad > 0 {
		t.Fatalf("%d byte verdicts changed", bad)
	}
	if !validHeader("X-Test", "") || validHeader("", "v") {
		t.Fatal("empty name/value verdict changed")
	}
}

func TestBase64BodyBytesAndInvalidRefused(t *testing.T) {
	// The decoded body must reach the handler byte for byte (including
	// NUL and high bytes), and an invalid base64 body must be refused
	// with 400 before dispatch. Pins the decode path that streams
	// directly from the encoded string.
	var body []byte
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var err error
		body, err = io.ReadAll(r.Body)
		if err != nil {
			t.Error(err)
		}
		w.WriteHeader(http.StatusNoContent)
	})
	raw := []byte{0, 1, 2, 250, 251, 252, 253, 254, 255, 'r', 'e', 't'}
	e := event("POST", "/v1/find")
	e.IsBase64Encoded = true
	e.Body = base64.StdEncoding.EncodeToString(raw)
	out, err := Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusNoContent || !bytes.Equal(body, raw) {
		t.Fatalf("base64 body changed: status=%d body=%v err=%v", out.StatusCode, body, err)
	}
	e.Body = "!!!not-base64!!!"
	out, err = Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusBadRequest {
		t.Fatalf("invalid base64 accepted: status=%d err=%v", out.StatusCode, err)
	}
	// Over-limit precedence, pinned at the reachable boundary: a
	// cleanly decoding body one byte over maxBody is 413 (its
	// encoding is exactly maxEncodedBody significant chars, so it
	// passes the size guard and the drain-check's byte count
	// refuses it); the same encoding with its final char corrupted
	// is 400 (the decode error surfaces inside the limit-bounded
	// drain, before the size verdict). Neither may dispatch. A
	// body past maxEncodedBody significant chars never reaches the
	// drain at all: the guard above refuses it 413 whatever its
	// tail holds, corrupt or not.
	calls := 0
	h2 := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		w.WriteHeader(http.StatusNoContent)
	})
	over := base64.StdEncoding.EncodeToString(make([]byte, maxBody+1))
	if len(over) != maxEncodedBody {
		t.Fatalf("fixture: encoded maxBody+1 is %d chars, want maxEncodedBody %d at this boundary", len(over), maxEncodedBody)
	}
	e.Body = over
	out, err = Handle(context.Background(), h2, e)
	if err != nil || out.StatusCode != http.StatusRequestEntityTooLarge || calls != 0 {
		t.Fatalf("clean over-limit base64: status=%d calls=%d err=%v, want refused 413 undispatched", out.StatusCode, calls, err)
	}
	e.Body = over[:len(over)-1] + "!"
	out, err = Handle(context.Background(), h2, e)
	if err != nil || out.StatusCode != http.StatusBadRequest || calls != 0 {
		t.Fatalf("over-limit base64 with corrupt final char: status=%d calls=%d err=%v, want refused 400 undispatched", out.StatusCode, calls, err)
	}
	e.Body = over + "!!!!"
	out, err = Handle(context.Background(), h2, e)
	if err != nil || out.StatusCode != http.StatusRequestEntityTooLarge || calls != 0 {
		t.Fatalf("base64 past the encoded bound: status=%d calls=%d err=%v, want guard-refused 413 undispatched", out.StatusCode, calls, err)
	}
}

func TestContextCancellationForwarded(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	var seen error
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { seen = r.Context().Err() })
	_, err := Handle(ctx, h, event("GET", "/healthz"))
	if err != nil || !errors.Is(seen, context.Canceled) {
		t.Fatal("context not propagated")
	}
}

func TestAmbiguousAuthorizationAndLargeResponseRefused(t *testing.T) {
	calls := 0
	h := http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { calls++; _, _ = w.Write(make([]byte, maxResponse+1)) })
	e := event("POST", "/v1/find")
	e.Headers = map[string]string{"Authorization": "Bearer one", "authorization": "Bearer two"}
	out, _ := Handle(context.Background(), h, e)
	if out.StatusCode != http.StatusBadRequest || calls != 0 {
		t.Fatal("ambiguous credentials accepted")
	}
	e.Headers = nil
	out, _ = Handle(context.Background(), h, e)
	if out.StatusCode != http.StatusBadGateway {
		t.Fatal("oversized output escaped bound")
	}
	body, _ := base64.StdEncoding.DecodeString(out.Body)
	var env map[string]string
	if json.Unmarshal(body, &env) != nil || env["error"] != "response too large" {
		t.Fatal("oversized output did not answer the JSON error envelope")
	}
}

func TestGatewayCombinedCredentialsRefused(t *testing.T) {
	h := http.HandlerFunc(func(http.ResponseWriter, *http.Request) { t.Error("ambiguous credentials reached handler") })
	e := event("POST", "/v1/find")
	e.Headers = map[string]string{"authorization": "Bearer one,Bearer two"}
	out, _ := Handle(context.Background(), h, e)
	if out.StatusCode != http.StatusBadRequest {
		t.Fatal("combined authorization accepted")
	}
	e.Headers = map[string]string{"cookie": "a=b"}
	e.Cookies = []string{"c=d"}
	out, _ = Handle(context.Background(), h, e)
	if out.StatusCode != http.StatusBadRequest {
		t.Fatal("ambiguous cookies accepted")
	}
}

// The authorizer here is a fixture only; production remains DenyAll.
type fixtureCustody struct{}

func (fixtureCustody) Claim() (func() error, error) { return func() error { return nil }, nil }

type fixtureAuth struct{}

func (fixtureAuth) Allow(_ context.Context, credential, resource, verb string) (bool, error) {
	return credential == "Bearer fixture" && resource == "index" && verb == "query", nil
}
func TestGatewayThroughHandlerAndLoopbackEngine(t *testing.T) {
	calls := 0
	engineHTTP := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		if r.URL.Path != "/find" {
			t.Error("engine route differs")
		}
		_, _ = w.Write([]byte(`{"matches":[]}`))
	}))
	defer engineHTTP.Close()
	actualEngine, err := service.NewLocalEngine(engineHTTP.URL)
	if err != nil {
		t.Fatal(err)
	}
	h, err := service.New(fixtureAuth{}, actualEngine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := h.SetCustody(fixtureCustody{}); err != nil {
		t.Fatal(err)
	}
	e := event("POST", "/v1/find")
	e.Headers = map[string]string{"Authorization": "Bearer fixture"}
	e.Body = `{"query":"needle"}`
	out, err := Handle(context.Background(), h, e)
	body, decodeErr := base64.StdEncoding.DecodeString(out.Body)
	if err != nil || decodeErr != nil || out.StatusCode != 200 || string(body) != `{"matches":[]}` || calls != 1 {
		t.Fatalf("adapter/handler/engine path failed: status=%d calls=%d", out.StatusCode, calls)
	}
}

func TestMissingEventMethodDoesNotDispatchAsGet(t *testing.T) {
	e := &engine{}
	serviceHandler, err := service.New(service.DenyAll{}, e, "fixture", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	calls := 0
	seenMethod := ""
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		seenMethod = r.Method
		serviceHandler.ServeHTTP(w, r)
	})
	out, err := Handle(context.Background(), handler, event("", "/healthz"))
	if err != nil || out.StatusCode != http.StatusBadRequest || calls != 0 {
		t.Fatalf("missing method dispatched as %q: status=%d calls=%d error=%v", seenMethod, out.StatusCode, calls, err)
	}
	body, err := base64.StdEncoding.DecodeString(out.Body)
	if err != nil {
		t.Fatal(err)
	}
	var envelope map[string]string
	if err := json.Unmarshal(body, &envelope); err != nil || envelope["error"] != "bad request" {
		t.Fatalf("invalid request envelope: %q %v", body, err)
	}
	out, err = Handle(context.Background(), handler, event(http.MethodGet, "/healthz"))
	if err != nil || out.StatusCode != http.StatusNoContent || calls != 1 || seenMethod != http.MethodGet {
		t.Fatalf(
			"valid GET changed: status=%d calls=%d method=%q error=%v",
			out.StatusCode, calls, seenMethod, err,
		)
	}
}

func TestInvalidHandlerStatusRefused(t *testing.T) {
	// A final status outside the 200-599 gateway range must not pass
	// through verbatim, and an explicit WriteHeader(0) is a written
	// header: the old status==0 sentinel let a later WriteHeader(201)
	// overwrite it and forwarded -1/99/999 untouched. Both now answer
	// the 502 envelope; a valid first status is untouched.
	//
	// Interim 1xx statuses (100-199 except 101) are not a final
	// status in net/http (verified: a server ignores the latch, so
	// WriteHeader(103) then WriteHeader(201) answers 201, and 103
	// then a body answers an implicit 200): the recorder must not
	// latch them either, or an Early Hints handler answers 103 to
	// the gateway and loses its real status. 101 is terminal in
	// net/http but unrepresentable through API Gateway, so it fails
	// closed as 502 like any other out-of-range final status.
	cases := []struct {
		name string
		h    http.HandlerFunc
		want int
	}{
		{"zero then 201", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(0)
			w.WriteHeader(201)
			w.Write([]byte("x"))
		}, http.StatusBadGateway},
		{"999", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(999) }, http.StatusBadGateway},
		{"99", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(99) }, http.StatusBadGateway},
		{"negative", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(-1) }, http.StatusBadGateway},
		{"600", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(600) }, http.StatusBadGateway},
		{"101 switching protocols", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(101) }, http.StatusBadGateway},
		{"103 then 201", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(103)
			w.WriteHeader(201)
			w.Write([]byte("x"))
		}, 201},
		{"103 then write", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(103)
			w.Write([]byte("x"))
		}, http.StatusOK},
		{"100 then 201", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(100)
			w.WriteHeader(201)
			w.Write([]byte("x"))
		}, 201},
		{"199 only", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(199) }, http.StatusOK},
		{"103 flush then 201", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(103)
			if fl, ok := w.(http.Flusher); ok {
				fl.Flush()
			}
			w.WriteHeader(201)
			w.Write([]byte("x"))
		}, 201},
		{"valid 201", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(201); w.Write([]byte("x")) }, 201},
		{"valid 599", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(599) }, 599},
	}
	for _, tc := range cases {
		out, err := Handle(context.Background(), tc.h, event("GET", "/x"))
		if err != nil || out.StatusCode != tc.want {
			t.Errorf("%s: status=%d want %d err=%v", tc.name, out.StatusCode, tc.want, err)
		}
	}
}
func TestCookiesStoreHandlerOrder(t *testing.T) {
	var got []string
	h := http.HandlerFunc(func(_ http.ResponseWriter, r *http.Request) {
		got = append(got, r.Header.Values("Cookie")...)
	})
	e := event("GET", "/healthz")
	e.Cookies = []string{"a=b", "c=d", "e=f"}
	out, err := Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusOK {
		t.Fatalf("cookies dispatch changed: status=%d err=%v", out.StatusCode, err)
	}
	if len(got) != 3 || got[0] != "a=b" || got[1] != "c=d" || got[2] != "e=f" {
		t.Fatalf("cookie entries changed: %q", got)
	}
}

func TestInvalidCookieValueRefused(t *testing.T) {
	// A control byte in a Cookies entry refuses the request before
	// dispatch, exactly as a control byte in a header value does; the
	// constant "Cookie" field name is never re-scanned per entry.
	h := http.HandlerFunc(func(http.ResponseWriter, *http.Request) { t.Error("invalid cookie reached handler") })
	e := event("GET", "/healthz")
	e.Cookies = []string{"a=b", "bad\x01value"}
	out, err := Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusBadRequest {
		t.Fatalf("invalid cookie value accepted: status=%d err=%v", out.StatusCode, err)
	}
}
