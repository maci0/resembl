# Go query service (experimental)

This package is an experimental, portable HTTP front for one preconfigured resembl index. It does not replace the embedded Python API, the CLI or local `resembl serve`. It is not a deployable public service: an application must provide an `Authorizer` that authenticates the caller and checks the exact configured resource and `query` verb against current native authority. Construction fails without an authority. No Casdoor authorization-review endpoint is assumed to exist.

## Endpoints

`POST /v1/find` accepts the existing UTF-8 `/find` JSON body (maximum 8 MiB), requires a nonempty query, and forwards it through the `Engine` port after authorization. `POST /v1/find-batch` forwards a batch with the existing engine batch semantics. `GET /healthz` reports local process liveness and performs no dependency I/O.

Concurrency and request timeout are set at construction. An unavailable authority or engine fails closed. Engine results must be valid UTF-8 JSON. Treat them as sensitive corpus data; responses are not cacheable.

The service does not yet expose index mutation, durable jobs, real Casdoor integration or version/index attestation. Those need an owner-backed protocol, native authorization and compatibility qualification before a public rollout. The existing Python interfaces are unchanged.

## Engine

`NewLocalEngine` is an optional adapter to a separately started `resembl serve` on loopback. The host must isolate that unauthenticated backend, pin and verify its engine version, configuration and index identity, and provision its resource limits. The adapter refuses redirects and bounds response size. A truncated or oversized error body is a transport failure, not a completed rejection.

The portable handler itself does not start processes and can use a different qualified backend on VM, container, Kubernetes or serverless environments.

## Custody

A caller timeout does not prove that the Python engine stopped computing, so the service tracks each query in a slot. A definite completed response releases the in-process slot, even when the caller cancels during delivery.

The VM/container command requires a private, pre-created, persistent custody directory (`-custody`); startup fails without it. The command atomically reserves a slot there before dispatch, and leaves it occupied after an uncertain backend outcome, including across a process restart. Definite refusals release their slot: fully received validation rejections (400 and 413) and the index identity mismatch of `/find-pinned` (409), which the engine answers before running a query. All other engine errors keep the slot occupied.

All replicas that share an engine must share the same persistent directory and capacity setting. This single-host filesystem adapter is not a distributed or serverless custody owner. It does not verify that an execution physically stopped, and it does not release orphaned claims. Before repairing a slot, a qualified operator must establish that the exact engine execution stopped. Do not use it as a durable cancellable job or for mutations.

An error while opening, syncing or closing the custody directory prevents dispatch and leaves the failed claim occupied for operator repair. Release errors also surface as failures. Windows cannot sync directory handles, so directory sync is best effort there; open and close errors still propagate. On other platforms the durability guarantee requires a successful directory sync.

## Authorization

`cmd/resembl-service` and its container entry point deny every query by default. For a private single-index service, `-token-file` enables an operator-managed bearer credential for the configured resource:

- Generate 32 random bytes and encode them as 64 lowercase hex characters. Put the value in a private regular file that only the service can read.
- The service reads the file once, at startup. Restart it to rotate or revoke the credential.
- In the `Authorization` header, the Bearer scheme is ASCII case-insensitive. The credential bytes must match exactly, with one separating space and no trimming.
- Every holder can query that index. The credential is not a native tenant identity, per-user authorization, or an audit trail.
- Use a trusted authenticated TLS proxy and network controls when clients cross a host boundary. Never pass the secret in command-line arguments.

The local engine and its index must be provisioned separately.

Logged authority, custody, engine and response-write errors pass through the same control-character filter as request paths. Backend error text cannot add a log record through CR/LF or issue ASCII terminal controls.

## Pinned queries

The experimental `PinnedSQLiteEngine` calls `/find-pinned` on a compatible warm engine. While holding a SQLite writer fence, that endpoint takes a canonical SHA-256 over the actual SQLite snippet, LSH and metadata rows, checks the supplied digest, and runs the query under the same fence. It rejects a stale index and does not rebuild it under the proof. It limits the identity scan to one million rows and 64 MiB of encoded data, and does not support non-SQLite databases.

A batch request becomes one pinned call per query. The batch response is `{"results": [...]}` with each input `query` preserved. Query validation errors stay on that entry; transport and snapshot-proof failures abort the batch. The assembled batch response shares the local adapter's 8 MiB success cap, including query fields and JSON overhead; exceeding it fails with a generic engine response error.

