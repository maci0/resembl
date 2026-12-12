package service

import (
	"bytes"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"sync"
	"time"
)

// PinnedSQLiteEngine requires the backend's query-bound SQLite snapshot check.
// Artifact authenticity is a separate deployment-owner responsibility.
type PinnedSQLiteEngine struct {
	local                       *LocalEngine
	index, artifact, generation string
	// findPinnedURL is endpoint+"/find-pinned", computed once at
	// construction: findPinned dispatched up to 1000 queries per batch
	// (FindBatch), each concatenating the same two strings per query.
	findPinnedURL string
	// indexJSON, artifactJSON and generationJSON are the JSON encodings of
	// the three pins, marshalled once at construction: Find used to
	// re-marshal the same three constants on every query. They are
	// json.RawMessage aliases (marshalled strings), so a map entry built
	// from them marshals byte-identically to a fresh json.Marshal.
	indexJSON, artifactJSON, generationJSON json.RawMessage
}

// The JSON encodings of FindBatch's three per-query rejection reasons,
// marshalled once at init. Each is a quoted JSON string -- exactly what
// json.Marshal(reason) produced per rejected query in the old
// TrimPrefix/switch/marshal form -- so an error entry built from one
// marshals byte-identically (map keys are sorted by encoding/json).
var (
	batchQueryStringErrorJSON = json.RawMessage(`"query must be a string"`)
	batchQueryEmptyErrorJSON  = json.RawMessage(`"query must not be empty"`)
	batchQueryUTF8ErrorJSON   = json.RawMessage(`"query input is not valid UTF-8"`)
)

// Error values for the pinned engine's fixed rejection reasons,
// allocated once: findPinned and the FindBatch join loop return one
// of these per rejected query (up to 1000 per batch), so a fresh
// errors.New per rejection paid an allocation per item for a constant
// message. The values are immutable and callers only read them, so
// sharing one value changes no output.
var (
	errInvalidIndexDigest    = errors.New("invalid index digest")
	errInvalidRuntimePin     = errors.New("invalid runtime pin")
	errInvalidSnapshotProof  = errors.New("invalid snapshot proof")
	errInvalidBatchResult    = errors.New("invalid batch result")
	errInvalidRequest        = errors.New("invalid request")
	errInvalidEngineResponse = errors.New("invalid engine response")
)

func NewPinnedSQLiteEngine(endpoint, index, artifact, generation string) (*PinnedSQLiteEngine, error) {
	return NewPinnedSQLiteEngineWithTimeout(endpoint, index, artifact, generation, 30*time.Second)
}

// NewPinnedSQLiteEngineWithTimeout is NewPinnedSQLiteEngine with a
// caller-chosen engine timeout (see NewLocalEngineWithTimeout).
func NewPinnedSQLiteEngineWithTimeout(endpoint, index, artifact, generation string, timeout time.Duration) (*PinnedSQLiteEngine, error) {
	raw, err := hex.DecodeString(index)
	if err != nil || len(raw) != 32 || hex.EncodeToString(raw) != index {
		return nil, errInvalidIndexDigest
	}
	a, err := hex.DecodeString(artifact)
	if err != nil || len(a) != 32 || hex.EncodeToString(a) != artifact || generation == "" {
		return nil, errInvalidRuntimePin
	}
	local, err := NewLocalEngineWithTimeout(endpoint, timeout)
	if err != nil {
		return nil, err
	}
	// Strings always marshal; the errors are checked anyway so a future
	// change that accepts a non-string pin fails here, not per query.
	indexJSON, err := json.Marshal(index)
	if err != nil {
		return nil, err
	}
	artifactJSON, err := json.Marshal(artifact)
	if err != nil {
		return nil, err
	}
	generationJSON, err := json.Marshal(generation)
	if err != nil {
		return nil, err
	}
	return &PinnedSQLiteEngine{
		local: local, index: index, artifact: artifact, generation: generation,
		findPinnedURL: local.endpoint + "/find-pinned",
		indexJSON:     indexJSON, artifactJSON: artifactJSON, generationJSON: generationJSON,
	}, nil
}

// CloseIdleConnections retires pooled engine connections.  The local
// engine's transport is bounded, but a process that discards the pinned
// engine (shutdown, tests) must still release its idle sockets.
func (e *PinnedSQLiteEngine) CloseIdleConnections() {
	if e.local != nil {
		e.local.CloseIdleConnections()
	}
}

func (e *PinnedSQLiteEngine) Find(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	return e.findPinnedBody(ctx, body)
}

