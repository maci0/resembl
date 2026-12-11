// Package lambdaproxy adapts API Gateway HTTP API v2 events to an existing handler.
package lambdaproxy

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"

	"github.com/aws/aws-lambda-go/events"
)

const (
	maxBody     = 8 << 20
	maxResponse = 4 << 20
)

// Pre-marshalled error envelopes: the three messages are fixed, so
// re-marshalling (and re-base64-encoding) them on every rejected
// request is pure repeat work on the per-invocation path.
var (
	errBadRequestBody      = []byte(`{"error":"bad request"}`)
	errRequestTooLarge     = []byte(`{"error":"request too large"}`)
	errResponseTooLarge    = []byte(`{"error":"response too large"}`)
	errBadRequestB64       = base64.StdEncoding.EncodeToString(errBadRequestBody)
	errRequestTooLargeB64  = base64.StdEncoding.EncodeToString(errRequestTooLarge)
	errResponseTooLargeB64 = base64.StdEncoding.EncodeToString(errResponseTooLarge)
)

type response struct {
	header   http.Header
	status   int
	body     bytes.Buffer
	overflow bool
}

func (r *response) Header() http.Header { return r.header }
func (r *response) WriteHeader(status int) {
	if r.status == 0 {
		r.status = status
	}
}
func (r *response) Write(p []byte) (int, error) {
	if r.status == 0 {
		r.status = http.StatusOK
	}
	if len(p) > maxResponse-r.body.Len() {
		r.overflow = true
		return 0, errors.New("response too large")
	}
	return r.body.Write(p)
}