When a batch is empty or all its entries are invalid queries, the pinned adapter executes no query and does not validate batch-wide parameters. It returns an empty `results` list or per-entry errors, while the Python batch endpoint also rejects invalid batch-wide parameters. Those responses contain no corpus data.

The pinned protocol also requires a trusted runtime-manifest digest and the warm process generation from `/runtime-generation`. Before and after the query, the backend checks its executable and every currently loaded module file against the owner-provided manifest. The VM command requires all three pins and still denies all queries by default.

This is file integrity under an immutable, trusted supervisor and filesystem, not remote or hardware attestation. The owner must qualify manifest construction before startup, dependencies loaded later, native libraries and binary identity. It does not qualify the service for production.

## `resembl-service` flags

`resembl-service -h` prints the same list. `-resource`, `-index-sha256`, `-artifact-sha256`, `-generation` and `-custody` are required; the process exits at startup when one is missing or invalid.

| Flag | Default | Meaning |
| ---- | ------- | ------- |
| `-listen` | `127.0.0.1:8080` | Listen address. |
| `-engine` | `http://127.0.0.1:8081` | Loopback `resembl serve` URL. |
| `-resource` | none | Server-owned name of the index; the credential is scoped to it. |
| `-index-sha256` | none | Expected SQLite index digest (64 lowercase hex). |
| `-artifact-sha256` | none | Digest of the runtime manifest the engine reads from `RESEMBL_RUNTIME_MANIFEST` (64 lowercase hex). |
| `-generation` | none | Value from the engine's `GET /runtime-generation`; a restarted engine has a new one. |
| `-custody` | none | Private (mode 0700 or stricter), pre-created, persistent directory. |
| `-token-file` | none | Bearer credential file; without it every query is refused. |
| `-concurrency` | `4` | Concurrent queries and custody slots, 1 to 64. |
| `-timeout` | `30s` | Per-request timeout. |

`/v1/find-batch` sends each query through the pinned `/find-pinned` path (one upstream call per query, preserving the snapshot proof per result). It answers `501` only when the configured engine is not a `BatchEngine`.

## Build mode and metrics

`resembl-service -version` (or `--version`) prints one line naming the toolchain and build mode, and exits 0 without custody or engine checks. The same line is logged at startup (the Lambda bootstrap logs it too), so a timing or profile taken from another build is visibly not from the shipped mode. The build mode is one of:

- `optimized`: the shipped mode.
- The recorded reason it is not, followed by "not the shipped mode; timings are not comparable": `unoptimized` for `-gcflags` `-N`/`-l`/`-B` in any spelling the compiler accepts, valued or not (`-l=1`, `-l=-1`, `-N=true`), for any package pattern; `race`/`-asan`/`-msan`/`-cover` instrumentation; or an instruction-set level above the shipped default `GOAMD64=v1`/`GOARM64=v8.0`.
- `unknown mode`: the binary records no build settings.

The `/metrics` latency histogram is labeled by path and `status_class` (`2xx`/`4xx`/`5xx`). Read a percentile within one class, since a pooled tail moves with the error share even when successful requests are unchanged.

The exposition also carries `resembl_service_build_shipped`: 1 only when that process records as the shipped mode above, 0 for a race, coverage, `-asan`/`-msan` or unoptimized build. A latency scrape is comparable only when it reads 1, since the histogram is timed in whatever mode the binary was linked in.

## Tests

