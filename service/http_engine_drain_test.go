package service

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestEngineErrorBodyDrainedForReuse(t *testing.T) {
	// httptest serves each request on its own goroutine, so the
	// handler-side counter must be atomic: a plain int incremented
	// there races with the increment for the next request and with
	// the final read below.
	//
	// The first reply's body is 2 MiB: past the error path's own
	// 1 MiB+1 read cap, so only the deferred drain (1 MiB) decides
	// whether the remainder is consumed and the connection reused.
	// A small error body was fully read by the error path itself, so
	// a test over it passed with the drain deleted outright -- the
	// transport just dialed a second connection and request counting
	// never noticed. The verdict is therefore the connection count
	// over an oversize body, not the call count.
	var calls atomic.Int64
	var conns atomic.Int64
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if calls.Add(1) == 1 {
			w.WriteHeader(http.StatusBadGateway)
			fmt.Fprint(w, strings.Repeat("e", 2<<20))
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
}
