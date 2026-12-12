package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/aws/aws-lambda-go/events"
)

// scrubbedBuildEnv mirrors the helper in resembl-service's tests:
// strip inherited GOAMD64/GOARM64/GO386/GOARM/GORISCV64/GOPPC64/
// GOMIPS/GOMIPS64/GOWASM/GOFIPS140/GOEXPERIMENT/GOFLAGS/CGO_ENABLED so
// the plain build timed here cannot silently be a wide-level or
// instrumented build read as the shipped mode. The filtered environment is
// computed once and copied per call, so appends by concurrent
// command setup cannot overwrite one another's spare capacity.
var scrubbedBuildEnvValue []string
var scrubbedBuildEnvOnce sync.Once

func scrubbedBuildEnv() []string {
	// sync.Once: an unsynchronized nil-check races a concurrent
	// first writer's slice header if build workers ever fan out
	// here as they do under resembl-service.
	scrubbedBuildEnvOnce.Do(func() {
		env := os.Environ()
		out := make([]string, 0, len(env))
		for _, kv := range env {
			key, _, _ := strings.Cut(kv, "=")
			switch key {
			case "GOAMD64", "GOARM64", "GO386", "GOARM", "GORISCV64", "GOPPC64", "GOMIPS", "GOMIPS64", "GOWASM", "GOFIPS140", "GOEXPERIMENT", "GOFLAGS", "CGO_ENABLED":
				continue
			}
			out = append(out, kv)
		}
		scrubbedBuildEnvValue = out
	})
	out := make([]string, len(scrubbedBuildEnvValue))
	copy(out, scrubbedBuildEnvValue)
	return out
}

// TestScrubbedBuildEnvCopiesAreIsolated pins the copy contract.
// Each call returns a slice whose spare capacity belongs to the
// caller, so appending a build-mode variable by one worker cannot
// overwrite another worker's tail (a wide GOAMD64 or
// GOEXPERIMENT=simd leaking into the plain build read as shipped).
func TestScrubbedBuildEnvCopiesAreIsolated(t *testing.T) {
	a := scrubbedBuildEnv()
	b := scrubbedBuildEnv()
	if len(a) == 0 || len(b) == 0 {
		t.Fatal("scrubbed env is empty; copy check would be vacuous")
	}
	for _, kv := range a {
		key, _, _ := strings.Cut(kv, "=")
		switch key {
		case "GOAMD64", "GOARM64", "GO386", "GOARM", "GORISCV64", "GOPPC64", "GOMIPS", "GOMIPS64", "GOWASM", "GOFIPS140", "GOEXPERIMENT", "GOFLAGS", "CGO_ENABLED":
			t.Fatalf("scrubbed env still carries %s", key)
		}
	}
	origA0 := a[0]
	a[0] = "GOAMD64=v4"
	a = append(a, "GOEXPERIMENT=simd")
	_ = append(b, "GOAMD64=v2")
	if b[0] == "GOAMD64=v4" {
		t.Fatal("mutating one copy rewrote another caller's element")
	}
	c := scrubbedBuildEnv()
	if c[0] == "GOAMD64=v4" || c[0] != origA0 {
		t.Fatalf("caller mutation leaked into cached env: %q vs %q", c[0], origA0)
	}
	for _, kv := range c {
		if kv == "GOEXPERIMENT=simd" || kv == "GOAMD64=v2" || kv == "GOAMD64=v4" {
			t.Fatalf("caller append leaked into cached env: %q", kv)
		}
	}
	// Every fan-out worker must run exactly once: the leak channel
	// below is silent when no worker reports, so a worker skipped
	// (never started, or panicked before its check) would pass
	// vacuously. Count completions; require all 8 — the same
	// every-job-once proof the parallel build tests assert per
	// build name.
	var wg sync.WaitGroup
	bad := make(chan string, 8)
	var ran atomic.Int32
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			env := scrubbedBuildEnv()
			env = append(env, "GOFLAGS=-mod=readonly")
			for _, kv := range env {
				key, _, _ := strings.Cut(kv, "=")
				if key == "GOAMD64" || key == "GOARM64" || key == "GO386" || key == "GOARM" || key == "GORISCV64" || key == "GOPPC64" || key == "GOMIPS" || key == "GOMIPS64" || key == "GOWASM" || key == "GOFIPS140" || key == "GOEXPERIMENT" {
					bad <- kv
				}
			}
			ran.Add(1)
		}()
	}
	wg.Wait()
	close(bad)
	for kv := range bad {
		t.Fatalf("concurrent scrubbed env leaked %q", kv)
	}
	if got := ran.Load(); got != 8 {
		t.Fatalf("concurrent scrubbed env: %d of 8 workers ran", got)
	}
}