Run the checks with `make service-check` from the repository root (needs Go 1.27 or newer). It saves the `go test -json` event stream (every test's pass/fail/skip with elapsed time) to `build/junit-go.json`. The Go service workflow uploads that file with `if: always()`, like the Python junit timings, so a failed or cancelled run still leaves per-test times to read.

`go test -race -v ./...` in this directory also works. The verbose output names every test's verdict and time, so a test that an environment gate skipped stays visible in the log.

To exercise the real local engine, start a disposable `resembl serve`, set `RESEMBL_TEST_ENGINE_URL` to its loopback URL and run `go test -run TestActualWarmEngine`. Without a live engine configured, `service-check` skips both real-engine tests by design. The runtime-attestation suite (`tests/test_runtime_attestation.py`) is the run that proves them: it runs both against its own warm engine and fails unless each reports exactly one `--- PASS` and no `--- SKIP`.

Every Go recipe (`service-check`, `service-bench`, `service-test-one`, `service-fuzz`) first reads the effective settings back through `go env`, and refuses a non-empty `GOEXPERIMENT` or a `GOFIPS140` other than `off`. An empty `GOEXPERIMENT=` prefix does not override a GOENV-file value (`go env -w GOEXPERIMENT=simd`), so without the read-back the edit loop and fuzzer would pass on different codegen while naming the shipped pin. Clear it with `go env -u GOEXPERIMENT` / `go env -u GOFIPS140`.

## Benchmarks

Time the benchmarks (`perf_bench_test.go`) only through `make service-bench BENCH=<name>` from the repository root (e.g. `BENCH=BenchmarkServeFind`, `BENCHTIME=10x` for a quick pass). It runs the one named benchmark in the shipped mode, with `-v`, so the bench log naming the mode prints beside the figure. It refuses these before any figure prints:

- `-race`/`-cover`/unoptimized `-gcflags` spellings (either dash count, go-test or `-test.*` form). The `-d` allow-list `-d=astdump`/`-c=<n>` and a clean `-ldflags=-linkmode=internal` stay allowed.
- `-asmflags`, `-compiler` and `-pgo`.
- `-toolexec` (a wrapper can inject flags buildinfo never records) and `-exec` (a wrapper runs in place of the test binary and could forge its log line and figure).
- `-ldflags` naming an external link, a second bench pattern, `-tags`, and a `-buildmode`.
- A wider `GOAMD64`/`GOARM64` or any `GOEXPERIMENT` in `GO_TEST_ARGS` or the environment.
- A flag-like `BENCHTIME`, and a `BENCH` matching no benchmark.

The timed invocation also pins the shipped levels, so a level set in the GOENV file is overridden to the shipped one. An empty prefix does not override a GOENV-file experiment, so the recipe refuses it from the effective value. After the run, the recipe also refuses a build with no recorded settings or with `CGO_ENABLED=1`, and any run whose bench log does not name `optimized (shipped mode`.

A bare `go test -bench` inherits the caller's mode, so its `ns/op` is not comparable even though the bench log names the mode. `make service-test-one` refuses a `Benchmark*` name and any timing flag in `GO_TEST_ARGS` (either spelling), since `-run` never executes a benchmark.

## Container image

Build from the repository root. The Dockerfile's COPY paths are relative
to it, so passing `service/` as the build context fails:

```sh
docker build --platform linux/amd64 -f service/Dockerfile --build-arg SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" --build-arg VERSION=<tag> .
# For arm64 (e.g. Apple Silicon, Raspberry Pi):
docker build --platform linux/arm64 -f service/Dockerfile --build-arg SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" --build-arg VERSION=<tag> .
```

The build also passes the HEAD commit time as `SOURCE_DATE_EPOCH`,
the same clock CI pins in `service.yml`, instead of the Dockerfile's
1970 default. The build pins `GOARCH` to the target architecture (`TARGETARCH`), so
the `--platform` selects the binary architecture correctly; omitting
`--platform` builds for the builder's native architecture.

The image runs non-root (`USER 65532:65532`) and exposes `8080`. Its
`scratch` runtime has no shell or HTTP client, so it sets `HEALTHCHECK NONE`:
probe `GET /healthz` (HTTP 204, no dependency I/O) from your orchestrator
instead.

The binary defaults to `127.0.0.1:8080`, which inside a container is the
container's own loopback and unreachable from outside. Pass
`-listen 0.0.0.0:8080` to serve on the published port, and keep a trusted
authenticated TLS proxy and network controls in front of a non-loopback
listen address.

`-custody` and `-token-file` must be host paths that the operator pre-creates
and mounts into the container (mode `0700` or stricter on the custody
directory, readable only by the service for the token file). The image carries
neither, and startup fails without `-custody`.

The `-engine` URL stays loopback relative to the container, so the
`resembl serve` backend must run in the same container or an adjacent one
sharing a network namespace.

On SIGINT or SIGTERM the VM/container command waits up to 30 seconds for active requests to finish before it exits. A request still running after that keeps its durable custody claim.
