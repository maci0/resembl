package service

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestEngineErrorBodyDrainedForReuse(t *testing.T) {
	// httptest serves each request on its own goroutine, so the
	// handler-side counter must be atomic: a plain int incremented
	// there races with the increment for the next request and with
	// the final read below.
	var calls atomic.Int64
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if calls.Add(1) == 1 {
			w.WriteHeader(http.StatusBadGateway)
			fmt.Fprint(w, `{"error":"engine unavailable"}`)
			return
		}
		w.WriteHeader(http.StatusOK)
		fmt.Fprint(w, `{"matches":[]}`)
	}))
	defer server.Close()
	engine, err := NewLocalEngine(server.URL)
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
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
}