// TestBootstrapNamesWideInstructionSetLevel pins at the shipped
// lambda entry point that a wide-level bootstrap names itself
// not-the-shipped-mode in its startup log, while a shipped-level
// build keeps the shipped claim. The lambda binary ships at the
// same level as resembl-service (Makefile pins GOAMD64=v1 /
// GOARM64=v8.0 for both) and logs buildinfo.String() before the
// runtime loop, so a timing from a wide-level bootstrap must not
// read as the shipped level. The plain-build shipped claim is
// already pinned by TestBootstrapRuntimeDenyAll; this test judges
// only the wide side, on the bootstrap's own log line.
func TestBootstrapNamesWideInstructionSetLevel(t *testing.T) {
	level := map[string]string{
		"amd64": "GOAMD64",
		"arm64": "GOARM64",
	}[runtime.GOARCH]
	if level == "" {
		t.Fatalf("shipped instruction-set level not named for GOARCH=%s", runtime.GOARCH)
	}
	wide := map[string]string{
		"GOAMD64": "v3",
		"GOARM64": "v8.2",
	}[level]
	binary := filepath.Join(t.TempDir(), "bootstrap-wide")
	build := exec.Command("go", "build", "-o", binary, ".")
	build.Env = append(scrubbedBuildEnv(),
		"GOFLAGS=-mod=readonly", "GOTOOLCHAIN=local", "CGO_ENABLED=0",
		level+"="+wide)
	if out, err := build.CombinedOutput(); err != nil {
		t.Fatalf("wide-level build failed: %s", out)
	}
	// The bootstrap prints its build line before entering the
	// runtime loop; point it at a dead runtime endpoint so it exits
	// on the first poll instead of blocking, then judge the log.
	cmd := exec.Command(binary)
	cmd.Env = append(scrubbedBuildEnv(),
		"AWS_LAMBDA_RUNTIME_API=127.0.0.1:1", "_HANDLER=bootstrap")
	var out bytes.Buffer
	cmd.Stdout = &out
	cmd.Stderr = &out
	_ = cmd.Run() // a dead endpoint may exit nonzero; the log line is the verdict
	line := out.String()
	if !strings.Contains(line, "resembl-service build: go ") {
		t.Fatalf("wide-level startup log does not name the build mode: %q", line)
	}
	if !strings.Contains(line, "instruction-set level "+level+"="+wide) ||
		!strings.Contains(line, "not the shipped mode") {
		t.Fatalf("wide-level bootstrap reads as shipped mode: %q", line)
	}
	if strings.Contains(line, "optimized (shipped mode") {
		t.Fatalf("wide-level bootstrap wrongly claims shipped mode: %q", line)
	}
}

// lockedBuffer is an io.Writer safe for the two goroutines exec uses
// to copy a child's stdout and stderr into it.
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

// plainLambdaBin builds the plain (shipped-mode) bootstrap binary
// once per test-binary run and hands each caller its own copy: the
// plain assertions in TestBootstrapRuntimeDenyAll previously rebuilt
// the identical scrubbed-env binary they judge. Mirrors
// plainServiceBin in resembl-service tests: build once into a
// package-level temp dir (not any caller TempDir, which a
// -count>1 rerun replaces), hardlink per caller (binary only
// executed, never written in place; cross-device falls back to a
// copy), and cache/replay a build failure so a broken tree fails
// each consumer under its own name.
var (
	plainLambdaBinOnce sync.Once
	plainLambdaBinPath string
	plainLambdaBinErr  error
)

