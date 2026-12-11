//go:build unix

package service

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestCustodySyncOpenFailurePreventsDispatch(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "custody")
	if err := os.Mkdir(dir, 0300); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = os.Chmod(dir, 0700) }()
	custody, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	// The premise is that mode 0300 refuses the open syncDir performs.
	// A runner with DAC override (root, CAP_DAC_OVERRIDE) opens it
	// anyway: the claim then succeeds and dispatches, so the 503
	// verdict below fails an unchanged build for a capability the
	// runner lacks, not for broken custody code. Probe the same open
	// and skip, naming the missing capability, where it succeeds.
	if f, err := os.Open(dir); err == nil {
		_ = f.Close()
		t.Skip("mode 0300 directory still opened (DAC override, e.g. root runner): sync-open failure cannot be staged here")
	}
	handler, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), fuzzEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := handler.SetCustody(custody); err != nil {
		t.Fatal(err)
	}
	response := httptest.NewRecorder()
	handler.ServeHTTP(response, httptest.NewRequest(http.MethodPost, "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("unsynced claim dispatched: %d %s", response.Code, response.Body)
	}
	var envelope map[string]string
	if err := json.Unmarshal(response.Body.Bytes(), &envelope); err != nil || envelope["error"] != "capacity unavailable" {
		t.Fatalf("capacity refusal: %s, %v", response.Body, err)
	}
	if _, err := os.Stat(filepath.Join(dir, "slot-00")); err != nil {
		t.Fatalf("failed claim was not retained: %v", err)
	}
}

func TestCustodyReleasePropagatesSyncOpenFailure(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "custody")
	if err := os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = os.Chmod(dir, 0700) }()
	custody, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	release, err := custody.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(dir, 0300); err != nil {
		t.Fatal(err)
	}
	// Same DAC-override probe as the claim test: where 0300 still
	// opens, release's sync succeeds and the ErrPermission verdict
	// would fail unchanged code on a root runner.
	if f, err := os.Open(dir); err == nil {
		_ = f.Close()
		t.Skip("mode 0300 directory still opened (DAC override, e.g. root runner): sync-open failure cannot be staged here")
	}
	if err := release(); !errors.Is(err, os.ErrPermission) {
		t.Fatalf("release hid sync open failure: %v", err)
	}
}
