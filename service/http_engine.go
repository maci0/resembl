package service

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"
)

const maxEngineResponseBytes = 8 << 20

// LocalEngine talks to an already provisioned local warm engine. This adapter
// is optional; other runtimes supply Engine without a process or socket.
type LocalEngine struct {
	endpoint string
	// findURL and findBatchURL are endpoint+"/find" and
	// endpoint+"/find-batch" computed once at construction -- the same
	// strings find() concatenated per request. find() takes the
	// precomputed URL so the per-request path does no concatenation.
	// (/find-pinned is dispatched by PinnedSQLiteEngine, which still
	// passes its path literal; the concat there belongs to that file.)
	findURL      string
	findBatchURL string
	client       *http.Client
	// transport is kept so CloseIdleConnections can retire pooled
	// connections when the engine is discarded.
	transport *http.Transport
}

// EngineError is a non-200 answer from the warm engine. Status is its HTTP
// status and Message its JSON error envelope text, so Service can relay a
// client-caused rejection (400/409/...) instead of masking every rejection
// as 503 "engine unavailable".
type EngineError struct {
	Status  int
	Message string
}

func (e *EngineError) Error() string {
	if e.Message != "" {
		return fmt.Sprintf("engine rejected request: %s", e.Message)
	}
	return fmt.Sprintf("engine rejected request: status %d", e.Status)
}

// NewLocalEngineWithTimeout is NewLocalEngine with a caller-chosen
// per-request timeout.  The default (30s) matches the shipped
// resembl-service timeout; callers that already bound the request with a
// shorter context deadline (Service) should construct with that deadline
// so the client never outlives the handler that owns the custody claim.
func NewLocalEngineWithTimeout(endpoint string, timeout time.Duration) (*LocalEngine, error) {
	if timeout <= 0 {
		timeout = 30 * time.Second
	}
	return newLocalEngine(endpoint, timeout)
}

func NewLocalEngine(endpoint string) (*LocalEngine, error) {
	return newLocalEngine(endpoint, 30*time.Second)
}

func newLocalEngine(endpoint string, timeout time.Duration) (*LocalEngine, error) {
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "http" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Path != "" && u.Path != "/") {
		return nil, errors.New("invalid engine endpoint")
	}
	ip := net.ParseIP(u.Hostname())
	// ASCII-only fold: "LOCALHOST" is the same name, but a Unicode spelling
	// that folds into ASCII (long s) must not pass as the loopback name
	// — the same rule the Python side applies to its host comparisons.
	if !isASCII(u.Hostname()) || (u.Hostname() != "localhost" && !strings.EqualFold(u.Hostname(), "localhost")) {
		if ip == nil || !ip.IsLoopback() {
			return nil, errors.New("engine must be loopback")
		}
	}
	// Bound idle connections separately from the in-flight request timeout.
	transport := &http.Transport{
		MaxIdleConns:        16,
		MaxIdleConnsPerHost: 8,
		IdleConnTimeout:     30 * time.Second,
	}
	base := strings.TrimRight(u.String(), "/")
	return &LocalEngine{
		endpoint:     base,
		findURL:      base + "/find",
		findBatchURL: base + "/find-batch",
		client:       &http.Client{Timeout: timeout, Transport: transport, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }},
		transport:    transport,
	}, nil
}

// CloseIdleConnections retires pooled connections held by this engine.
// Callers that discard an engine (shutdown, tests) should call it so the
// underlying sockets are released instead of held until the transport is
// collected.
func (e *LocalEngine) CloseIdleConnections() {
	if e.transport != nil {
		e.transport.CloseIdleConnections()
	}
}
func (e *LocalEngine) Find(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	return e.post(ctx, e.findURL, body)
}
func (e *LocalEngine) FindBatch(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	return e.post(ctx, e.findBatchURL, body)
}

// find posts body to endpoint+path. PinnedSQLiteEngine (outside this
// file) dispatches /find-pinned through it; that path still pays the
// one concatenation Find/FindBatch now skip via their precomputed URLs.
func (e *LocalEngine) find(ctx context.Context, path string, body json.RawMessage) (json.RawMessage, error) {
	return e.post(ctx, e.endpoint+path, body)
}

// post posts body to url, a precomputed endpoint+path string (see
// LocalEngine) or one assembled by find.
func (e *LocalEngine) post(ctx context.Context, url string, body json.RawMessage) (json.RawMessage, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	// Forward the caller's correlation id so the engine's logs, metrics
	// and response name the same request the service logged: without it
	// the engine mints a fresh id and the trail breaks at this hop.
	if id := requestIDFromContext(ctx); id != "" {
		req.Header.Set("X-Request-Id", id)
	}
	resp, err := e.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	// Drain to EOF on every path (bounded): an unread body keeps the
	// transport from reusing the connection, and the success path below
	// already caps its read — without this, every engine reply leaks a
	// pooled connection until the idle timeout. This single drain is
	// the only one: the oversized-success branch below used to read a
	// second bounded chunk explicitly and then this deferred drain
	// read another, discarding up to 2 MiB of an already-rejected
	// body per oversized reply for the same reuse verdict.
	defer func() { _, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 1<<20)) }()
	if resp.StatusCode != http.StatusOK {
		// Consume the error body (discarding it) so the connection is
		// reusable. Surface its detail: callers and operators relay
		// this error, and a generic message hides bad-request reasons
		// the engine already sent.
		data, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20+1))
		if err != nil {
			return nil, err
		}
		if len(data) > 1<<20 {
			return nil, errors.New("invalid engine response")
		}
		var detail string
		var probe struct {
			Error string `json:"error"`
		}
		if json.Unmarshal(data, &probe) == nil && probe.Error != "" {
			detail = probe.Error
		} else if len(data) > 0 {
			detail = strings.TrimSpace(string(data))
		}
		if detail != "" {
			return nil, &EngineError{Status: resp.StatusCode, Message: detail}
		}
		return nil, &EngineError{Status: resp.StatusCode, Message: resp.Status}
	}
	// Read up to one byte past the cap so an oversized body is detected
	// without allocating unboundedly; the deferred drain above then
	// discards the remainder so the connection can be reused (exactly
	// one bounded discard, not two).
	data, err := io.ReadAll(io.LimitReader(resp.Body, maxEngineResponseBytes+1))
	if err == nil && len(data) > maxEngineResponseBytes {
		err = errors.New("invalid engine response")
	}
	if err != nil {
		return nil, err
	}
	return data, nil
}