// findPinned is Find against an already-decoded request map, so FindBatch
// can reuse its param map across entries instead of decoding a
// re-marshalled single per query. It writes the three proof fields into
// request (overwriting any caller-supplied values, as Find always did),
// marshals, dispatches and checks the snapshot proof. On success it also
// returns the decoded inner result when resultOut is non-nil, so the
// batch fan-out need not re-unmarshal the marshalled result just to append
// the query field; see FindBatch. The raw result bytes are identical to
// Find's either way.
func (e *PinnedSQLiteEngine) findPinned(ctx context.Context, request map[string]json.RawMessage, resultOut *map[string]json.RawMessage) (json.RawMessage, error) {
	request["index_sha256"] = e.indexJSON
	request["artifact_sha256"] = e.artifactJSON
	request["generation"] = e.generationJSON
	payload, err := json.Marshal(request)
	if err != nil {
		return nil, err
	}
	// local.post takes the precomputed URL: no per-query concatenation.
	raw, err := e.local.post(ctx, e.findPinnedURL, payload)
	if err != nil {
		return nil, err
	}
	var response struct {
		Index      string          `json:"index_sha256"`
		Artifact   string          `json:"artifact_sha256"`
		Generation string          `json:"generation"`
		Result     json.RawMessage `json:"result"`
	}
	// Unmarshalling into json.RawMessage only copies the result bytes; it
	// already guarantees they are one valid JSON value (a truncated or
	// malformed result fails the unmarshal), and the outer unmarshal
	// guarantees the whole envelope is valid, so no second json.Valid
	// pass over the result is needed.
	if json.Unmarshal(raw, &response) != nil || response.Index != e.index || response.Artifact != e.artifact || response.Generation != e.generation {
		return nil, errInvalidSnapshotProof
	}
	if resultOut != nil {
		var entry map[string]json.RawMessage
		if json.Unmarshal(response.Result, &entry) != nil || entry == nil {
			return nil, errInvalidBatchResult
		}
		*resultOut = entry
	}
	return response.Result, nil
}

// findPinnedBody is Find's decode-then-dispatch for a raw body. It exists
// so the single-query path keeps decoding exactly the bytes it was given
// (so malformed input still errors as "invalid request" there) while the
// batch path decodes once and threads the map through findPinned.
func (e *PinnedSQLiteEngine) findPinnedBody(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	var request map[string]json.RawMessage
	if json.Unmarshal(body, &request) != nil || request == nil {
		return nil, errInvalidRequest
	}
	return e.findPinned(ctx, request, nil)
}

// FindBatch implements BatchEngine by fanning each query through
// /find-pinned, preserving the snapshot proof for every result.
// shortcut: no valid query means no batch-parameter check; use a pinned validation endpoint when available.

// maxBatchQueries bounds one /find-batch request. It mirrors the Python
// engine's MAX_BATCH_QUERIES (resembl/server.py) and the Go service
// boundary's literal cap (service.go): the three copies must stay equal,
// or a batch the boundary admitted would fan out here (or the reverse).
const maxBatchQueries = 1000

// maxBatchFanOut bounds concurrent /find-pinned dispatches per batch:
// the backend's handler bound and DB pool admit far more, and the Go
// transport pools 8 idle connections per host, so a wider fan-out
// queues against the pool instead of widening the pipe.
const maxBatchFanOut = 16

