package service

import (
	"bytes"
	"context"
	"encoding/json"
	"log"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

// logCapture is safe for concurrent log writes and reads: the stdlib
// logger serializes its own writes, but a bare bytes.Buffer read here
// would race any goroutine still logging after ServeHTTP returns.
type logCapture struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (c *logCapture) Write(p []byte) (int, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.buf.Write(p)
}

func (c *logCapture) String() string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.buf.String()
}

func TestEngineErrorsCannotForgeLogRecords(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		_ = json.NewEncoder(w).Encode(map[string]string{"error": "worker\r\nforged\t\x1b[31m\x7f"})
	}))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer engine.CloseIdleConnections()
	handler, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := handler.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	var captured logCapture
	// Inject a per-service logger instead of swapping the process-global
	// log output: log.SetOutput races every other goroutine still logging
	// through the standard logger (and captures unrelated tests' lines),
	// while handler.logger is read-only after construction, so this
	// capture is scoped to exactly this handler's goroutines.
	handler.logger = log.New(&captured, "", 0)
	response := httptest.NewRecorder()
	handler.ServeHTTP(response, httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("status=%d, body=%s", response.Code, response.Body)
	}
	text := captured.String()
	if strings.ContainsAny(text, "\r\t\x1b\x7f") || strings.Count(text, "\n") != 2 {
		t.Fatalf("engine error escaped its log record: %q", text)
	}
	if !strings.Contains(text, "workerforged[31m") {
		t.Fatalf("engine detail missing from log: %q", text)
	}
}