// Handle preserves the handler's authorization and request cancellation. It never
// treats API Gateway identity claims as a grant and does not establish durable stop.
func Handle(ctx context.Context, h http.Handler, event events.APIGatewayV2HTTPRequest) (events.APIGatewayV2HTTPResponse, error) {
	isHead := event.RequestContext.HTTP.Method == http.MethodHead
	bad := func(code int) (events.APIGatewayV2HTTPResponse, error) {
		// Same JSON error envelope as the HTTP service's writeError, so
		// an API Gateway caller parses one shape on every path instead
		// of an empty body here. A HEAD answer carries the headers but
		// no body, as HEAD requires (and as the Python server sends it).
		body, encoded := errBadRequestBody, errBadRequestB64
		switch code {
		case http.StatusRequestEntityTooLarge:
			body, encoded = errRequestTooLarge, errRequestTooLargeB64
		case http.StatusBadGateway:
			body, encoded = errResponseTooLarge, errResponseTooLargeB64
		}
		if isHead {
			return events.APIGatewayV2HTTPResponse{
				StatusCode:      code,
				Headers:         map[string]string{"Content-Type": "application/json", "Content-Length": fmt.Sprint(len(body))},
				Body:            "",
				IsBase64Encoded: false,
			}, nil
		}
		return events.APIGatewayV2HTTPResponse{
			StatusCode:      code,
			Headers:         map[string]string{"Content-Type": "application/json"},
			Body:            encoded,
			IsBase64Encoded: true,
		}, nil
	}
	if h == nil || event.Version != "2.0" || event.RequestContext.HTTP.Method == "" || !strings.HasPrefix(event.RawPath, "/") || strings.HasPrefix(event.RawPath, "//") || strings.ContainsAny(event.RawPath, "?#\r\n") || strings.ContainsAny(event.RawQueryString, "\r\n#") {
		return bad(http.StatusBadRequest)
	}
	target := event.RawPath
	if event.RawQueryString != "" {
		target += "?" + event.RawQueryString
	}
	parsed, err := url.ParseRequestURI(target)
	if err != nil || parsed.IsAbs() || parsed.Host != "" {
		return bad(http.StatusBadRequest)
	}
	if len(event.Body) > base64.StdEncoding.EncodedLen(maxBody) {
		return bad(http.StatusRequestEntityTooLarge)
	}
	// Decode once into a DecodedLen-sized buffer instead of
	// DecodeString's own allocation plus the []byte copy below.
	// The plain-text branch wraps the event string directly:
	// strings.NewReader needs no copy, and the length is already
	// bounded above by the EncodedLen guard (a plain body is at
	// most maxBody bytes when its length passes it).
	var bodyReader io.Reader
	if event.IsBase64Encoded {
		decoded := make([]byte, base64.StdEncoding.DecodedLen(len(event.Body)))
		n, err := base64.StdEncoding.Decode(decoded, []byte(event.Body))
		if err != nil {
			return bad(http.StatusBadRequest)
		}
		if n > maxBody {
			return bad(http.StatusRequestEntityTooLarge)
		}
		bodyReader = bytes.NewReader(decoded[:n])
	} else {
		if len(event.Body) > maxBody {
			return bad(http.StatusRequestEntityTooLarge)
		}
		bodyReader = strings.NewReader(event.Body)
	}
	req, err := http.NewRequestWithContext(ctx, event.RequestContext.HTTP.Method, "http://lambda.invalid"+target, bodyReader)
	if err != nil {
		return bad(http.StatusBadRequest)
	}
	seen := make(map[string]bool, len(event.Headers))
	for name, value := range event.Headers {
		canonical := http.CanonicalHeaderKey(name)
		if seen[canonical] {
			return bad(http.StatusBadRequest)
		}
		seen[canonical] = true
		if !validHeader(name, value) || canonical == "Authorization" && strings.Contains(value, ",") || canonical == "Cookie" && len(event.Cookies) != 0 {
			return bad(http.StatusBadRequest)
		}
		req.Header.Set(name, value)
	}
	for _, cookie := range event.Cookies {
		if !validHeader("Cookie", cookie) {
			return bad(http.StatusBadRequest)
		}
		req.Header.Add("Cookie", cookie)
	}
	w := &response{header: make(http.Header)}
	h.ServeHTTP(w, req)
	if w.overflow {
		return bad(http.StatusBadGateway)
	}
	if w.status == 0 {
		w.status = http.StatusOK
	}
	out := events.APIGatewayV2HTTPResponse{StatusCode: w.status, Headers: map[string]string{}}
	// A HEAD answer carries no body: the Python server sends the
	// headers with a Content-Length for the body it did not write,
	// and net/http does the same on a direct server. The Lambda
	// adapter must not leak the handler's JSON body here, so a HEAD
	// invocation never base64-encodes a body it is about to discard.
	if isHead {
		out.Body = ""
		out.IsBase64Encoded = true
	} else {
		out.Body = base64.StdEncoding.EncodeToString(w.body.Bytes())
		out.IsBase64Encoded = true
	}
	for key, values := range w.header {
		if strings.EqualFold(key, "Set-Cookie") {
			out.Cookies = append(out.Cookies, values...)
			continue
		}
		// Most headers carry one value; Join allocates a fresh
		// string even then, so pass the single value through.
		if len(values) == 1 {
			out.Headers[key] = values[0]
		} else {
			out.Headers[key] = strings.Join(values, ", ")
		}
	}
	if isHead && w.header.Get("Content-Length") == "" {
		out.Headers["Content-Length"] = fmt.Sprint(w.body.Len())
	}
	return out, nil
}
func validHeader(name, value string) bool {
	if name == "" {
		return false
	}
	// Byte scan, verbatim verdict: the tests only ask whether a byte
	// is 127 or below 32 (value) or an ASCII token char (name), so a
	// rune decode can never change the answer — every byte of a
	// multi-byte rune is >= 128 and fails both spellings as the rune
	// did. Scanning bytes also stops the per-rune decode the range
	// loops paid on every header of every request.
	for i := 0; i < len(value); i++ {
		if c := value[i]; c == 127 || c < 32 && c != 9 {
			return false
		}
	}
	for i := 0; i < len(name); i++ {
		c := name[i]
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || strings.IndexByte("!#$%&'*+-.^_`|~", c) >= 0) {
			return false
		}
	}
	return true
}
