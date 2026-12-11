package lambdaproxy

import (
	"context"
	"encoding/base64"
	"io"
	"net/http"
	"net/http/httptest"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/aws/aws-lambda-go/events"
	service "github.com/maci0/resembl/service"
)

func TestHeadPreservesHandlerContentLength(t *testing.T) {
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.ServeContent(w, r, "snippet.txt", time.Time{}, strings.NewReader("ret\n"))
	})
	server := httptest.NewServer(h)
	defer server.Close()
	request, err := http.NewRequest(http.MethodHead, server.URL, nil)
	if err != nil {
		t.Fatal(err)
	}
	response, err := server.Client().Do(request)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	out, err := Handle(context.Background(), h, event(http.MethodHead, "/snippet.txt"))
	if err != nil || out.StatusCode != response.StatusCode || out.Body != "" || out.Headers["Content-Length"] != response.Header.Get("Content-Length") {
		t.Fatalf("HEAD metadata changed: gateway=%#v, HTTP length=%q, error=%v", out, response.Header.Get("Content-Length"), err)
	}
}

// TestHeadErrorContentLengthMatchesBody pins the rejected-HEAD
// Content-Length numerically: it must equal the byte length of the
// JSON envelope a non-HEAD rejection carries, for every error path
// (400 bad request, 413 too large, 502 response too large). A
// hand-written length literal beside the envelope drifts silently
// when the message text changes; deriving it from the body (and
// pinning it here against the decoded non-HEAD body) cannot.
func TestHeadErrorContentLengthMatchesBody(t *testing.T) {
	noop := http.HandlerFunc(func(http.ResponseWriter, *http.Request) {})
	big := http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { _, _ = w.Write(make([]byte, maxResponse+1)) })
	cases := []struct {
		name    string
		handler http.Handler
		setup   func(*events.APIGatewayV2HTTPRequest)
		want    int
	}{
		{"bad request", noop, func(e *events.APIGatewayV2HTTPRequest) { e.RawPath = "//evil" }, http.StatusBadRequest},
		{"request too large", noop, func(e *events.APIGatewayV2HTTPRequest) { e.Body = strings.Repeat("x", maxBody+1) }, http.StatusRequestEntityTooLarge},
		{"response too large", big, func(e *events.APIGatewayV2HTTPRequest) {}, http.StatusBadGateway},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			head := event(http.MethodHead, "/v1/find")
			tc.setup(&head)
			headOut, err := Handle(context.Background(), tc.handler, head)
			if err != nil || headOut.StatusCode != tc.want || headOut.Body != "" {
				t.Fatalf("HEAD rejection: status=%d body=%q err=%v", headOut.StatusCode, headOut.Body, err)
			}
			plain := event(http.MethodGet, "/v1/find")
			tc.setup(&plain)
			plainOut, _ := Handle(context.Background(), tc.handler, plain)
			decoded, derr := base64.StdEncoding.DecodeString(plainOut.Body)
			if derr != nil || plainOut.StatusCode != tc.want {
				t.Fatalf("non-HEAD rejection: status=%d err=%v", plainOut.StatusCode, derr)
			}
			if got, want := headOut.Headers["Content-Length"], strconv.Itoa(len(decoded)); got != want {
				t.Fatalf("HEAD Content-Length = %q, want %q (len of %q)", got, want, decoded)
			}
		})
	}
}

func TestHeadCarriesNoBodyFile(t *testing.T) {
	e := &engine{}
	h, err := service.New(service.DenyAll{}, e, "fixture", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	out, err := Handle(context.Background(), h, event("HEAD", "/v1/find"))
	if err != nil || out.StatusCode != http.StatusMethodNotAllowed {
		t.Fatalf("head status: %d %v", out.StatusCode, err)
	}
	if out.Body != "" {
		t.Fatalf("head body leaked: %q", out.Body)
	}
	if out.Headers["Allow"] != "POST" {
		t.Fatalf("head Allow: %q", out.Headers["Allow"])
	}
	if out.Headers["Content-Length"] == "" || out.Headers["Content-Length"] == "0" {
		t.Fatalf("head Content-Length missing: %q", out.Headers["Content-Length"])
	}
}

func TestOnlyExactHeadSuppressesTheHTTPBody(t *testing.T) {
	e := &engine{}
	handler, err := service.New(service.DenyAll{}, e, "fixture", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	server := httptest.NewServer(handler)
	defer server.Close()
	for _, method := range []string{"HEAD", "head", "Head", "hEaD"} {
		t.Run(method, func(t *testing.T) {
			request, err := http.NewRequest(method, server.URL+"/v1/find", nil)
			if err != nil {
				t.Fatal(err)
			}
			direct, err := server.Client().Do(request)
			if err != nil {
				t.Fatal(err)
			}
			body, readErr := io.ReadAll(direct.Body)
			closeErr := direct.Body.Close()
			if readErr != nil || closeErr != nil {
				t.Fatalf("direct response body: %v %v", readErr, closeErr)
			}
			adapted, err := Handle(context.Background(), handler, event(method, "/v1/find"))
			if err != nil {
				t.Fatal(err)
			}
			decoded, err := base64.StdEncoding.DecodeString(adapted.Body)
			if err != nil {
				t.Fatal(err)
			}
			if adapted.StatusCode != direct.StatusCode || string(decoded) != string(body) || adapted.Headers["Allow"] != direct.Header.Get("Allow") {
				t.Fatalf("method %q: adapter %d/%q differs from HTTP %d/%q", method, adapted.StatusCode, decoded, direct.StatusCode, body)
			}
		})
	}
}
