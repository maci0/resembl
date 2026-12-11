package service

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// countingTransport wraps the first engine response body in a
// read counter, so the error-path read plus the deferred drain
// must consume the whole oversize body exactly: a
// connection-count verdict alone passes a short drain when the
// transport slurps the small remainder itself to reuse the conn.
type countingTransport struct {
	base  http.RoundTripper
	n     *atomic.Int64
	first atomic.Bool
}

func (c *countingTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	resp, err := c.base.RoundTrip(req)
	if err != nil {
		return resp, err
	}
	// Count only the first (oversize error) response: the second
	// request's small success body would otherwise inflate the
	// exact-bytes verdict by its own length.
	if c.first.CompareAndSwap(false, true) {
		resp.Body = &countingReadCloser{r: resp.Body, n: c.n}
	}
	return resp, nil
}

type countingReadCloser struct {
	r io.ReadCloser
	n *atomic.Int64
}

func (c *countingReadCloser) Read(p []byte) (int, error) {
	n, err := c.r.Read(p)
	c.n.Add(int64(n))
	return n, err
}

func (c *countingReadCloser) Close() error { return c.r.Close() }

func TestEngineErrorBodyDrainedForReuse(t *testing.T) {
	// httptest serves each request on its own goroutine, so the
	// handler-side counter must be atomic: a plain int incremented
	// there races with the increment for the next request and with
	// the final read below.
	//
	// Size the first reply from the production bounds it must
	// straddle, named instead of a hand-inlined 2<<20: the error
	// path reads at most 1 MiB+1 (http_engine.go's LimitReader)
	// and the deferred drain at most 1 MiB, so only the drain
	// decides whether the remainder past the error read is
	// consumed and the connection reused. A small error body was
	// fully read by the error path itself, so a test over it
	// passed with the drain deleted outright -- the transport
	// just dialed a second connection and request counting never
	// noticed. The verdicts are therefore the connection count
	// and the exact drained byte count over an oversize body,
	// not the call count.
	const drainBound = 1 << 20          // mirrors http_engine.go deferred drain LimitReader
	const errorReadCap = drainBound + 1 // mirrors http_engine.go error-path LimitReader
	// One byte short of cap+bound, deliberately: with exactly
	// cap+bound bytes the drain's LimitReader exhausts at the body
	// end without ever reading the transport's EOF, and connection
	// reuse becomes a race against the transport's read loop
	// (observed flaky) rather than a property of the drain. The
	// spare byte lets io.Copy observe a real EOF through the drain,
	// so reuse is deterministic; the exact byte counter below still
	// pins the drain to consuming every remaining byte, which a
	// bound regressed by more than that spare byte fails.
	const bodySize = errorReadCap + drainBound - 1
	var calls atomic.Int64
	var conns atomic.Int64
	var drained atomic.Int64
	// Build the oversize body once, outside the handler, instead of a
	// fresh ~2 MiB ``strings.Repeat`` allocation per request: the handler
	// writes the same bytes on every oversize reply it serves.
	oversizeBody := strings.Repeat("e", bodySize)
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if calls.Add(1) == 1 {
			w.WriteHeader(http.StatusBadGateway)
			fmt.Fprint(w, oversizeBody)
			return
		}
		w.WriteHeader(http.StatusOK)
		fmt.Fprint(w, `{"matches":[]}`)
	}))
	server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
		if state == http.StateNew {
			conns.Add(1)
		}
	}
	server.Start()
	defer server.Close()
	engine, err := NewLocalEngine(server.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	engine.client.Transport = &countingTransport{base: engine.client.Transport, n: &drained}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if _, err := engine.Find(ctx, json.RawMessage(`{"query":"x"}`)); err == nil {
		t.Fatal("expected engine rejection")
	}
	out, err := engine.Find(ctx, json.RawMessage(`{"query":"x"}`))
	if err != nil {
		t.Fatal(err)
	}
	if string(out) != `{"matches":[]}` {
		t.Fatalf("unexpected output %s", out)
	}
	if n := calls.Load(); n != 2 {
		t.Fatalf("calls = %d", n)
	}
	if n := conns.Load(); n != 1 {
		t.Fatalf("engine opened %d connections for 2 requests, want 1 (oversize error body not drained for reuse)", n)
	}
	// Exact bytes, not merely reused: the error read consumes
	// errorReadCap and the drain the rest, so the counter must
	// see the whole body. A drain short by any byte leaves the
	// counter below bodySize even when the transport slurps the
	// tail (below this wrapper) and the connection count above
	// still passes.
	if got := drained.Load(); got != bodySize {
		// (exact-byte verdict above; bound itself pinned by the next test)
		t.Fatalf("engine read %d bytes of %d-byte error body, want exactly %d (error cap %d + drain %d)", got, bodySize, bodySize, errorReadCap, drainBound)
	}
}

// TestEngineErrorDrainBoundIsExact pins the deferred drain bound itself,
// which the reuse test above deliberately cannot: its body stops one
// byte short of errorReadCap+drainBound so io.Copy observes a real EOF
// and reuse is deterministic, but that spare byte lets a bound shrunk
// by one byte still consume the whole body and pass. Here the body runs
// one byte past cap+bound and the verdict is only the wrapper's byte
// counter (no connection-reuse claim, so no EOF race): the error read
// takes errorReadCap and the drain must take exactly drainBound -- one
// byte less leaves the counter short, one byte more reads the spare
// byte, both refused. The transport's close-time slurp of the last
// unread byte reads below this wrapper, so it cannot move the counter.
func TestEngineErrorDrainBoundIsExact(t *testing.T) {
	const drainBound = 1 << 20          // mirrors http_engine.go deferred drain LimitReader
	const errorReadCap = drainBound + 1 // mirrors http_engine.go error-path LimitReader
	const bodySize = errorReadCap + drainBound + 1
	var drained atomic.Int64
	// As above: one shared oversize body, not a per-request allocation.
	oversizeBody := strings.Repeat("e", bodySize)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusBadGateway)
		fmt.Fprint(w, oversizeBody)
	}))
	defer server.Close()
	engine, err := NewLocalEngine(server.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	engine.client.Transport = &countingTransport{base: engine.client.Transport, n: &drained}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if _, err := engine.Find(ctx, json.RawMessage(`{"query":"x"}`)); err == nil {
		t.Fatal("expected engine rejection")
	}
	if got, want := drained.Load(), int64(errorReadCap+drainBound); got != want {
		t.Fatalf("engine read %d bytes, want exactly %d (error cap %d + drain bound %d); drain bound drifted by %d", got, want, errorReadCap, drainBound, got-want)
	}
}
