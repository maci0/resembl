// Command resembl-service serves one pinned Resembl index over HTTP.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"log"
	"math"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"time"

	service "github.com/maci0/resembl/service"
	"github.com/maci0/resembl/service/internal/buildinfo"
)

func main() {
	server, engine, err := newServer(os.Args[1:])
	if err != nil {
		log.Fatal(err)
	}
	// SIGTERM (systemd, Docker stop, k8s) must drain in-flight queries
	// instead of killing the process mid-request: ListenAndServe returns
	// http.ErrServerClosed on Shutdown, and in-flight custody slots and
	// engine calls complete rather than being orphaned.
	// Portability note: syscall.SIGINT/syscall.SIGTERM are not defined
	// on every GOOS the project claims to support (notably Windows,
	// where only SIGINT/os.Interrupt via Ctrl+C is available and SIGTERM
	// does not exist as a deliverable signal). The sibling files
	// shutdown_unix.go / shutdown_windows.go supply shutdownSIGTERM
	// under build constraints, falling back to os.Interrupt when the
	// platform has no SIGTERM; NotifyContext then works unchanged.
	log.Print(buildinfo.String())
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, shutdownSIGTERM)
	defer stop()
	shutdownDone := make(chan struct{})
	go func() {
		defer close(shutdownDone)
		<-ctx.Done()
		// Restore the default signal disposition: NotifyContext would
		// otherwise swallow a second SIGINT/SIGTERM for the whole drain,
		// leaving the operator no way to force-quit short of SIGKILL.
		// stop is idempotent, so the deferred stop in main stays safe.
		stop()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), shutdownDrainTimeout(server))
		defer cancel()
		if err := server.Shutdown(shutdownCtx); err != nil {
			log.Printf("shutdown error: %v", err)
		}
		// Retire the engine's pooled connections once in-flight queries
		// have drained: the transport would otherwise hold its idle
		// sockets until the process exits, and a caller that builds
		// and discards servers in-process accumulates them.
		engine.CloseIdleConnections()
	}()
	if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		// Join the shutdown goroutine before retiring connections or
		// exiting: a signal racing this listen failure leaves it
		// blocked in Shutdown (or about to call CloseIdleConnections),
		// and log.Fatal's os.Exit would orphan it mid-drain. Stop
		// first so a signal landing after this failure cannot start
		// a drain nobody is left to join. Close the server before
		// joining: a failure after serving started can leave an
		// in-flight handler behind, and Shutdown alone would wait
		// out the whole drain timeout (the operator's -timeout,
		// floored at 30s) with that handler blocked -- the join
		// would hang instead of reaching the fatal log. Close
		// retires those connections at once, so Shutdown returns
		// and the join completes; the failure path exits anyway,
		// so no drain is lost by closing here.
		stop()
		_ = server.Close()
		<-shutdownDone
		engine.CloseIdleConnections()
		log.Fatal(err)
	}
	// ListenAndServe returns when the listener closes, before handlers drain.
	<-shutdownDone
	engine.CloseIdleConnections()
}

