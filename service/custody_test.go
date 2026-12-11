package service

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"strings"
	"testing"
	"time"
)

type uncertainEngine struct{}

func (uncertainEngine) Find(context.Context, json.RawMessage) (json.RawMessage, error) {
	return nil, errors.New("lost response")
}
func TestCustodySurvivesRestartAfterUnknownOutcome(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), uncertainEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SetCustody(c); err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
	if w.Code != 503 {
		t.Fatal(w.Code)
	}
	recovered, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = recovered.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatalf("unknown execution lost after restart: %v", err)
	}
}
func TestCustodyDefiniteCompletionReleases(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	c, err := NewFileCustody(dir, 1)
	if err != nil {
		t.Fatal(err)
	}
	release, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if _, err = c.Claim(); !errors.Is(err, ErrCapacity) {
		t.Fatal("capacity not bounded")
	}
	if err = release(); err != nil {
		t.Fatal(err)
	}
	again, err := c.Claim()
	if err != nil {
		t.Fatal(err)
	}
	if err = again(); err != nil {
		t.Fatal(err)
	}
}

// 400 and 413 are fully received validation rejections; 409 is /find-pinned's
// index identity mismatch, answered before any query runs.
//
// The expected wire status is named per case, never derived by a
// “status >= 500“ fold: production relays a 4xx verbatim and masks
// every non-4xx engine answer as 503 (service.go: “>= 400 && < 500“),
// so a 3xx backend answer (redirect refused by the engine client)
// also surfaces as 503 while retaining custody. A “>= 500“ oracle
// would expect the 3xx verbatim, enshrining a wrong status, and would
// pass a production change that masked 599 differently only if the
// fold happened to match. 499/500 straddle the relay boundary.
func TestCustodyValidationRejectionReleasesOnlyKnownStatuses(t *testing.T) {
	cases := []struct {
		status int
		want   int
	}{
		{400, 400},
		{413, 413},
		{401, 401},
		{409, 409},
		{422, 422},
		{499, 499},
		{500, http.StatusServiceUnavailable},
		{503, http.StatusServiceUnavailable},
		{302, http.StatusServiceUnavailable},
	}
	for _, tc := range cases {
		status, want := tc.status, tc.want
		t.Run(strconv.Itoa(status), func(t *testing.T) {
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(status)
				_, _ = w.Write([]byte(`{"error":"rejected"}`))
			}))
			defer backend.Close()
			engine, err := NewLocalEngine(backend.URL)
			if err != nil {
				t.Fatal(err)
			}
			defer engine.CloseIdleConnections()
			dir := t.TempDir()
			if err := os.Chmod(dir, 0700); err != nil {
				t.Fatal(err)
			}
			custody, err := NewFileCustody(dir, 1)
			if err != nil {
				t.Fatal(err)
			}
			s, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), engine, "index", 1, time.Second)
			if err != nil {
				t.Fatal(err)
			}
			if err := s.SetCustody(custody); err != nil {
				t.Fatal(err)
			}
			w := httptest.NewRecorder()
			s.ServeHTTP(w, httptest.NewRequest("POST", "/v1/find", strings.NewReader(`{"query":"ret"}`)))
			if w.Code != want {
				t.Fatalf("status = %d, want %d", w.Code, want)
			}
			release, err := custody.Claim()
			if status == 400 || status == 409 || status == 413 {
				if err != nil {
					t.Fatalf("validation rejection retained capacity: %v", err)
				}
				if err := release(); err != nil {
					t.Fatal(err)
				}
			} else if !errors.Is(err, ErrCapacity) {
				t.Fatalf("uncertain rejection released capacity: %v", err)
			}
		})
	}
}
