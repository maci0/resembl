package lambdaproxy

import (
	"context"
	"encoding/base64"
	"io"
	"net/http"
	"strings"
	"testing"
)

// TestWrappedBase64AtBodyLimit pins the size guard's unit: the decoder
// ignores CR/LF, so EncodedLen(maxBody) bounds only the significant
// characters. A wrapped (newline every 76 chars) or trailing-newline
// encoding of exactly maxBody bytes must reach the handler whole; one
// byte more decoded must still be 413, and an invalid tail still 400.
func TestWrappedBase64AtBodyLimit(t *testing.T) {
	wrap := func(enc string) string {
		var sb strings.Builder
		for i := 0; i < len(enc); i += 76 {
			end := i + 76
			if end > len(enc) {
				end = len(enc)
			}
			sb.WriteString(enc[i:end])
			sb.WriteByte('\n')
		}
		return sb.String()
	}
	var got []byte
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got, _ = io.ReadAll(r.Body)
		w.WriteHeader(http.StatusNoContent)
	})
	e := event("POST", "/v1/find")
	e.IsBase64Encoded = true

	raw := []byte(strings.Repeat("x", maxBody))
	enc := base64.StdEncoding.EncodeToString(raw)
	for _, body := range []string{wrap(enc), enc + "\n", enc + "\r\n"} {
		got = nil
		e.Body = body
		out, err := Handle(context.Background(), h, e)
		if err != nil || out.StatusCode != http.StatusNoContent || len(got) != maxBody {
			t.Fatalf("at-limit wrapped body: status=%d got=%d err=%v", out.StatusCode, len(got), err)
		}
	}

	e.Body = wrap(base64.StdEncoding.EncodeToString(append(raw, 'y')))
	out, err := Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusRequestEntityTooLarge {
		t.Fatalf("over-limit wrapped body: status=%d err=%v", out.StatusCode, err)
	}

	e.Body = wrap(enc[:len(enc)-4]) + "!!!!"
	out, err = Handle(context.Background(), h, e)
	if err != nil || out.StatusCode != http.StatusBadRequest {
		t.Fatalf("invalid wrapped tail: status=%d err=%v", out.StatusCode, err)
	}
}
