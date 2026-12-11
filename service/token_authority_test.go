package service

import (
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestTokenAuthorityRequiresExactCredentialAndScope(t *testing.T) {
	path := filepath.Join(t.TempDir(), "token")
	token := strings.Repeat("a1", 32)
	if err := os.WriteFile(path, []byte(token+"\n"), 0600); err != nil {
		t.Fatal(err)
	}
	auth, err := NewTokenAuthority(path, "index-A")
	if err != nil {
		t.Fatal(err)
	}
	// Hoisted out of the case table below: the correct credential is
	// loop-invariant, so concatenating it per case re-paid the same
	// allocation for the three cases that use it (as in
	// TestTokenAuthorityProtectsHTTPQueries).
	bearerToken := "Bearer " + token
	for _, tc := range []struct {
		credential, resource, verb string
		want                       bool
	}{
		{bearerToken, "index-A", "query", true},
		{"Bearer " + strings.Repeat("a2", 32), "index-A", "query", false},
		{bearerToken, "index-B", "query", false},
		{bearerToken, "index-A", "write", false},
		{"bearer " + token, "index-A", "query", true},
		{"BEARER " + token, "index-A", "query", true},
		{"bEaReR " + token, "index-A", "query", true},
		{"Basic " + token, "index-A", "query", false},
		{"Bеarer " + token, "index-A", "query", false},
		{"Bearer " + strings.ToUpper(token), "index-A", "query", false},
		{"Bearer  " + token, "index-A", "query", false},
		{"Bearer\t" + token, "index-A", "query", false},
		{" Bearer " + token, "index-A", "query", false},
	} {
		got, err := auth.Allow(context.Background(), tc.credential, tc.resource, tc.verb)
		if err != nil || got != tc.want {
			t.Fatalf("%q/%q: %v %v", tc.resource, tc.verb, got, err)
		}
	}
	if err := os.Chmod(path, 0644); err != nil {
		t.Fatal(err)
	}
	if _, err := NewTokenAuthority(path, "index-A"); err == nil {
		t.Fatal("world-readable credential accepted")
	}
	if err := os.Chmod(path, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte("weak"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := NewTokenAuthority(path, "index-A"); err == nil {
		t.Fatal("weak credential accepted")
	}
}

func TestTokenAuthorityProtectsHTTPQueries(t *testing.T) {
	// Hoisted out of the case loop below: the wrong-token credential
	// and the request body are loop-invariant, so building them per
	// case re-paid the Repeat allocation / body packaging 11 times.
	path := filepath.Join(t.TempDir(), "token")
	token := strings.Repeat("ab", 32)
	wrongToken := "Bearer " + strings.ToUpper(token)
	const queryBody = `{"query":"ret"}`
	if err := os.WriteFile(path, []byte(token), 0600); err != nil {
		t.Fatal(err)
	}
	auth, err := NewTokenAuthority(path, "index-A")
	if err != nil {
		t.Fatal(err)
	}
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { _, _ = w.Write([]byte(`{"matches":[]}`)) }))
	defer backend.Close()
	engine, err := NewLocalEngine(backend.URL)
	if err != nil {
		t.Fatal(err)
	}
	handler, err := New(auth, engine, "index-A", 1, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if err := handler.SetCustody(testCustody{}); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		credential string
		status     int
	}{
		{"", 403},
		{"Bearer " + token, 200},
		{"bearer " + token, 200},
		{"BEARER " + token, 200},
		{"bEaReR " + token, 200},
		{wrongToken, 403},
		{"Basic " + token, 403},
		{"Bеarer " + token, 403},
		{"Bearer  " + token, 403},
		{"Bearer\t" + token, 403},
		{" Bearer " + token, 403},
	} {
		req := httptest.NewRequest("POST", "/v1/find", strings.NewReader(queryBody))
		req.Header.Set("Authorization", tc.credential)
		result := httptest.NewRecorder()
		handler.ServeHTTP(result, req)
		if result.Code != tc.status {
			t.Fatalf("status %d want %d", result.Code, tc.status)
		}
	}
}
