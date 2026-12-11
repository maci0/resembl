package service

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

// TestMetricsRequiresQueryAuthorization pins the deny side of the matrix:
// /metrics must not be readable without the same credential that can query,
// while /healthz remains open for probes.
func TestMetricsRequiresQueryAuthorization(t *testing.T) {
	deny, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return false, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = deny.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	deny.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/metrics", nil))
	if w.Code != http.StatusForbidden {
		t.Fatalf("unauthenticated /metrics gave %d, want 403", w.Code)
	}
	w = httptest.NewRecorder()
	deny.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if w.Code != http.StatusNoContent {
		t.Fatalf("/healthz gave %d, want 204 (probes stay unauthenticated)", w.Code)
	}

	allow, err := New(authFunc(func(context.Context, string, string, string) (bool, error) { return true, nil }), okEngine{}, "index", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err = allow.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	w = httptest.NewRecorder()
	allow.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/metrics", nil))
	if w.Code != http.StatusOK {
		t.Fatalf("authorized /metrics gave %d, want 200", w.Code)
	}
	// ServeHTTP records the scrape itself after the handler returns, so
	// a second authorized scrape must count the first one under its own
	// path label (and no find series, which no request here reached).
	// Without this, dropping /metrics from the histogram — or folding
	// it into another path's tail — passes the authorization checks
	// above while its scrape cost silently vanishes from the figures.
	w = httptest.NewRecorder()
	allow.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/metrics", nil))
	if w.Code != http.StatusOK {
		t.Fatalf("second authorized /metrics gave %d, want 200", w.Code)
	}
	body := w.Body.String()
	if want := "resembl_service_request_duration_seconds_count{path=\"/metrics\",status_class=\"2xx\"} 1\n"; !strings.Contains(body, want) {
		t.Fatalf("second scrape missing %q:\n%s", want, body)
	}
	if strings.Contains(body, `path="/v1/find"`) {
		t.Fatalf("scrape-only body carries a /v1/find series:\n%s", body)
	}
}
