//go:build !windows && !js && !wasip1

package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

// lockedBuffer synchronizes the drain child's stdout and stderr:
// exec copies each into it from its own goroutine, so a plain
// bytes.Buffer races — and under -race (service-check's gate) the
// race report, not the drain verdict, is what fails the run.
type lockedBuffer struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (b *lockedBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.Write(p)
}

func (b *lockedBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.String()
}

func TestMainDrainsBeforeExit(t *testing.T) {
	if os.Getenv("RESEMBL_TEST_DRAIN_CHILD") == "1" {
		os.Args = append(os.Args[:1], os.Args[3:]...)
		main()
		return
	}
	entered := make(chan struct{})
	unblock := make(chan struct{})
	var once sync.Once
	var enteredOnce sync.Once
	release := func() { once.Do(func() { close(unblock) }) }
	pin := strings.Repeat("a", 64)
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		// Once: httptest serves each request on its own goroutine and the
		// engine transport may retry on a reused connection (the request
		// carries a GetBody), so a second hit must not panic on a
		// double close — it would fail the drain verdict, not pass it.
		enteredOnce.Do(func() { close(entered) })
		<-unblock
		_ = json.NewEncoder(w).Encode(map[string]any{"index_sha256": pin, "artifact_sha256": pin, "generation": "g", "result": map[string]any{"matches": []any{}}})
	}))
	defer backend.Close()
	defer release()
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	address := listener.Addr().String()
	_ = listener.Close()
	token := filepath.Join(t.TempDir(), "token")
	if err := os.WriteFile(token, []byte(pin), 0600); err != nil {
		t.Fatal(err)
	}
	custody := t.TempDir()
	if err := os.Chmod(custody, 0700); err != nil {
		t.Fatal(err)
	}
	flags := args(t, map[string]string{"listen": address, "engine": backend.URL, "token-file": token, "custody": custody})
	executable, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	command := exec.Command(executable, append([]string{"-test.run=^TestMainDrainsBeforeExit$", "--"}, flags...)...)
	command.Env = append(scrubbedBuildEnv(), "RESEMBL_TEST_DRAIN_CHILD=1")
	logs := &lockedBuffer{}
	command.Stdout, command.Stderr = logs, logs
	if err := command.Start(); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- command.Wait() }()
	// Reap on every exit path when the happy path has not already
	// consumed `done`: an early t.Fatal (child never ready, backend
	// never entered) otherwise leaves the verdict to a Kill whose
	// Wait nobody joins, so the waiter goroutine outlives the test
	// and a rerun can meet the child still exiting against the freed
	// listen address. `reaped` flips only after a `<-done` below, so
	// the deferred join blocks solely on the not-yet-consumed path.
	var reaped bool
	defer func() {
		_ = command.Process.Kill()
		if !reaped {
			<-done
		}
	}()
	client := &http.Client{Timeout: 20 * time.Second}
	ready := false
	var lastStatus int
	// Elapsed-time bound, not a wall-clock deadline: time.Since reads
	// the monotonic clock, so a backward NTP step cannot extend this
	// probe without bound (a stuck child waited on forever) and a
	// forward step cannot truncate it before a slow-starting child
	// is ready (a false "did not start" failure).
	started := time.Now()
	for time.Since(started) < 20*time.Second {
		response, err := client.Get("http://" + address + "/healthz")
		if err == nil {
			// Only the served 204 proves this child is the one
			// answering: any status reaches the probe if some other
			// process already holds the port, and proceeding would
			// signal that stranger and time the wrong program.
			lastStatus = response.StatusCode
			_, _ = io.Copy(io.Discard, response.Body)
			_ = response.Body.Close()
			if response.StatusCode == http.StatusNoContent {
				ready = true
				break
			}
		}
		time.Sleep(20 * time.Millisecond)
	}
	if !ready {
		t.Fatalf("child did not start (last /healthz status %d); %s", lastStatus, logs.String())
	}
	result := make(chan error, 1)
	go func() {
		request, err := http.NewRequest("POST", "http://"+address+"/v1/find", strings.NewReader(`{"query":"ret"}`))
		if err != nil {
			result <- err
			return
		}
		request.Header.Set("Authorization", "Bearer "+pin)
		response, err := client.Do(request)
		if err == nil {
			// Bound the read: the expected body is 15 bytes, and an
			// unbounded ReadAll on a misbehaving child would buffer
			// without limit instead of failing the verdict.
			var body []byte
			body, err = io.ReadAll(io.LimitReader(response.Body, 1<<20))
			_ = response.Body.Close()
			if err == nil && (response.StatusCode != http.StatusOK || string(body) != `{"matches":[]}`) {
				err = fmt.Errorf("query response = %d %s", response.StatusCode, body)
			}
		}
		result <- err
	}()
	select {
	case <-entered:
	case <-time.After(20 * time.Second):
		t.Fatal("backend did not receive query")
	}
	if err := command.Process.Signal(shutdownSIGTERM); err != nil {
		t.Fatal(err)
	}
	// Negative observation window, not a duration verdict: a correct
	// child cannot exit here at any speed — Shutdown waits for the
	// in-flight handler, which the blocked backend holds — so `done`
	// firing is the bug whenever it fires, and the timer only bounds
	// how long we watch before releasing the backend. The deciding
	// verdicts are the selects after release: a child that did exit
	// early breaks the in-flight request (closed socket) and fails
	// there even if it slipped past this window. A select with both
	// cases ready picks one pseudo-randomly, so a child exiting at
	// the window end could still pass through the timer branch; the
	// non-blocking re-check of `done` after the window makes the
	// early-exit verdict deterministic: expiry alone proves nothing.
	select {
	case err := <-done:
		reaped = true
		t.Fatalf("main exited before backend completed: %v; %s", err, logs.String())
	case <-time.After(200 * time.Millisecond):
	}
	select {
	case err := <-done:
		reaped = true
		t.Fatalf("main exited before backend completed: %v; %s", err, logs.String())
	default:
	}
	release()
	select {
	case err := <-result:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(20 * time.Second):
		t.Fatal("query did not complete")
	}
	select {
	case err := <-done:
		reaped = true
		if err != nil {
			t.Fatalf("child exit: %v; %s", err, logs.String())
		}
	case <-time.After(20 * time.Second):
		t.Fatal("child did not stop after drain")
	}
	entries, err := os.ReadDir(custody)
	if err != nil || len(entries) != 0 {
		t.Fatalf("custody after completed query: %v, %v", entries, err)
	}
}