func plainLambdaBin(t *testing.T) string {
	t.Helper()
	plainLambdaBinOnce.Do(func() {
		dir, err := os.MkdirTemp("", "resembl-lambda-plainbin-")
		if err != nil {
			plainLambdaBinErr = err
			return
		}
		bin := filepath.Join(dir, "bootstrap-plain")
		command := exec.Command("go", "build", "-o", bin, ".")
		command.Env = append(scrubbedBuildEnv(),
			"GOFLAGS=-mod=readonly", "GOTOOLCHAIN=local", "CGO_ENABLED=0")
		if out, err := command.CombinedOutput(); err != nil {
			plainLambdaBinErr = fmt.Errorf("plain build: %v\n%s", err, out)
			return
		}
		plainLambdaBinPath = bin
	})
	if plainLambdaBinErr != nil {
		t.Fatal(plainLambdaBinErr)
	}
	dst := filepath.Join(t.TempDir(), "bootstrap")
	if err := os.Link(plainLambdaBinPath, dst); err != nil {
		data, readErr := os.ReadFile(plainLambdaBinPath)
		if readErr != nil {
			t.Fatal(readErr)
		}
		if writeErr := os.WriteFile(dst, data, 0o755); writeErr != nil {
			t.Fatal(writeErr)
		}
	}
	return dst
}

func TestBootstrapRuntimeDenyAll(t *testing.T) {
	// Shared plain build (see plainLambdaBin): the shipped-mode
	// assertions below judge the same scrubbed-env plain binary
	// every plain-side consumer builds, not a second link pass here.
	binary := plainLambdaBin(t)
	responses := make(chan events.APIGatewayV2HTTPResponse, 1)
	var next atomic.Int32
	runtime := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case strings.HasSuffix(r.URL.Path, "/runtime/invocation/next"):
			if next.Add(1) > 1 {
				<-r.Context().Done()
				return
			}
			w.Header().Set("Lambda-Runtime-Aws-Request-Id", "fixture-request")
			w.Header().Set("Lambda-Runtime-Deadline-Ms", fmt.Sprint(time.Now().Add(30*time.Second).UnixMilli()))
			_, _ = io.WriteString(w, `{"version":"2.0","rawPath":"/v1/find","requestContext":{"http":{"method":"POST"}},"headers":{"authorization":"Bearer fixture"},"body":"{\"query\":\"x\"}"}`)
		case strings.HasSuffix(r.URL.Path, "/runtime/invocation/fixture-request/response"):
			var out events.APIGatewayV2HTTPResponse
			if json.NewDecoder(r.Body).Decode(&out) != nil {
				t.Error("bad runtime response")
			}
			responses <- out
			w.WriteHeader(http.StatusAccepted)
		default:
			http.Error(w, "unexpected", 500)
		}
	}))
	defer runtime.Close()
	cmd := exec.Command(binary)
	cmd.Env = append(scrubbedBuildEnv(), "AWS_LAMBDA_RUNTIME_API="+strings.TrimPrefix(runtime.URL, "http://"), "_HANDLER=bootstrap")
	var log lockedBuffer
	cmd.Stdout = &log
	cmd.Stderr = &log
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	// Wait exactly once, in a goroutine: the log read below must
	// synchronize with exec's copy goroutines (Wait is that
	// synchronization), and a second Wait in a deferred cleanup
	// would be an error the old code discarded.
	waitDone := make(chan error, 1)
	go func() { waitDone <- cmd.Wait() }()
	defer func() {
		_ = cmd.Process.Kill()
		<-waitDone
	}()
	select {
	case out := <-responses:
		if out.StatusCode != http.StatusForbidden {
			t.Fatalf("expected deny, got %d", out.StatusCode)
		}
	case <-time.After(15 * time.Second):
		t.Fatal("runtime response timeout")
	}
	// The startup log names the build mode, as resembl-service's does,
	// so a timing from a -race or unoptimized bootstrap cannot pass
	// as the shipped mode. Read when the runtime loop has answered:
	// the line is printed before the loop starts, and that answer
	// proves the bootstrap ran. Synchronization is the locked
	// buffer's own mutex, not a sleep or a second rendezvous on
	// process exit — the bootstrap is still blocked in its loop.
	line := log.String()
	if !strings.Contains(line, "resembl-service build: go ") {
		t.Fatalf("startup log does not name the build mode: %q", line)
	}
	// A prefix check alone passes a race/cover/unoptimized bootstrap
	// whose figure is then read as the shipped mode. Require the
	// shipped verdict for this plain build, so a mode-naming
	// regression (unknown mode claimed clean) fails here.
	if !strings.Contains(line, "optimized (shipped mode") || !strings.Contains(line, "race=false") {
		t.Fatalf("plain startup log does not name the shipped mode: %q", line)
	}
	if strings.Contains(line, "not the shipped mode") || strings.Contains(line, "unknown mode") {
		t.Fatalf("plain startup log wrongly denies the shipped mode: %q", line)
	}
}