// newServer parses the flags and builds the server without starting it.
// It also returns the pinned engine so the caller can retire its pooled
// connections on shutdown; on any construction failure after the engine
// is built, the engine is retired before the error is returned.
func newServer(args []string) (*http.Server, *service.PinnedSQLiteEngine, error) {
	// -version names the build mode a timing/profile from this binary
	// was taken in, before any flag or custody validation can exit.
	// The bool flag is registered before Parse instead of a raw len==1
	// check, so `-version=true`, `-version=false` and `--version x`
	// follow the standard flag grammar instead of dying as an
	// undefined flag or printing after unknown-flag usage. Only the
	// true form exits; a false form continues into normal validation.
	// Judge a leading -version token on its own first: a true
	// probe verdict names the mode and exits before any following
	// flag or custody validation can kill the process, so
	// `-version=true -listen ...` still names its mode. A false
	// verdict falls through to the real flag set below, which is
	// re-parsed from the start so the remaining flags validate as
	// usual instead of dying as undefined on the probe alone.
	versionProbe := flag.NewFlagSet("resembl-service-version", flag.ContinueOnError)
	versionProbe.SetOutput(os.Stderr)
	leadingVersion := false
	versionProbe.BoolVar(&leadingVersion, "version", false, "name the build mode and exit")
	if len(args) > 0 && (args[0] == "-version" || args[0] == "--version" ||
		strings.HasPrefix(args[0], "-version=") || strings.HasPrefix(args[0], "--version=")) {
		first := args[0]
		if first == "-version" || first == "--version" {
			leadingVersion = true
		} else if err := versionProbe.Parse(args[:1]); err != nil {
			return nil, nil, err
		}
		if leadingVersion {
			fmt.Println(buildinfo.String())
			os.Exit(0)
		}
	}
	flags := flag.NewFlagSet("resembl-service", flag.ContinueOnError)
	// Register -version on the real set too: the probe above only
	// sees a leading token, so `-listen x -version` and
	// `-version=false -listen ...` must parse on the real set.
	version := flags.Bool("version", false, "name the build mode and exit")
	address := flags.String("listen", "127.0.0.1:8080", "listen address")
	engineURL := flags.String("engine", "http://127.0.0.1:8081", "isolated loopback Resembl engine")
	index := flags.String("index-sha256", "", "verified SQLite index snapshot digest")
	artifact := flags.String("artifact-sha256", "", "trusted runtime manifest digest")
	generation := flags.String("generation", "", "verified warm engine generation")
	state := flags.String("custody", "", "private persistent custody directory")
	tokenFile := flags.String("token-file", "", "private file containing an operator-generated 256-bit token")
	resource := flags.String("resource", "", "server-owned index resource name (required)")
	concurrency := flags.Int("concurrency", 4, "concurrent queries and custody slots, 1 to 64")
	timeout := flags.Duration("timeout", 30*time.Second, "per-request timeout")
	if err := flags.Parse(args); err != nil {
		return nil, nil, err
	}
	if *version {
		fmt.Println(buildinfo.String())
		os.Exit(0)
	}
	if *resource == "" {
		return nil, nil, errors.New("-resource is required")
	}
	// Fail closed: without a token the service denies every query, which is
	// safe but useless; on a routable interface it would also expose
	// unauthenticated /healthz. Require a token file for any
	// non-loopback listen address so the operator must make the exposure
	// deliberate.
	// isLoopbackListen parses the address (split host/port, parse IP);
	// compute it once here and reuse the result for the warning below
	// instead of paying that parse a second time on the startup path.
	loopback := isLoopbackListen(*address)
	if *tokenFile == "" && !loopback {
		return nil, nil, fmt.Errorf("-token-file is required when -listen %s is not loopback", *address)
	}
	engine, err := service.NewPinnedSQLiteEngineWithTimeout(*engineURL, *index, *artifact, *generation, *timeout)
	if err != nil {
		return nil, nil, err
	}
	var authority service.Authorizer = service.DenyAll{}
	if *tokenFile != "" {
		authority, err = service.NewTokenAuthority(*tokenFile, *resource)
		if err != nil {
			engine.CloseIdleConnections()
			return nil, nil, err
		}
	}
	handler, err := service.New(authority, engine, *resource, *concurrency, *timeout)
	if err != nil {
		engine.CloseIdleConnections()
		return nil, nil, err
	}
	custody, err := service.NewFileCustody(*state, *concurrency)
	if err != nil {
		engine.CloseIdleConnections()
		return nil, nil, err
	}
	if err = handler.SetCustody(custody); err != nil {
		engine.CloseIdleConnections()
		return nil, nil, err
	}
	if *tokenFile == "" && loopback {
		log.Print("warning: no -token-file configured; all queries will be denied")
	}
	// Saturate instead of wrapping: time.Duration is int64 nanoseconds,
	// so a near-max -timeout (flag parse accepts it) + 5s would wrap
	// negative and silently disable the write deadline.
	writeTimeout := *timeout + 5*time.Second
	if writeTimeout < *timeout {
		writeTimeout = time.Duration(math.MaxInt64)
	}
	// Cap the header-read window at the per-request timeout: with a
	// -timeout below 5s a fixed 5s ReadHeaderTimeout would stretch the
	// header phase past the deadline the operator asked for (http.Server
	// reads headers under ReadHeaderTimeout, not ReadTimeout).  At and
	// above 5s the window stays 5s.  *timeout is positive here --
	// service.New above rejected zero and negative values.
	readHeaderTimeout := 5 * time.Second
	if *timeout < readHeaderTimeout {
		readHeaderTimeout = *timeout
	}
	return &http.Server{
		Addr:              *address,
		Handler:           handler,
		ReadHeaderTimeout: readHeaderTimeout,
		ReadTimeout:       *timeout,
		WriteTimeout:      writeTimeout,
		IdleTimeout:       30 * time.Second,
		MaxHeaderBytes:    16 << 10,
	}, engine, nil
}

// shutdownDrainTimeout bounds the graceful Shutdown in main. The
// floor is the historical fixed 30s; the drain must also cover one
// full per-request timeout (server.ReadTimeout carries the -timeout
// flag verbatim), or a timeout above 30s would cut an in-flight
// query at 30s with most of its handler budget unused -- Shutdown
// returns on the expired drain context and main exits mid-query,
// contradicting the drain-instead-of-kill contract in main. No
// addition is involved, so a near-max ReadTimeout cannot wrap: the
// result is one of the two operands, and context.WithTimeout's
// timer accepts the full duration range.
func shutdownDrainTimeout(server *http.Server) time.Duration {
	if server.ReadTimeout > 30*time.Second {
		return server.ReadTimeout
	}
	return 30 * time.Second
}

// isLoopbackListen reports whether address binds only loopback. An empty
// host or a wildcard binds every interface and is not loopback.
func isLoopbackListen(address string) bool {
	host, _, err := net.SplitHostPort(address)
	if err != nil {
		return false
	}
	host = strings.TrimSpace(host)
	if host == "" || host == "0.0.0.0" || host == "::" || host == "[::]" {
		return false
	}
	if host == "localhost" {
		return true
	}
	ip := net.ParseIP(strings.Trim(host, "[]"))
	if ip == nil {
		return false
	}
	return ip.IsLoopback()
}