// TestMainJoinsShutdownOnListenFailure drives the shipped entry point
// with a listen address already held, so ListenAndServe fails while
// no signal has fired. main must exit promptly with the listen error:
// the failure path cancels the signal context before joining the
// shutdown goroutine, so the goroutine wakes, its Shutdown on the
// failed server is a no-op, and main reaches the fatal log instead
// of hanging on a goroutine no signal will wake.
func TestMainJoinsShutdownOnListenFailure(t *testing.T) {
	if os.Getenv("RESEMBL_TEST_LISTENFAIL_CHILD") == "1" {
		os.Args = append(os.Args[:1], os.Args[3:]...)
		main()
		return
	}
	holder, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = holder.Close() }()
	address := holder.Addr().String()
	pin := strings.Repeat("a", 64)
	token := filepath.Join(t.TempDir(), "token")
	if err := os.WriteFile(token, []byte(pin), 0600); err != nil {
		t.Fatal(err)
	}
	custody := t.TempDir()
	if err := os.Chmod(custody, 0700); err != nil {
		t.Fatal(err)
	}
	flags := args(t, map[string]string{"listen": address, "token-file": token, "custody": custody})
	executable, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	command := exec.Command(executable, append([]string{"-test.run=^TestMainJoinsShutdownOnListenFailure$", "--"}, flags...)...)
	command.Env = append(scrubbedBuildEnv(), "RESEMBL_TEST_LISTENFAIL_CHILD=1")
	logs := &lockedBuffer{}
	command.Stdout, command.Stderr = logs, logs
	if err := command.Start(); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- command.Wait() }()
	select {
	case err := <-done:
		if err == nil {
			t.Fatalf("child exited 0 on a held listen address; %s", logs.String())
		}
		if !strings.Contains(logs.String(), "address already in use") {
			t.Fatalf("child exit does not name the listen failure; %s", logs.String())
		}
	case <-time.After(20 * time.Second):
		_ = command.Process.Kill()
		<-done
		t.Fatal("child did not exit promptly on listen failure")
	}
}
