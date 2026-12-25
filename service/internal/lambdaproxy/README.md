# Lambda HTTP API v2 adapter

This adapter translates AWS API Gateway HTTP API v2 events into the existing resembl `http.Handler` and preserves its authorization decision and request context. `cmd/resembl-lambda` builds a Lambda OS-only-runtime bootstrap with the same `DenyAll` authorizer as the local service. It answers liveness checks and refuses queries until an existing owner-backed resource authorization path and engine/index custody are qualified. It does not trust API Gateway identity claims as grants and does not create a Casdoor review API.

Build an artifact without deploying it:

```sh
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT= GOFLAGS=-mod=readonly GOTOOLCHAIN=local go build -trimpath -buildvcs=false -ldflags='-s -w' -o bootstrap ./cmd/resembl-lambda
```

HTTP method names retain their case; only exact `HEAD` suppresses the response body.

The adapter handles HTTP API v2 only; WebSocket, API Gateway REST API v1 and streaming responses are unsupported. An event with a missing or empty HTTP method is rejected with a JSON 400 before handler dispatch. The adapter limits input to 8 MiB and output to 4 MiB before base64 encoding; actual Lambda/API Gateway payload and header limits may be lower.

A separately provisioned loopback engine is required. This bootstrap does not create one, guarantee durable work or prove physical stop after cancellation. Lambda integration and native tenant authorization are not qualified. The bootstrap can be deployed and denies every query by default, but it is not a production deployment and makes no claim of parity with the other platforms.

HEAD responses contain no body and preserve the handler's explicit `Content-Length`, including when it describes content the handler did not write for HEAD. If the handler writes a body without declaring its length, the adapter derives the length before discarding the body.

The tests exercise the actual handler and a locally simulated Lambda Runtime API, including a built bootstrap, denial of a forged query, malformed event handling, binary output and cancellation propagation. No AWS account or paid service is used.
