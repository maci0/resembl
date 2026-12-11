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
	// The premise is that the chmod to 0300 makes the sync fail.
	// A runner with DAC override (root, CAP_DAC_OVERRIDE) still opens
	// a 0300 directory, so probing only the open would skip even
	// though the held-dirFile path in syncDirFile also refuses on
	// the owner-read bit and the 503 verdict holds there. Probe the
	// verdict itself: skip only where this sync would succeed, which
	// is exactly where the claim could dispatch.
	if err := syncDirFile(custody.dirFile, dir); err == nil {
		t.Skip("mode 0300 directory sync succeeds here (DAC override, e.g. root runner): sync failure cannot be staged here")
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
	// Same verdict probe as the claim test: skip only where the
	// release sync itself would succeed (DAC override can still
	// open and sync a 0300 directory through the per-call fallback,
	// while the held-dirFile path refuses on the owner-read bit).
	if err := syncDirFile(custody.dirFile, dir); err == nil {
		t.Skip("mode 0300 directory sync succeeds here (DAC override, e.g. root runner): sync failure cannot be staged here")
	}
	if err := release(); !errors.Is(err, os.ErrPermission) {
		t.Fatalf("release hid sync open failure: %v", err)
	}
}