func (e *PinnedSQLiteEngine) FindBatch(ctx context.Context, body json.RawMessage) (json.RawMessage, error) {
	var request map[string]json.RawMessage
	if json.Unmarshal(body, &request) != nil || request == nil {
		return nil, errInvalidRequest
	}
	raw, ok := request["queries"]
	if !ok {
		return nil, errInvalidRequest
	}
	var queries []json.RawMessage
	if json.Unmarshal(raw, &queries) != nil || queries == nil || len(queries) > maxBatchQueries {
		return nil, errInvalidRequest
	}
	// Carry the find parameters (top_n, threshold, normalize, ...) into
	// every fanned-out single: a batch that names them must not silently
	// search with the engine defaults instead. The marshalled bytes of
	// each single are identical either way (a map's JSON encoding is
	// key-sorted).
	baseParams := make(map[string]json.RawMessage, len(request))
	for key, value := range request {
		if key != "queries" {
			baseParams[key] = value
		}
	}
	// fanOut runs one query against a per-query copy of baseParams
	// (findPinned writes query/proof fields into the map it marshals)
	// and returns the marshalled entry, or a fatal error. The three
	// per-query rejections the Python engine raises (only these were
	// downgraded to per-entry errors; every other 400 fails the batch)
	// arrive prefixed ("bad request: ...", as service.go writes them),
	// so match the full message and carry each reason's JSON encoding
	// pre-marshalled. encoding/json marshals string keys in sorted
	// order, so {"error": ..., "query": ...} is byte-identical either way.
	fanOut := func(q json.RawMessage) (json.RawMessage, error) {
		params := make(map[string]json.RawMessage, len(baseParams)+4)
		for key, value := range baseParams {
			params[key] = value
		}
		params["query"] = q
		var entry map[string]json.RawMessage
		_, err := e.findPinned(ctx, params, &entry)
		if err != nil {
			var rejection *EngineError
			if !errors.As(err, &rejection) || rejection.Status != http.StatusBadRequest {
				return nil, err
			}
			switch rejection.Message {
			case "bad request: query must be a string":
				entry = map[string]json.RawMessage{"error": batchQueryStringErrorJSON}
			case "bad request: query must not be empty":
				entry = map[string]json.RawMessage{"error": batchQueryEmptyErrorJSON}
			case "bad request: query input is not valid UTF-8":
				entry = map[string]json.RawMessage{"error": batchQueryUTF8ErrorJSON}
			default:
				return nil, err
			}
		}
		if entry == nil {
			entry = map[string]json.RawMessage{}
		}
		entry["query"] = q
		return json.Marshal(entry)
	}
	// Dispatch queries in waves of at most maxBatchFanOut concurrent
	// calls: each is an independent loopback round trip to a threaded
	// backend, and serial dispatch charged a full round trip per query
	// (1000 per max batch). Waves -- not a worker pool over the whole
	// batch -- keep retained results bounded by one wave's entries plus
	// the partially assembled envelope, and stop dispatching after the
	// first wave holding a fatal error (the first such error in query
	// order, as the serial loop returned). Each wave joins the envelope
	// strictly in query order before the next wave dispatches, under
	// the same cap accounting the serial loop used: the envelope is
	// `{"results":[` + entries joined by "," + `]}`, charge the
	// separator before writing (never past the cap), and compare
	// against the remaining headroom instead of summing
	// buf.Len()+sep+len(entry)+2 (a backend result already capped at
	// maxEngineResponseBytes makes the sum rely on int never
	// overflowing). buf.Len() itself never exceeds cap-2 after an
	// entry (checked per entry), so the remaining headroom is at
	// worst -1 (buf.Len() == cap-2 with a separator due): every
	// entry length is >= 0, so the comparison still fails closed.
	var buf bytes.Buffer
	// Reserve the envelope headroom once: a max batch joins up to
	// maxBatchQueries entries under the envelope cap, and an unreserved
	// buffer re-copied its backing array on every doubling (amortized
	// O(envelope) copies of the joined bytes).  The cap is already
	// charged per entry below, so reserving it up front changes no
	// accepted length -- only the allocation pattern.  A small batch
	// reserves len(head) only; the growth beyond that still pays the
	// usual doublings, bounded by the same per-entry cap check.
	buf.Grow(min(maxEngineResponseBytes, len(`{"results":[`)+len(queries)))
	buf.WriteString(`{"results":[`)
	// Hoist the cap minus the closing `]}` (2 bytes, loop-invariant)
	// out of the per-entry join loop: the comparison below is
	// verbatim ``len(entry) > maxEngineResponseBytes-sep-2-buf.Len()``
	// with the constant folded once, so the fail-closed verdict is
	// unchanged for every entry length and buffer fill.
	entryCap := maxEngineResponseBytes - len(`]}`)
	// wave/errs are sized once at the fan-out cap and reused across
	// waves: a 1000-query batch is 63 waves, and re-allocating both
	// slices per wave paid two allocations per wave for buffers whose
	// length the loop immediately overwrites. Only the first
	// end-start slots are live in a short final wave; the joined
	// entries are copied into buf before the next wave overwrites
	// them, so reuse cannot leak a stale entry into the envelope.
	wave := make([]json.RawMessage, maxBatchFanOut)
	errs := make([]error, maxBatchFanOut)
	for start := 0; start < len(queries); start += maxBatchFanOut {
		end := min(start+maxBatchFanOut, len(queries))
		var wg sync.WaitGroup
		for i := start; i < end; i++ {
			wg.Add(1)
			go func(i int) {
				defer wg.Done()
				wave[i-start], errs[i-start] = fanOut(queries[i])
			}(i)
		}
		wg.Wait()
		for slot := 0; slot < end-start; slot++ {
			if err := errs[slot]; err != nil {
				return nil, err
			}
		}
		for i := start; i < end; i++ {
			entryBytes := wave[i-start]
			sep := 0
			if i > 0 {
				sep = 1
			}
			if len(entryBytes) > entryCap-sep-buf.Len() {
				return nil, errInvalidEngineResponse
			}
			if sep == 1 {
				buf.WriteByte(',')
			}
			buf.Write(entryBytes)
		}
	}
	buf.WriteString(`]}`)
	if buf.Len() > maxEngineResponseBytes {
		return nil, errInvalidEngineResponse
	}
	return buf.Bytes(), nil
}
