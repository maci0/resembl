# Thin wrapper over the commands the project already uses.  Every target
# runs a command documented in README.md / CONTRIBUTING.md and the same
# command CI runs, so `make check` reproduces the Python pipeline locally
# (tests.yml's ty/ruff/black/pylint/pytest legs; the Go gate stays
# `make service-check`, the artifact gate `make dist-verify`).  It also
# runs the two file-hygiene checks the commit gate runs and CI does not (see
# `hygiene`), so a green `make check` is a green commit.
#
# `make help` lists the targets.

# Recipes run under the platform's POSIX shell with the usual strict flags,
# so a failing command aborts the target instead of leaving a later command's
# exit code as the verdict.  The Makefile writes no files itself, only checks
# and builds.
#
# Recipes require a POSIX sh on PATH (Git for Windows supplies one). Callers
# can select another shell with make SHELL=/path/to/sh.
#
# `-o pipefail` is not POSIX: dash and busybox `sh` reject the flag outright,
# which would abort every recipe on a system where /bin/sh is dash.  It is
# probed once here and prepended only when the shell accepts it, keeping the
# fail-fast pipeline semantics (`tar | gzip`) on bash while leaving a
# non-pipefail shell running the same commands with `-eu`.
#
# The probe passes the option as a shell argument (`sh -o pipefail -c ...`)
# rather than `set -o pipefail` inside a subshell, because dash reports
# the unknown option to the outer shell and `set` fails silently in the
# inner subshell: on a bash-as-sh system the old probe still printed
# `pipefail`, but dash (and `/bin/sh` here) consumed the failure in a way
# that left `.SHELLFLAGS` without it, so a pipeline failure (`tar | gzip`)
# reported success on the very shells the comment promises to cover.
# Calling the shell with an explicit argv form separates "the mode is
# unsupported" (the shell refuses the invocation and we fall back to
# `-eu`) from "the mode is available" (we prepend it), without letting
# the probe's stderr leak into recipe output.
SHELL := sh
.SHELLFLAGS := -eu -c
PIPEFAIL := $(shell $(SHELL) -o pipefail -c 'exit 0' >/dev/null 2>&1 && echo pipefail)
ifneq ($(PIPEFAIL),)
.SHELLFLAGS := -eu -o pipefail -c
endif

# No target resolves the environment against anything but uv.lock.  The one
# uv call that resolves is `sync`: uv_sync.sh runs `uv sync --locked`, which
# fails when pyproject.toml has drifted from uv.lock instead of rewriting it,
# and retries a failed download (the release-URL atheris wheel is sometimes
# read as GitHub's 501 error page).  Every other target runs `uv run
# --frozen --extra dev` ($(UV_RUN)), which installs from uv.lock without
# resolving and, once `make install` (or a CI sync) has built the
# environment, touches no network: `uv run --locked` re-checked the lock
# against the atheris URLs on every call.  `install`, `check` and the
# release targets depend on `sync`; `uv lock` is the deliberate way to move
# the lockfile forward.
#
# `--extra dev` is on every $(UV_RUN) call, not only the sync that builds
# .venv: a bare `uv run --frozen` from a clean clone (no .venv yet, or
# after a `uv sync` without the extra) creates a runtime-only environment
# and then fails cryptically (`--benchmark-disable` unrecognized, `Failed
# to spawn: black`), because pytest/black/pylint/ty/pre-commit all live
# in the dev extra.  Naming the extra here makes `make test`, `make lint`
# and `make format` work with no prior `make install`, and makes a prior
# runtime-only sync self-heal on the next Makefile invocation instead of
# stranding the contributor until they guess at `uv sync --extra dev`.
UV_SYNC := bash .github/actions/uv-sync/uv_sync.sh
UV_RUN := uv run --frozen --extra dev

# The skip notes `test` and `coverage` print, shared with `check`'s trap: the
# env-gated suites (PostgreSQL/MySQL and DuckDB integration, the Go half of the
# runtime attestation and the Go collection guard, the microbenchmarks, the
# Python 3.15 leg) skip
# themselves inside pytest, so without these lines a green `make test` on a
# machine missing the fixtures reads as covering them. `check`, `test`,
# `test-one`, `bench`, `db-test` and `coverage` all wrap the same lines in a
# `trap ... EXIT` so they print even when the run fails (`set -e` exits before
# a `; status=$$?` tail can run).
# One definition keeps them in sync. `$$status`/`$$_py` are the recipe
# shell's, written `$$` throughout. No single quote appears in the body: it
# is expanded inside the single-quoted trap string, where one would end the
# quoting (the pre-extraction trap spelled them `'\''`, and the version probe
# below needs its `'.'` separator -- hence `chr(46)` for the dot).
SKIP_NOTES = if [ -z "$${RESEMBL_TEST_PG_URL:-}" ]; then \
		echo "note: the PostgreSQL integration tests were skipped (unset RESEMBL_TEST_PG_URL)."; \
		echo "CI runs them; make db-test runs them too (it needs both URLs)."; \
	fi; \
	if [ -z "$${RESEMBL_TEST_MYSQL_URL:-}" ]; then \
		echo "note: the MySQL integration tests were skipped (unset RESEMBL_TEST_MYSQL_URL)."; \
		echo "CI runs them; make db-test runs them too (it needs both URLs)."; \
	fi; \
	if ! command -v go >/dev/null 2>&1; then \
		echo "note: the Go half of tests/test_runtime_attestation.py was skipped"; \
		echo "note: the Go collection guard (tests/test_go_collection_guard.py)"; \
		echo "will fail, not skip (no go on PATH; it refuses a silent skip)."; \
		echo "(no go on PATH). That attestation pair runs nowhere else: the CI"; \
		echo "service job runs go test without a warm engine, so its two"; \
		echo "real-engine tests skip there; only a tests.yml/coverage run with"; \
		echo "Go 1.27+ on PATH proves them. Install Go to run it here."; \
	elif ! go version 2>/dev/null | grep -Eq "go1\.(27|[3-9][0-9]|[0-9]{3})"; then \
		echo "note: the Go half of tests/test_runtime_attestation.py was skipped"; \
		echo "note: the Go collection guard (tests/test_go_collection_guard.py)"; \
		echo "will fail, not skip (go on PATH is older than 1.27; it refuses a"; \
		echo "silent skip)."; \
		echo "(go on PATH is older than 1.27; see service/go.mod). That attestation"; \
		echo "pair runs nowhere else: the CI service job runs go test without a"; \
		echo "warm engine, so its two real-engine tests skip there; only a"; \
		echo "tests.yml/coverage run with Go 1.27+ on PATH proves them."; \
	fi; \
	if ! $(UV_RUN) python -c "import duckdb, duckdb_engine" >/dev/null 2>&1; then \
		echo "note: the DuckDB integration tests will fail, not skip (duckdb /"; \
		echo "duckdb-engine not installed in the dev environment; the suite"; \
		echo "refuses a silent skip). CI installs the dev extra; re-run"; \
		echo "make install (or sync --extra dev) to run them."; \
	fi; \
	echo "note: the microbenchmarks in tests/test_bench.py are disabled in this run"; \
	echo "(--benchmark-disable in pyproject.toml addopts); make bench runs them."; \
	_py=$$( $(UV_RUN) python -c "import sys; print(str(sys.version_info.major) + chr(46) + str(sys.version_info.minor))" 2>/dev/null ) || _py=; \
	if [ "$$_py" = "3.14" ]; then \
		echo "note: this check ran on Python 3.14; CI also runs 3.15.2"; \
		echo "(see .python-version). Re-run via make install to use it."; \
	fi

# Every target that runs through $(UV_RUN) needs uv on PATH. Without this
# preflight a contributor who skipped `make install` (or whose PATH lost uv)
# gets `sh: uv: command not found` from the recipe shell instead of the named
# message `sync` prints, and `make test`/`make lint` read as Makefile bugs.
# Version drift is left to uv itself: required-version already fails the
# first uv call loudly.
UV_CHECK = if ! command -v uv >/dev/null 2>&1; then \
		echo "make $(or $(MAKECMDGOALS),test) needs uv 0.14.0 or newer (see pyproject.toml [tool.uv] required-version)."; \
		echo "Install uv from https://docs.astral.sh/uv/getting-started/installation/ and re-run 'make install'."; \
		exit 1; \
	fi

# The Go targets check for go's presence only.  An older toolchain (the OS
# package manager's 1.22, say) passes that check, and the failure surfaces
# later as go's own refusal of go.mod's `go 1.27` -- or, with
# GOTOOLCHAIN=local, as a tool error far from the cause.  Name the version
# up front, in the same sentence the missing-go message uses.  An
# unparseable `go version` (a test double, a wrapped toolchain) passes
# through: the real command errors then, closer to what it was doing.
GO_CHECK = if ! command -v go >/dev/null 2>&1; then \
		echo "make $(or $(MAKECMDGOALS),service-check) needs Go 1.27+ (go on PATH; see service/go.mod)."; \
		echo "Install Go from https://go.dev/dl/ and re-run 'make service-check'."; \
		exit 1; \
	fi; \
	_game_ver=$$(go version 2>/dev/null | sed -n 's/.*go\([0-9]*\)\.\([0-9]*\).*/\1.\2/p'); \
	case "$$_game_ver" in \
	0.*|1.[0-9]|1.1[0-9]|1.2[0-6]) \
		echo "make $(or $(MAKECMDGOALS),service-check) needs Go 1.27+ (found go $$_game_ver; see service/go.mod)."; \
		echo "Install Go from https://go.dev/dl/ and re-run 'make service-check'."; \
		exit 1 ;; \
	esac

# The shipped instruction-set levels, pinned for every local Go invocation
# the way .github/workflows/service.yml pins them in CI
# (GOAMD64=v1 / GOARM64=v8.0 and an empty GOEXPERIMENT, Go's defaults).
# A contributor shell that exports a wider level (a v3 GOAMD64 from a
# distro Go config, say) or a non-empty GOEXPERIMENT otherwise tests
# and builds wider code than ships: green locally, fault on an older
# CPU in production, and the reverse divergence in CI. Prefix
# on the go command line, not exported: a Makefile export would also
# require the variables to be set for the host's own arch validation in
# recipes that name a GOOS/GOARCH pair, and prefixing keeps the pin
# visible in `make -n` next to GOFLAGS/GOTOOLCHAIN. service-bench both
# pins (here, closing the GOENV-file gap its env-only refusal missed:
# a `go env -w GOAMD64=v3` timed wide code and printed the figure
# before the post-run grep refused it) and refuses a wider exported
# level, because its whole point is that no wider figure is ever
# reported. GOAMD64/GOARM64 prefixes override the GOENV file, but an
# empty GOEXPERIMENT= prefix does not (go1.27.4: GOENV
# GOEXPERIMENT=simd still builds simd under an empty env prefix), so
# service-bench also refuses a non-empty effective GOEXPERIMENT read
# back through `go env` before timing; the gates and edit loop pin.
# The empty GOEXPERIMENT= prefix likewise does not override a GOENV-file
# GOFIPS140 (and pins no GOFIPS140): the same effective-value read-back
# refuses a set experiment or a non-off FIPS module in every Go recipe
# (GO_EFFECTIVE_CHECK below, shared by service-check, service-bench,
# service-test-one and service-fuzz), so the edit loop cannot pass on
# different codegen while naming the pin. A GOENV-file GOAMD64/GOARM64
# level is pinned over by the prefix, as in service-bench.
GO_ISA := GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT=

# Refuse a non-shipped effective GOEXPERIMENT/GOFIPS140 before any go
# invocation: read back through `go env` (env prefix cannot override a
# GOENV-file experiment, see GO_ISA above). One definition so every Go
# recipe refuses identically; `$(or $(MAKECMDGOALS),...)` names the
# target in the refusal, as GO_CHECK does. GOFIPS140=off records no
# FIPS build (buildinfo refuses any recorded value) and stays allowed.
GO_EFFECTIVE_CHECK = eff_exp=$$(cd service && GOFLAGS=-mod=readonly GOTOOLCHAIN=local go env GOEXPERIMENT 2>/dev/null); \
	eff_fips=$$(cd service && GOFLAGS=-mod=readonly GOTOOLCHAIN=local go env GOFIPS140 2>/dev/null); \
	if [ -n "$$eff_exp" ]; then \
		echo "make $(or $(MAKECMDGOALS),service-check): effective GOEXPERIMENT=$$eff_exp is set (GOENV file or toolchain default beyond the empty env); shipped builds record none, so refusing to run different code. Clear it with 'go env -u GOEXPERIMENT' (see service/README.md)."; exit 1; \
	fi; \
	case "$$eff_fips" in ""|off) ;; *) \
		echo "make $(or $(MAKECMDGOALS),service-check): effective GOFIPS140=$$eff_fips is set (GOENV file or toolchain default beyond the empty env); shipped builds record none, so refusing to run different code. Clear it with 'go env -u GOFIPS140' (see service/README.md)."; exit 1 ;; \
	esac

.DEFAULT_GOAL := help

.PHONY: help sync install format lint types hygiene test test-one bench benchmarks coverage db-test service-check service-test-one service-bench service-fuzz fuzz check dist dist-verify sbom backup backup-drill backup-restore-drill

PYTEST_ARGS ?=

# Seconds atheris fuzzes for, per target.  A fuzzer run without a bound
# never returns, so the duration is an argument rather than a constant.
FUZZ_SECONDS ?= 60

# Artifact build epoch: the commit time of HEAD, never the build host's clock.
# setuptools stamps SOURCE_DATE_EPOCH into the wheel's zip entries; the sdist
# is normalized afterwards (see `dist`).
# LC_ALL=C and TZ=UTC are pinned here so every recipe inherits them: locale
# affects sort order and message formatting, and the timezone affects
# formatted dates embedded in output (reproducible-builds.org).  The dist
# target re-pins them explicitly for the uv build invocation as well.
# PYTHONHASHSEED=0 pins hash randomization for every recipe the Makefile
# runs: dict/set iteration order in build-time Python (the setuptools
# staging behind `dist`, the SBOM normalization) follows the seed, so an
# unset seed makes two builds of one commit differ whenever a build step
# walks a hash-ordered collection unsorted.  The seed is only read at
# interpreter startup, so exporting it here covers the `uv run`/`uv build`
# children `dist` spawns.
export LC_ALL := C
export TZ := UTC
export PYTHONHASHSEED := 0
# Pin the tar format `dist` packs with (ustar): GNU tar's default is gnu,
# but POSIXLY_CORRECT switches it to ustar, so an exported POSIXLY_CORRECT
# in the builder's shell otherwise reships the same commit in another
# archive format. The sdist's longest member name is well inside ustar's
# 256-byte limit, so the pin cannot split or truncate a shipped path.
export POSIXLY_CORRECT := 1
# Scrub the ambient git environment every recipe inherits. An exported
# GIT_DIR (a hook or CI step leaving one set) otherwise names another
# repository: the parse-time epoch derivation below (`git log -1`)
# reads that tree's HEAD commit time, `git archive` in `dist` snapshots
# it, and the guard diffs against it -- while `make dist` still claims
# "same commit, same sums" for this tree. GNU make imports environment
# variables as make variables, so `unexport` drops them from every
# recipe child's environment; the values are captured first and
# re-supplied only through GIT_DIR_ARG / a named GIT_INDEX_FILE prefix,
# the reviewed spellings below. GIT_CEILING_DIRECTORIES decides where
# git stops discovering .git, so an ambient ceiling would likewise
# hide this tree's own repository from the epoch derivation.
# GIT_WORK_TREE names the tree to diff/archive, so it is scrubbed the
# same way; GIT_INDEX_FILE would point the guard's fresh-index read at
# a foreign index. TAR_OPTIONS is the tar counterpart: GNU tar reads
# options from it, so an exported `--format=ustar --mtime=...` would
# silently reshape the normalized sdist `dist` packs. GZIP is the gzip
# counterpart (honoured by older gzip; pinned empty so a future gzip
# honouring it cannot change the compression level under the recipe's
# explicit `gzip -n -9`).
#
# PYTHONPATH/PYTHONHOME are scrubbed the same way: an ambient
# PYTHONPATH prepends the builder's private modules to every
# `uv run`/`uv build` child (shadowing the locked environment and,
# in `dist`, baking another tree's code into the release artifact),
# and PYTHONHOME redirects the interpreter itself. Tests that need
# a PYTHONPATH set it per-subprocess, as the suite already does.
# The uv index/build spellings are scrubbed for the same reason:
# an ambient index URL makes `make install`/`make dist` resolve
# against a different index than uv.lock names, widening the
# network fetch the locked+hashed build is supposed to close.
# UV_DEFAULT_INDEX/UV_INDEX_URL alone did not close it: uv also
# honours UV_INDEX and UV_EXTRA_INDEX_URL (verified against
# `uv build -v` 0.13.10: an exported UV_EXTRA_INDEX_URL sent the
# build backend fetch to that index even under --require-hashes,
# which pins bytes per index, not the set of indexes), plus
# UV_FIND_LINKS, UV_INDEX_STRATEGY, UV_INSECURE_HOST,
# UV_BUILD_CONSTRAINT (which would override the reviewed
# --build-constraints file), UV_CONSTRAINT/UV_OVERRIDE, and the
# UV_NO_BUILD*/UV_NO_BINARY*/UV_NO_SOURCES*/UV_NO_BUILD_ISOLATION
# build-shaping switches. The reviewed spellings (uv.lock's
# index, build-constraints.txt) are the only sources a release
# build reads.
_AMBIENT_GIT_CEILING := $(GIT_CEILING_DIRECTORIES)
unexport GIT_DIR GIT_CEILING_DIRECTORIES GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE TAR_OPTIONS GZIP PYTHONPATH PYTHONHOME UV_DEFAULT_INDEX UV_INDEX_URL UV_INDEX UV_EXTRA_INDEX_URL UV_FIND_LINKS UV_INDEX_STRATEGY UV_INSECURE_HOST UV_BUILD_CONSTRAINT UV_CONSTRAINT UV_OVERRIDE UV_NO_BUILD UV_NO_BUILD_PACKAGE UV_NO_BINARY UV_NO_BINARY_PACKAGE UV_NO_SOURCES UV_NO_SOURCES_PACKAGE UV_NO_BUILD_ISOLATION UV_REQUIRE_HASHES UV_NO_VERIFY_HASHES UV_SYSTEM_PYTHON UV_NO_SYSTEM_PYTHON
# The ceiling dist-verify exports for its second build (see `dist-verify`:
# it stops discovery at the snapshot parent) must survive the scrub
# above -- it is a deliberate, named input, not ambient state. Restore
# it as a make variable only; recipes that need it set it per-command.
GIT_CEILING_DIRECTORIES := $(_AMBIENT_GIT_CEILING)
# Pin umask for the `dist` recipe (see there): wheel zip permissions copy
# umask-affected source modes, so `umask 002` yields 664 and `umask 022`
# yields 644, and the bytes differ.
# The `?=` default only applies when the variable is unset: it does not
# override an inherited one, and GitHub Actions injects SOURCE_DATE_EPOCH=0
# into every step's environment (service.yml works around it for Docker).
# Left alone, CI `dist` builds stamp 1980 and a local build stamps the
# commit time, so the same commit yields different bytes in the two places.
# An explicit operator value still wins; only the injected 0 falls through
# to the commit time.
# The repository `dist` archives and guards against. Normally unset: git
# resolves .git from the working tree. `dist-verify` exports it (as the
# `.git` directory of the tree it invoked from) for its second build,
# which runs in an exported tree with no .git: resolving git by
# ancestor-walk there finds a parent repository (a worktree checkout
# nested in another tree, a checkout under .scratch/) and reads the
# wrong tree, or finds none at all outside a checkout. With it set, the
# guard still diffs the tree being built (`--work-tree=$(CURDIR)`) and
# the archive still snapshots the named repo's HEAD at the same paths.
# GIT_DIR/GIT_WORK_TREE are not accepted instead: a named variable is
# the reviewed spelling, an ambient pair from the caller's shell is not.
# In a linked worktree `--absolute-git-dir` is the per-worktree dir
# (`.git/worktrees/<name>`), whose index is that worktree's: the
# `dist` guard therefore runs against a fresh index read from HEAD
# (`GIT_INDEX_FILE` under the snapshot), never the named repo's own.
# Another worktree's -- or the main tree's, when the common dir is
# named instead -- stale stat cache makes `git diff HEAD` report
# files that byte-match HEAD as differing (and the per-worktree
# index can report an edited export clean), so the guard would
# either refuse a clean snapshot or pass a dirty one. A
# `read-tree HEAD` index hashes the files actually present.
DIST_GIT_DIR ?=
GIT_DIR_ARG =
ifneq ($(DIST_GIT_DIR),)
GIT_DIR_ARG := --git-dir=$(DIST_GIT_DIR) --work-tree=$(CURDIR)
endif
# `unexport` above keeps the ambient git variables out of recipe
# children, but GNU make's $(shell ...) runs with the environment, not
# the export list, so the epoch derivation must strip them explicitly.
# The strip is a shell `unset` prefix, not `env -u`: `env` is an
# external binary a minimal PATH (the hygiene probes' git/grep/tail
# set) does not carry, and a missing `env` emptied HYGIENE_FILES and
# failed hygiene before its uv guard could name the real problem.
# `unset` is a shell builtin every POSIX sh has, removes each name
# for every spelling git honours (GIT_DIR, GIT_CEILING_DIRECTORIES,
# ...), and GIT_DIR_ARG then re-supplies the reviewed
# --git-dir/--work-tree pair when DIST_GIT_DIR names a repository.
# The same prefix guards the HYGIENE_FILES derivation below, which
# lists the tree being checked. The ceiling dist-verify exports for
# its second build is restored after the unset, so discovery still
# stops at the snapshot parent in that build and nowhere else.
GIT_SHELL_PREFIX := unset GIT_DIR GIT_CEILING_DIRECTORIES GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE TAR_OPTIONS GZIP PYTHONPATH PYTHONHOME UV_DEFAULT_INDEX UV_INDEX_URL UV_INDEX UV_EXTRA_INDEX_URL UV_FIND_LINKS UV_INDEX_STRATEGY UV_INSECURE_HOST UV_BUILD_CONSTRAINT UV_CONSTRAINT UV_OVERRIDE UV_NO_BUILD UV_NO_BUILD_PACKAGE UV_NO_BINARY UV_NO_BINARY_PACKAGE UV_NO_SOURCES UV_NO_SOURCES_PACKAGE UV_NO_BUILD_ISOLATION UV_REQUIRE_HASHES UV_NO_VERIFY_HASHES UV_SYSTEM_PYTHON UV_NO_SYSTEM_PYTHON;
ifneq ($(GIT_CEILING_DIRECTORIES),)
GIT_SHELL_PREFIX += GIT_CEILING_DIRECTORIES=$(GIT_CEILING_DIRECTORIES) export GIT_CEILING_DIRECTORIES;
endif
SOURCE_DATE_EPOCH ?= $(shell $(GIT_SHELL_PREFIX) git $(GIT_DIR_ARG) log -1 --format=%ct 2>/dev/null || echo 0)
ifeq ($(SOURCE_DATE_EPOCH),0)
SOURCE_DATE_EPOCH := $(shell $(GIT_SHELL_PREFIX) git $(GIT_DIR_ARG) log -1 --format=%ct 2>/dev/null || echo 0)
endif

# The PostgreSQL and MySQL integration modules skip themselves unless
# RESEMBL_TEST_PG_URL / RESEMBL_TEST_MYSQL_URL are set.  CI sets both, so a
# plain `make test` runs strictly less than CI does; `db-test` runs the two
# modules and names the missing variables instead of reporting a silent skip.
DB_TESTS = tests/test_pg_integration.py tests/test_mysql_integration.py

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "; color = ("NO_COLOR" in ENVIRON || ENVIRON["TERM"] == "dumb") ? "" : "\033[36m"; reset = (color == "") ? "" : "\033[0m"}; {printf "  %s%-21s%s %s\n", color, $$1, reset, $$2}'

sync:  ## Sync .venv to uv.lock (fails on lock drift; retries a failed download)
	@if ! command -v uv >/dev/null 2>&1; then \
		echo "make $(or $(MAKECMDGOALS),sync) needs uv 0.14.0 or newer (see pyproject.toml [tool.uv] required-version)."; \
		echo "Install uv from https://docs.astral.sh/uv/getting-started/installation/ and re-run 'make install'."; \
		exit 1; \
	fi
	$(UV_SYNC) --locked --extra dev

install: sync  ## Create .venv from uv.lock and install the git hooks
	$(UV_RUN) pre-commit install

format:  ## Apply the auto-fixes black and ruff can make
	@$(UV_CHECK)
	$(UV_RUN) black .
	$(UV_RUN) ruff check --fix .

lint:  ## Run ruff and pylint
	@$(UV_CHECK)
	$(UV_RUN) ruff check .
	$(UV_RUN) pylint resembl/ tests/ fuzzers/ benchmarks/

types:  ## Run ty over resembl/, tests/, fuzzers/ and benchmarks/
	@$(UV_CHECK)
	$(UV_RUN) ty check --error-on-warning

# The text files the pre-commit hygiene hooks rewrite.  The pathspecs mirror
# what the hooks see (files git tracks or would add), which is why they are
# listed here instead of globbing the working tree: `git ls-files --cached
# --others --exclude-standard` lists the tracked files plus the untracked
# ones git would actually add, so a tracked file matching an ignore pattern
# (the pre-delete backups that shipped before that ignore existed) still
# reaches the commit and still needs the check, while an ignored scratch
# file a contributor never commits no longer fails a gate that claims to
# reproduce the commit gate.
HYGIENE_FILES = $(shell $(GIT_SHELL_PREFIX) git ls-files --cached --others --exclude-standard '*.py' '*.md' '*.yml' '*.yaml' '*.toml' '*.cfg' '*.txt' '*.asm' '*.json' '*.go' '*.typed' '*.in' '*.lock' '*.sh' '*.mod' '*.sum' '*.example' '*Dockerfile*' '*dockerignore*' '*.version' 'LICENSE' 'NOTICE' 'brand-source.json' Makefile .pre-commit-config.yaml .gitattributes .gitignore .python-version .sonarcloud.properties 2>/dev/null)

# The pre-commit config runs trailing-whitespace and end-of-file-fixer over
# every commit; no CI workflow runs them.  That leaves the commit gate and
# `make check` disagreeing: a contributor who installed the hooks has a commit
# refused for trailing whitespace that `make check` just called green, and one
# who skipped `make install`'s hook step has the same damage reach the branch
# unchecked.  These two checks are the whole of that gap, run here so the
# single documented verification step covers the commit as well as CI.
# check-yaml stays hook-only: it needs the mirror env pre-commit builds, and
# the workflows it would validate are parsed by every CI run anyway.
# The whitespace scan uses POSIX grep -E rather than ripgrep: `make check` is
# the documented entry point on macOS, where ripgrep is not a system tool.
# The YAML parse at the end runs through $(UV_RUN), so uv is named here too
# (after the git guard, whose message a git-less PATH must still get first):
# without it a missing uv read as "a workflow/config YAML file does not
# parse" above the shell's own `uv: not found`.
hygiene:  ## Check the file hygiene the pre-commit hooks enforce (trailing whitespace, final newline, YAML parses)
	@if ! command -v git >/dev/null 2>&1; then \
		echo "make hygiene needs git on PATH: the file list comes from"; \
		echo "'git ls-files'. Install git and re-run 'make hygiene'."; exit 1; \
	fi; \
	if [ -z "$(HYGIENE_FILES)" ]; then \
		echo "make hygiene needs git: 'git ls-files' returned nothing, so there is"; \
		echo "nothing to check and the target would pass vacuously."; exit 1; \
	fi; \
	if ! command -v uv >/dev/null 2>&1; then \
		echo "make hygiene needs uv 0.14.0 or newer (see pyproject.toml [tool.uv] required-version)."; \
		echo "Install uv from https://docs.astral.sh/uv/getting-started/installation/ and re-run 'make install'."; \
		exit 1; \
	fi; \
	whitespace=$$(grep -nE '[[:space:]]+$$' $(HYGIENE_FILES) || true); \
	if [ -n "$$whitespace" ]; then \
		echo "trailing whitespace, which the pre-commit trailing-whitespace hook refuses to commit:"; \
		echo "$$whitespace"; exit 1; \
	fi; \
	unterminated=$$(for f in $(HYGIENE_FILES); do \
		if [ -s "$$f" ] && [ -n "$$(tail -c1 "$$f")" ]; then echo "$$f"; fi; \
	done); \
	if [ -n "$$unterminated" ]; then \
		echo "no newline at end of file, which the pre-commit end-of-file-fixer hook refuses to commit:"; \
		echo "$$unterminated"; exit 1; \
	fi ; \
	$(UV_RUN) python -c "import glob, yaml; [yaml.safe_load(open(f)) for f in sorted(glob.glob('.github/**/*.yml', recursive=True) + glob.glob('.github/**/*.yaml', recursive=True) + ['.pre-commit-config.yaml'])]" || { \
		echo "a workflow/config YAML file does not parse:"; exit 1; \
	}

test:  ## Run the test suite (pass args through: make test PYTEST_ARGS="-k cache")
	@$(UV_CHECK)
	@trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT; \
	$(UV_RUN) pytest -q $(PYTEST_ARGS)

# One-file-or-one-test shortcut: `make test-one TEST=tests/test_cli.py` or
# `make test-one TEST=tests/test_cli.py::TestCLIConfig::test_config_unset`.
# Without TEST it names the missing variable instead of running the full
# suite by accident.  Extra pytest flags pass through as PYTEST_ARGS, so
# `make test-one TEST=tests/test_cli.py PYTEST_ARGS="-k config_set"` works.
# A benchmark test named here runs benchmark-disabled by default (the
# pyproject addopt), so nothing is timed: the recipe says so and fails
# unless PYTEST_ARGS carries --benchmark-enable, instead of reporting a
# passing run that measured nothing.  The SKIP_NOTES trap names the
# env-gated suites (PostgreSQL/MySQL, the Go attestation half, DuckDB)
# this named selection did not run, so a green one-test run on a machine
# missing the fixtures does not read as covering them.  The gate names
# the benchmark file
# (`test_bench.py`) and its nodeids (`::test_bench_...` under it) only:
# a bare `test_bench_` substring also refused ordinary tests whose names
# merely start that way (tests/test_scaling.py::...::test_bench_run_...),
# which are not benchmarks and have nothing to time.
TEST ?=
test-one:  ## Run one test file or one test (make test-one TEST=tests/test_cli.py)
	@if [ -z "$(TEST)" ]; then \
		echo "make test-one needs TEST=<file-or-nodeid> (e.g. TEST=tests/test_cli.py or"; \
		echo "TEST=tests/test_cli.py::TestCLIConfig::test_config_unset). See 'make test'"; \
		echo "for the full suite or PYTEST_ARGS for arbitrary selection."; \
		exit 1; \
	fi
	@$(UV_CHECK)
	@case " $(TEST) $(PYTEST_ARGS) " in \
	*test_bench.py*) \
		case " $(PYTEST_ARGS) " in \
		*" --benchmark-disable "*) \
			echo "make test-one: PYTEST_ARGS carries --benchmark-disable after --benchmark-enable (last flag wins), so this named benchmark run times nothing."; \
			echo "Drop it to time the benchmarks, or use 'make bench'."; exit 1 ;; \
		*" --benchmark-enable "*) ;; \
		*) echo "make test-one: '$(TEST)' is a benchmark test; it runs benchmark-disabled (nothing timed) here."; \
			echo "Re-run with PYTEST_ARGS='--benchmark-enable', or use 'make bench'."; exit 1 ;; \
		esac ;; \
	esac
	@trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT; \
	$(UV_RUN) pytest -q $(TEST) $(PYTEST_ARGS)

# The microbenchmarks in tests/test_bench.py run disabled by default
# (pyproject.toml addopts --benchmark-disable), so a plain `make test`
# never measures them.  This target enables them explicitly; it is not
# part of `check` so the default gate stays fast.  pytest-benchmark
# takes the last --benchmark-enable/--benchmark-disable, so a
# --benchmark-disable in PYTEST_ARGS (appended after this target's
# --benchmark-enable) would flip the run back to untimed while it
# still passes green under the bench name -- the same vacuous-pass
# shape test-one refuses for a benchmark named without --benchmark-enable.
# Refuse it here instead: this target exists to time, and a disabled
# run through it is not a measurement however it is spelled.  The
# SKIP_NOTES trap names the env-gated suites this bench-only run did
# not run (PostgreSQL/MySQL, the Go attestation half, DuckDB), so a
# green bench run on a machine missing the fixtures does not read as
# covering them.  Its benchmark-disabled line also prints
# here though this run timed: every target sharing the notes prints
# the same lines, and trimming per target would need the notes to
# know the target; the line names the plain gate's addopt, not this
# run, and the bench output above it names the timed rounds.
bench:  ## Run the microbenchmarks in tests/test_bench.py
	@$(UV_CHECK)
	@case " $(PYTEST_ARGS) " in \
	*" --benchmark-disable "*) \
		echo "make bench: PYTEST_ARGS='$(PYTEST_ARGS)' carries --benchmark-disable, which overrides this target's --benchmark-enable (last flag wins) and times nothing."; \
		echo "Drop it to time the benchmarks, or use 'make test-one TEST=tests/test_bench.py' for the untimed correctness run."; exit 1 ;; \
	esac
	@trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT; \
	$(UV_RUN) pytest -q tests/test_bench.py --benchmark-enable $(PYTEST_ARGS)

# The standalone timing scripts in benchmarks/ (README "Benchmarking"):
# `bench` above runs the pytest-benchmark tests, these measure bulk
# import/find wall time.  SCRIPT selects the script (default the quick
# benchmark.py smoke run, 1000 files); BENCH_ARGS passes script flags,
# e.g. `make benchmarks SCRIPT=benchmark_scale.py BENCH_ARGS="--num-files 5000"`.
BENCH_ARGS ?=
SCRIPT ?= benchmark.py
benchmarks:  ## Run a benchmarks/ timing script (make benchmarks SCRIPT=benchmark_scale.py)
	@case "$(SCRIPT)" in \
		*[!A-Za-z0-9_.-]*) echo "make benchmarks: SCRIPT='$(SCRIPT)' is not a bare script name; it is spliced unquoted into the python line, so pass e.g. SCRIPT=benchmark_scale.py."; exit 1 ;; \
	esac
	@if [ ! -f "benchmarks/$(SCRIPT)" ]; then \
		echo "make benchmarks: benchmarks/$(SCRIPT) does not exist."; \
		echo "Available scripts: $$(cd benchmarks && ls *.py 2>/dev/null | tr '\n' ' ')"; \
		echo "Pass one as SCRIPT=<name>.py (default: benchmark.py)."; exit 1; \
	fi
	@$(UV_CHECK)
	$(UV_RUN) python benchmarks/$(SCRIPT) $(BENCH_ARGS)

# The command the Code Coverage workflow runs, so the number a contributor
# reads locally and the one Codecov stores come from the same invocation.
# term-missing names the uncovered lines a contributor acts on; the XML report
# lands in build/ with the other generated output rather than the repository
# root.  The suite is not quieter here than in `test`: a coverage run over a
# partial selection measures a partial codebase, so PYTEST_ARGS is deliberately
# not passed through.  --junitxml saves per-test times beside the coverage
# XML the Code Coverage workflow uploads, so a slow coverage leg is comparable
# with the plain gate instead of only visible in its live log.
coverage:  ## Run the suite under coverage (terminal report plus build/coverage.xml)
	@$(UV_CHECK)
	@mkdir -p build
	@trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT; \
	$(UV_RUN) pytest --cov=resembl --cov-report=term-missing --cov-report=xml:build/coverage.xml --junitxml=build/junit-coverage.xml

# The SKIP_NOTES trap names the suites this two-file run did not run
# (DuckDB, the Go attestation half, the microbenchmarks), so a green
# `db-test` does not read as covering them; the trap fires only here,
# after the URL guard, so the guard's refusal stays the first word.
db-test:  ## Run only the PostgreSQL and MySQL integration tests (needs both URLs set)
	@if [ -z "$${RESEMBL_TEST_PG_URL:-}" ] || [ -z "$${RESEMBL_TEST_MYSQL_URL:-}" ]; then \
		echo "make db-test needs RESEMBL_TEST_PG_URL and RESEMBL_TEST_MYSQL_URL,"; \
		echo "the two CI services (.github/workflows/tests.yml). Point them at your own servers:"; \
		echo "  RESEMBL_TEST_PG_URL=postgresql+pg8000://user:pass@host/db \\"; \
		echo "  RESEMBL_TEST_MYSQL_URL=mysql+pymysql://user:pass@host/db make db-test"; \
		exit 1; \
	fi
	@$(UV_CHECK)
	@trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT; \
	$(UV_RUN) pytest -q $(DB_TESTS) $(PYTEST_ARGS)

# Scheduled operator backup (docs/restore.md).  BACKUP_DIR must name a
# directory on different storage from the live database: a backup that
# shares the failure domain protects only against a deleted file, not
# instance loss.  The target fails the cron job loudly — a missing
# BACKUP_DIR, a non-zero backup exit, or an unverified copy — instead of
# leaving a silent gap in the restore points; a BACKUP_DIR on the live
# database's volume fails too (`--force` only skips the prompt).  `resembl backup` already
# verifies the published copy and exits 1 when it cannot be trusted.
BACKUP_DIR ?=
BACKUP_KEEP ?= 7

backup:  ## Take a verified backup into BACKUP_DIR (cron entry point, docs/restore.md)
	@if [ -z "$(BACKUP_DIR)" ]; then \
		echo "make backup needs BACKUP_DIR=<off-host-dir> (docs/restore.md)."; \
		echo "Point it at different storage from the live database, e.g.:"; \
		echo "  make backup BACKUP_DIR=/mnt/backups/resembl"; \
		exit 1; \
	fi
	@$(UV_CHECK)
	$(UV_RUN) python -m resembl backup "$(BACKUP_DIR)" --keep "$(BACKUP_KEEP)" --force

# Every assembly-*.db in BACKUP_DIR, one path per line, newest first by the
# timestamp in the filename (`_db_backup_candidates`, the order `db_backup`
# retains and prunes by; a copy or a replay moves the modification time).
# Both drills walk this list and prove the first copy that passes.  Their
# scratch copies go under `.scratch/`, not `mktemp`'s default (a tmpfs on
# Linux), as in `dist`.
BACKUP_CANDIDATES = $(UV_RUN) python -c "import sys, os; from resembl.core import _db_backup_candidates; d=sys.argv[1]; names=[n for n in os.listdir(d) if n.startswith('assembly-') and n.endswith('.db')]; c=_db_backup_candidates(d, names); sys.stdout.buffer.write((chr(10).join(os.path.join(d, n) for n in reversed(c)) + chr(10)).encode())" "$(BACKUP_DIR)"

# Restore drill (docs/restore.md): copies the newest verified backup to a
# scratch directory, proves it opens and verifies there, and records the
# result beside the backup directory so the next operator knows restore
# was last proven when.  A backup never restored is a hypothesis.
backup-drill:  ## Prove the newest backup restores (docs/restore.md)
	@if [ -z "$(BACKUP_DIR)" ]; then \
		echo "make backup-drill needs BACKUP_DIR=<off-host-dir> (docs/restore.md)."; \
		exit 1; \
	fi
	@$(UV_CHECK)
	@$(UV_RUN) python -c "import sys, os; sys.exit(0 if __import__('pathlib').Path(sys.argv[1]).is_dir() else 1)" "$(BACKUP_DIR)" || (echo "backup-drill: BACKUP_DIR is not a directory: $(BACKUP_DIR)"; exit 1); \
	set -e; \
	found=0; \
	for candidate in "$(BACKUP_DIR)"/assembly-*.db; do [ -e "$$candidate" ] && found=1 && break; done; \
	if [ "$$found" -eq 0 ]; then echo "backup-drill: no assembly-*.db in $(BACKUP_DIR)"; exit 1; fi; \
	mkdir -p .scratch; \
	candidates_file=$$(mktemp .scratch/backup-drill-XXXXXX); \
	$(BACKUP_CANDIDATES) > "$$candidates_file"; \
	while IFS= read -r candidate; do \
		[ -n "$$candidate" ] || continue; \
		scratch=$$(mktemp -d .scratch/backup-drill-XXXXXX); \
		basename_candidate=$$(basename "$$candidate"); \
		cp "$$candidate" "$$scratch/$$basename_candidate"; \
		stem=$$(basename "$$candidate" .db); \
		for sidecar in .json .config.toml .runtime-manifest.json; do src="$${candidate%.*}$$sidecar"; if [ -e "$$src" ]; then cp "$$src" "$$scratch/$$stem$$sidecar"; fi; done; \
		if $(UV_RUN) python -m resembl verify-backup "$$scratch/$$basename_candidate"; then \
			printf '%s\t%s\t%s\n' "$$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$$(basename "$$candidate")" "verify-backup ok (drill)" >> "$(BACKUP_DIR)/.restore-drill.log"; \
			echo "backup-drill: $$candidate restored and verified in $$scratch"; \
			rm -rf "$$scratch"; rm -f "$$candidates_file"; exit 0; \
		fi; \
		echo "backup-drill: $$candidate failed verify-backup (trying next older backup)"; \
		rm -rf "$$scratch"; \
	done < "$$candidates_file"; \
	rm -f "$$candidates_file"; \
	echo "backup-drill: no assembly-*.db in $(BACKUP_DIR) passed verify-backup"; exit 1

# Full restore drill: copies the newest verified backup over a throwaway
# live path via `resembl restore --dest`, so the restore procedure itself
# (single-file copy, WAL sidecar removal, post-restore verify) is proven,
# not just that the backup opens.  A copy that fails falls back to the next
# older one, as in `backup-drill`.
backup-restore-drill:  ## Prove the full restore path on a throwaway database (docs/restore.md)
	@if [ -z "$(BACKUP_DIR)" ]; then \
		echo "make backup-restore-drill needs BACKUP_DIR=<off-host-dir> (docs/restore.md)."; \
		exit 1; \
	fi
	@$(UV_CHECK)
	@set -e; \
	if [ ! -d "$(BACKUP_DIR)" ]; then echo "backup-restore-drill: BACKUP_DIR is not a directory: $(BACKUP_DIR)"; exit 1; fi; \
	mkdir -p .scratch; \
	candidates_file=$$(mktemp .scratch/restore-drill-XXXXXX); \
	$(BACKUP_CANDIDATES) > "$$candidates_file"; \
	found=0; \
	while IFS= read -r candidate; do \
		[ -n "$$candidate" ] || continue; \
		found=1; \
		scratch=$$(mktemp -d .scratch/restore-drill-XXXXXX); \
		if RESEMBL_DATABASE_URL="sqlite:///$$scratch/live.db" $(UV_RUN) python -m resembl restore "$$candidate" --dest "$$scratch/live.db" --force \
			&& RESEMBL_DATABASE_URL="sqlite:///$$scratch/live.db" $(UV_RUN) python -m resembl verify; then \
			printf '%s\t%s\t%s\n' "$$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$$(basename "$$candidate")" "restore ok (restore-drill)" >> "$(BACKUP_DIR)/.restore-drill.log"; \
			echo "backup-restore-drill: $$candidate restored to a throwaway live path and verified"; \
			rm -rf "$$scratch"; rm -f "$$candidates_file"; exit 0; \
		fi; \
		echo "backup-restore-drill: $$candidate failed restore or verify (trying next older backup)"; \
		rm -rf "$$scratch"; \
	done < "$$candidates_file"; \
	rm -f "$$candidates_file"; \
	if [ "$$found" -eq 0 ]; then echo "backup-restore-drill: no assembly-*.db in $(BACKUP_DIR)"; exit 1; fi; \
	echo "backup-restore-drill: no assembly-*.db in $(BACKUP_DIR) restored and verified"; exit 1

# The experimental Go query service in service/ has its own module and its own
# CI job (.github/workflows/service.yml).  It is not part of `check` so a
# Python-only contributor needs no Go toolchain.
# The Docker build honors SOURCE_DATE_EPOCH (see service/Dockerfile), so the
# commit-time epoch is passed through for a reproducible image.
service-check:  ## Run gofmt, go vet, go test -race and both binary builds in service/ (needs Go 1.27+)
	@if ! command -v gofmt >/dev/null 2>&1; then \
		echo "make service-check needs Go 1.27+ (gofmt on PATH; see service/go.mod)."; \
		echo "Install Go from https://go.dev/dl/ and re-run 'make service-check'."; \
		exit 1; \
	fi
	@$(GO_CHECK)
	@$(GO_EFFECTIVE_CHECK)
	@unformatted=$$(gofmt -s -l service); \
	if [ -n "$$unformatted" ]; then echo "gofmt needed:"; echo "$$unformatted"; exit 1; fi
	cd service && GOFLAGS=-mod=readonly GOTOOLCHAIN=local $(GO_ISA) go vet ./...
	@# -v names every test and its verdict in the CI log: without it an
	@# env-gated test (RESEMBL_TEST_ENGINE_URL, a GOARCH this runner is not)
	@# reads as a plain `ok` line, so a skip whose condition holds in every
	@# gate is invisible. `-json` alongside it records every test event
	@# (pass/fail/skip with elapsed) to build/junit-go.json, which
	@# service.yml uploads `if: always()` like the Python junit timings,
	@# so a cancelled gate still leaves per-test times to read. The run
	@# is captured, saved, then replayed, so the verdict stays go test's
	@# own on every shell (no pipefail, no PIPESTATUS) and a failure
	@# still prints its full output before the target exits nonzero.
	@# `|| status=$$?` belongs to the assignment: under `sh -e` a failing
	@# `out=$$(...)` alone ends the recipe there, with nothing printed.
	@mkdir -p build; status=0; \
	out=$$(cd service && GOFLAGS=-mod=readonly GOTOOLCHAIN=local $(GO_ISA) go test -race -count=1 -v -json ./... 2>&1) || status=$$?; \
	printf '%s\n' "$$out" > build/junit-go.json; \
	printf '%s\n' "$$out"; \
	if [ "$$status" -ne 0 ]; then \
		echo "service-check: go test failed; the events above and in build/junit-go.json say why. Failed:"; \
		grep '"Action":"fail"' build/junit-go.json || echo "no test: the packages did not build"; \
		exit "$$status"; \
	fi
	@# Cross-compile every GOOS this tree names: `go vet ./...` above only
	@# compiles the host GOOS, so a windows/js/wasip1-only file
	@# (shutdown_windows.go, shutdown_other.go) could stop compiling and no
	@# gate would notice until a cross-build. `go vet` per target typechecks
	@# and vets without linking a binary nobody runs.
	@for target in "windows amd64" "darwin arm64" "js wasm" "wasip1 wasm"; do \
		set -- $$target; \
		echo "== cross-compile GOOS=$$1 GOARCH=$$2"; \
		( cd service && GOOS=$$1 GOARCH=$$2 GOFLAGS=-mod=readonly GOTOOLCHAIN=local $(GO_ISA) go vet ./... ) || exit 1; \
	done
	@# Build the deployment artifacts the README documents so a broken
	@# link/layout fails here instead of on an operator's host. `go vet`
	@# compiles the Lambda main only for the host GOOS; the artifact is
	@# GOOS=linux. Both binaries go to a scratch dir so nothing lands in
	@# the tree; the service binary leaves no trace once built.
	@# GOAMD64=v1/GOARM64=v8.0/GOEXPERIMENT= pin the shipped ISA level
	@# explicitly (as service.yml env and the Dockerfile ENV do): an
	@# ambient wider level or experiment in the caller's env would
	@# otherwise change the artifact bytes and fault on older CPUs.
	@# GOEXPERIMENT= as an env prefix does not override a GOENV-file
	@# value (service-bench reads the effective value back and
	@# refuses for the same reason), so the effective-value refusal
	@# above gates the whole target before vet/test/build run wide.
	@mkdir -p .scratch/service-check && \
	cd service && CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT= GOFLAGS=-mod=readonly GOTOOLCHAIN=local go build -trimpath -buildvcs=false -ldflags='-s -w' -o ../.scratch/service-check/resembl-service ./cmd/resembl-service && \
	CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT= GOFLAGS=-mod=readonly GOTOOLCHAIN=local go build -trimpath -buildvcs=false -ldflags='-s -w' -o ../.scratch/service-check/bootstrap ./cmd/resembl-lambda && \
	rm -rf ../.scratch/service-check

# One-test shortcut for the Go service, without the race detector: `go test
# -race` rebuilds every package with instrumentation, which measured ~5x the
# wall time of a plain build here (1.44s vs 0.30s cold for one cached test on
# this tree). The edit loop wants that plain compile; `service-check` keeps
# the race run as the gate. TEST is a package-relative name or a regexp:
#   make service-test-one TEST=TestBoundaryAndLocalAdapter
#   make service-test-one TEST=TestShutdownSIGTERMNonNil PKG=./cmd/resembl-service/
# PKG defaults to the module root package (service/). Extra flags pass
# through as GO_TEST_ARGS. Nothing is installed anywhere.
#
# A TEST naming a Benchmark* is refused, with the same refusal a benchmark
# limit gets in the Python `test-one`: `go test -run` never executes a
# benchmark (it reports "no tests to run" and this recipe already fails on
# that), and naming one here would read as a timed pass that timed nothing.
# `make service-bench BENCH=<name>` below is the timed step.
#
# GO_TEST_ARGS carrying a profiling flag (-trace/-blockprofile/-mutexprofile)
# is refused here too, for the same reason: a trace or profile taken here
# records the plain edit-loop binary's execution, but the names read like
# a shipped-mode recording, and only `service-bench` may produce a figure
# or recording through these spellings. A bare `-trace=` (no leading space
# before it, e.g. at the start of the value) must match as well, so every
# pattern below carries its leading space.
#
# GO_TEST_ARGS carrying a timing flag (-bench/-benchtime/-benchmem/-cpuprofile/
# -memprofile, in go-test or -test.* spelling) is refused for the same
# reason: this target exists to run one
# test in the plain (unoptimized-instrumentation) edit-loop mode, and a
# figure taken through it — with -race, -cover or -gcflags=-N smuggled in
# GO_TEST_ARGS, or with a -bench= pattern matching nothing — exits 0 under
# a comparable-looking Benchmark* line while timing a different build (or
# nothing). The bench log line names the mode, but a gate or record reading
# only the ns/op figure cannot tell; `service-bench` refuses every mode
# buildinfo would not call shipped before any figure is printed.
#
# A second -run/-count in GO_TEST_ARGS is refused for the twin reason:
# `go test` takes the last -run/-count, so `-run=<other>` ran a
# different test than TEST names (and passed under TEST's name), and
# `-count=0` served the cached result this step's -count=1 exists to
# bypass -- both exit 0 having run different work than the header
# names. TEST/PKG already select the test; there is nothing a second
# -run/-count in GO_TEST_ARGS can legitimately select here.
TEST ?=
PKG ?= ./
GO_TEST_ARGS ?=
service-test-one:  ## Run one Go service test without -race (make service-test-one TEST=TestBoundaryAndLocalAdapter)
	@if [ -z "$(TEST)" ]; then \
		echo "make service-test-one needs TEST=<testname-or-regexp> (e.g. TEST=TestBoundaryAndLocalAdapter)"; \
		echo "PKG=<package> selects the package (default ./ at the module root). See"; \
		echo "'make service-check' for the full race-detector gate."; \
		exit 1; \
	fi
	@case " $(PKG) " in \
	*" -"*|*" --"*) \
		echo "make service-test-one: PKG='$(PKG)' carries a flag; PKG selects the package only, like GO_TEST_ARGS checked below."; \
		echo "A flag in PKG (e.g. -bench, instrumented modes, -gcflags) is unquoted on the go test line, so it would override TEST or time a figure this step must never report."; exit 1 ;; \
	esac
	@case "$(TEST)" in \
	*"'"*) \
		echo "make service-test-one: TEST contains a single quote; it is spliced into the go test line inside single quotes, so a quote would break out and splice flags (e.g. -bench) this step times nothing with."; \
		echo "Name the test without a quote."; exit 1 ;; \
	esac
	@case " $(TEST) " in \
	*" Benchmark"*) echo "make service-test-one: TEST='$(TEST)' names a benchmark; -run never runs one (nothing timed)." ; \
		echo "Use 'make service-bench BENCH=<name>' for a shipped-mode figure."; exit 1 ;; \
	esac
	@_gta=$$(printf '%s' "$(GO_TEST_ARGS)" | tr '\t\r' '  '); \
	case " $$_gta " in \
	*" -bench "*|*" -bench="*|*" --bench"*|*" -test.bench"*|*" -benchtime"*|*" --benchtime"*|*" -test.benchtime"*|*" -benchmem"*|*" --benchmem"*|*" -test.benchmem"*|*" -cpuprofile"*|*" --cpuprofile"*|*" -test.cpuprofile"*|*" -memprofile"*|*" --memprofile"*|*" -test.memprofile"*|*" -blockprofile"*|*" -test.blockprofile"*|*" -mutexprofile"*|*" -test.mutexprofile"*|*" -trace "*|*" -trace="*|*" -test.trace="*|*" -test.trace "*|*" --trace"*|*" --blockprofile"*|*" --mutexprofile"*|*" --memprofile"*|*" -cover"*|*" --cover"*|*" -test.cover"*|*" -coverprofile"*|*" -test.coverprofile"*) \
		echo "make service-test-one: GO_TEST_ARGS='$(GO_TEST_ARGS)' carries a timing flag; this step times nothing by design."; \
		echo "Use 'make service-bench BENCH=<name>' (shipped mode only) for a figure."; exit 1 ;; \
	esac; \
	case " $$_gta " in \
	*" -run "*|*" -run="*|*" --run"*|*" -test.run"*|*" -count "*|*" -count="*|*" --count"*|*" -test.count"*) \
		echo "make service-test-one: GO_TEST_ARGS='$(GO_TEST_ARGS)' carries a second -run/-count; go test takes the last, so it would run different work than TEST names (or serve the cache this step's -count=1 bypasses)."; \
		echo "Select the test with TEST=/PKG= instead; drop the flag."; exit 1 ;; \
	esac
	@_gf=$$(printf '%s' "$${GOFLAGS:-}" | tr '\t\r' '  '); \
	case " $$_gf " in \
	*" -bench"*|*" -benchtime"*|*" -benchmem"*|*" -cpuprofile"*|*" -memprofile"*|*" -trace"*|*" -blockprofile"*|*" -mutexprofile"*|*" -cover"*) \
		echo "make service-test-one: GOFLAGS='$${GOFLAGS}' carries a timing/profile flag; this step times nothing by design."; \
		echo "Use 'make service-bench BENCH=<name>' (shipped mode only) for a figure."; exit 1 ;; \
	esac
	@$(GO_CHECK)
	@$(GO_EFFECTIVE_CHECK)
	@out=$$(cd service && GOFLAGS=-mod=readonly GOTOOLCHAIN=local $(GO_ISA) go test -count=1 -run '$(TEST)' -v $(PKG) $(GO_TEST_ARGS) 2>&1) || { echo "$$out"; exit 1; }; \
	echo "$$out"; \
	case "$$out" in *"no tests to run"*) echo "service-test-one: TEST='$(TEST)' matched no test in PKG='$(PKG)' (nothing ran)"; exit 1 ;; esac; \
	case "$$out" in *"--- SKIP: $(TEST)"*) echo "service-test-one: TEST='$(TEST)' matched a test that skipped (nothing ran); set the fixture it names or run 'make service-check' for the full gate"; exit 1 ;; esac

# Shipped-mode benchmark step for the Go service: the Go counterpart of
# `bench` above, and the only wired spelling that times anything here.
# `go test -bench` with no mode named inherits whatever the caller smuggles
# in GOFLAGS/GO_TEST_ARGS — a -race, -cover or -gcflags=-N build prints the
# same Benchmark* line at a different (often several-fold) ns/op, and only
# the bench's own log line (buildinfo) names the mode; a record reading the
# figure alone cannot tell. So this target refuses, before running, every
# spelling buildinfo would not call shipped: -race/-asan/-msan (any
# GO_TEST_ARGS form, valued or not), -cover (valued or =false — the go tool
# never records -cover=false, so a recorded one is enabled; fail closed as
# buildinfo does), -gcflags carrying any spelling optimizationDisabled
# fails closed on (-N/-l/-B/-spectre, -wb, -smallframes, -clobberdead*,
# and every -d subflag except the diagnostic-only allow-list (astdump
# and -c=<n>; buildinfo's checkptr=0/gcstart-with-value clean spellings
# are refused too — the same fail-closed shape as -cover=false, since
# -gcstart-with-value is not an accepted -d name here and no shipped
# build passes either) — applied to the flag text because a
# refused run produces no binary to read build settings from; the
# allow-list spellings -d=astdump and -c=<n> stay allowed, as buildinfo
# calls them clean), -asmflags (any spelling, valued or not), -compiler
# (any spelling — shipped builds pass none and record gc; fail closed as
# with -cover=false), -pgo (any spelling — a profile-guided build lays
# out hot code differently; -pgo=off records nothing in buildinfo, but
# refusing it too is the same fail-closed shape, and no shipped build
# passes it), -ldflags naming an external link (-linkmode other than
# internal, -extld/-extldflags — the shipped -s -w and -X spellings and
# -linkmode=internal stay allowed, as externalLink calls them clean),
# -tags, a -buildmode other than exe, and a
# GOAMD64/GOARM64 above the shipped
# v1/v8.0 or any GOEXPERIMENT in the environment, -toolexec (a wrapper program the go tool
# runs in place of each toolchain program: buildinfo records the
# -gcflags the wrapper was handed, never flags the wrapper itself
# injects, so a wrapper adding -N timed unoptimized code under a
# shipped-mode log line — verified go1.27.4) and -exec (a wrapper the
# go tool runs in place of the test binary: a substitute program can
# print a forged shipped-mode log line and ns/op figure that the
# post-run greps below cannot tell from a real bench). A second bench
# spelling in GO_TEST_ARGS
# (go-test or -test.* form) is likewise refused: go test takes the last
# bench pattern, so one there would time a different benchmark than
# BENCH names under this target's own header. It then refuses the two vacuous shapes:
# BENCH unset (a default -bench=. would time every benchmark in the
# package, including ones nobody asked for) and a BENCH matching no
# benchmark (go test exits 0 having timed nothing). GO_TEST_ARGS still
# passes through for -run/-count style flags, but a second -bench in it is
# refused rather than silently overriding this target's. The timed
# invocation also carries $(GO_ISA) like every other Go recipe: the
# environment refusals above cannot see a level set in the GOENV file
# (`go env -w GOAMD64=v3`), which otherwise timed wide code, printed
# its ns/op, and was refused only by the post-run grep -- after the
# figure already existed to copy. The prefix pins v1/v8.0 over the
# file (env wins over GOENV); an exported wider level still refuses
# before timing, above, and a GOENV-file GOEXPERIMENT (which an
# empty env prefix does not override) refuses from the effective
# `go env` value below, also before timing.
#   make service-bench BENCH=BenchmarkServeFind
#   make service-bench BENCH=BenchmarkServeFind GO_TEST_ARGS='-benchtime=2s'
BENCH ?=
service-bench:  ## Run one Go benchmark in shipped mode (make service-bench BENCH=BenchmarkServeFind)
	@if [ -z "$(BENCH)" ]; then \
		echo "make service-bench needs BENCH=<benchmark-name-or-regexp> (e.g. BENCH=BenchmarkServeFind)"; \
		echo "Refusing the default -bench=. so an unnamed run cannot time every benchmark."; \
		exit 1; \
	fi
	@case " $(PKG) " in \
	*" -"*|*" --"*) \
		echo "make service-bench: PKG='$(PKG)' carries a flag; PKG selects the package only, like GO_TEST_ARGS checked below."; \
		echo "Only the shipped mode is timed here; a flag in PKG is unquoted on the go test line, so it would override BENCH or time a non-shipped figure."; exit 1 ;; \
	esac
	@case "$(BENCH)" in \
	*"'"*) \
		echo "make service-bench: BENCH contains a single quote; it is spliced into the go test line inside single quotes, so a quote would break out and splice flags (e.g. -race) beside only the shipped mode timed here."; \
		echo "Name the benchmark without a quote."; exit 1 ;; \
	esac
	@case " $(BENCH) " in \
	*" Benchmark"*) ;; \
	*) echo "make service-bench: BENCH='$(BENCH)' names no benchmark (want Benchmark*); refusing to time a test or nothing."; exit 1 ;; \
	esac
	@_gta=$$(printf '%s' "$(GO_TEST_ARGS)" | tr '\t\r' '  '); \
	case " $$_gta " in \
	*" -bench "*|*" -bench="*|*" -test.bench"*|*" -benchtime"*|*" -test.benchtime"*|*" -benchmem"*|*" -test.benchmem"*|*" -race"*|*" -test.race"*|*" -asan"*|*" -test.asan"*|*" -msan"*|*" -test.msan"*|*" -cover"*|*" -test.cover"*|*" -tags "*|*" -tags="*|*" -test.tags"*|*" -buildmode="*|*" -buildmode "*|*" -cpuprofile"*|*" -test.cpuprofile"*|*" -memprofile"*|*" -test.memprofile"*|*" -mutexprofile"*|*" -test.mutexprofile"*|*" -blockprofile"*|*" -test.blockprofile"*|*" -trace"*|*" -test.trace"*|*" -coverprofile"*|*" -test.coverprofile"*|*" --bench"*|*" --race"*|*" --asan"*|*" --msan"*|*" --cover"*|*" --tags"*|*" --cpuprofile"*|*" --memprofile"*|*" --mutexprofile"*|*" --blockprofile"*|*" --trace"*|*" --buildmode"*|*" -asmflags"*|*" -test.asmflags"*|*" --asmflags"*|*" -compiler"*|*" -test.compiler"*|*" --compiler"*|*" -gccgoflags"*|*" -test.gccgoflags"*|*" --gccgoflags"*|*" -pgo"*|*" -test.pgo"*|*" --pgo"*|*" -toolexec"*|*" --toolexec"*|*" -exec "*|*" -exec="*|*" --exec"*) \
		echo "make service-bench: GO_TEST_ARGS='$(GO_TEST_ARGS)' carries -bench/-race/-asan/-msan/-cover/-tags/-cpuprofile/-memprofile/-mutexprofile/-blockprofile/-trace/-coverprofile/-buildmode/-asmflags/-compiler/-gccgoflags/-pgo/-toolexec/-exec (or a -test.* spelling); only the shipped mode is timed here."; \
		echo "Drop the flag (see 'make service-check' for the race gate); a figure from any other mode is not comparable."; exit 1 ;; \
	esac; \
	case " $$_gta " in \
	*"gcflags"*) \
		case " $$_gta " in \
		*"-N"*|*" -l"*|*"=-l"*|*" -B"*|*"=-B"*|*"=-N"*|*"spectre"*|*"checkptr"*|*"disablenil"*|*"=-d"*|*" -d"*|*"=-wb"*|*" -wb"*|*"smallframes"*|*"clobberdead"*) \
			case " $$_gta " in \
			*"-d=astdump"*|*"-d=astdump="*|*"-c="*) \
				case " $$_gta " in \
				*"-d="*"-d="*|*"=-wb"*|*" -wb"*|*"smallframes"*|*"clobberdead"*|*"spectre"*|*"disablenil"*|*"checkptr"*|*"=-N"*|*"=-l"*|*"=-B"*) \
					echo "make service-bench: GO_TEST_ARGS='$(GO_TEST_ARGS)' carries an unoptimized -gcflags spelling; only the shipped mode is timed here."; \
					exit 1 ;; \
				esac ;; \
			*) \
				echo "make service-bench: GO_TEST_ARGS='$(GO_TEST_ARGS)' carries an unoptimized -gcflags spelling; only the shipped mode is timed here."; \
				exit 1 ;; \
			esac ;; \
		esac ;; \
	esac; \
	case " $$_gta " in \
	*"ldflags"*) \
		case " $$_gta " in \
		*"linkmode=external"*|*"-extld"*) \
			echo "make service-bench: GO_TEST_ARGS='$(GO_TEST_ARGS)' carries -ldflags naming an external link; only the shipped mode is timed here."; \
			exit 1 ;; \
		esac ;; \
	esac
	@case "$(BENCHTIME)" in \
	*[!A-Za-z0-9.~]*) \
		echo "make service-bench: BENCHTIME='$(BENCHTIME)' is not a bare -benchtime value; refusing to pass it to go test."; \
		echo "Use a plain value such as BENCHTIME=10x or BENCHTIME=2s."; exit 1 ;; \
	esac
	@if [ -n "$${GOAMD64:-}" ] && [ "$${GOAMD64}" != "v1" ]; then \
		echo "make service-bench: GOAMD64=$${GOAMD64} is above the shipped level (v1); refusing to time different code."; exit 1; \
	fi
	@if [ -n "$${GOARM64:-}" ] && [ "$${GOARM64}" != "v8.0" ]; then \
		echo "make service-bench: GOARM64=$${GOARM64} is above the shipped level (v8.0); refusing to time different code."; exit 1; \
	fi
	@if [ -n "$${GOEXPERIMENT:-}" ]; then \
		echo "make service-bench: GOEXPERIMENT=$${GOEXPERIMENT} is set; shipped builds record none, so refusing to time different code."; exit 1; \
	fi
	@$(GO_CHECK)
	@$(GO_EFFECTIVE_CHECK)
	@if [ -n "$${GOFLAGS:-}" ]; then \
		echo "note: service-bench pins GOFLAGS=-mod=readonly for its own go test, so an inherited GOFLAGS (e.g. $$(printf '%s' "$${GOFLAGS}" | cut -c1-60)) does not reach the timed build"; \
	fi
	@out=$$(cd service && CGO_ENABLED=0 GOFLAGS=-mod=readonly GOTOOLCHAIN=local $(GO_ISA) go test -count=1 -v -run '^$$' -bench '$(BENCH)' -benchtime=$(if $(BENCHTIME),$(BENCHTIME),1s) $(PKG) $(GO_TEST_ARGS) 2>&1) || { echo "$$out"; exit 1; }; \
	echo "$$out"; \
	case "$$out" in \
	*"not the shipped mode"*) echo "service-bench: figure timed in a non-shipped build (see bench log above); refusing to report it as shipped"; exit 1 ;; \
	*"unknown mode"*) echo "service-bench: figure timed in a build with no recorded settings (see bench log above); refusing to report it as shipped"; exit 1 ;; \
	esac; \
	if ! printf '%s' "$$out" | grep -q 'optimized (shipped mode'; then \
		echo "service-bench: BENCH='$(BENCH)' matched no benchmark in PKG='$(PKG)', or the bench log does not name the shipped mode (nothing timed as shipped); refusing to report the figure"; exit 1; \
	fi; \
	case "$$out" in \
	*"Benchmark"*"ns/op"*) ;; \
	*) echo "service-bench: BENCH='$(BENCH)' produced no ns/op figure in PKG='$(PKG)' (nothing timed)"; exit 1 ;; \
	esac

# Go fuzz targets (service/fuzz_service_test.go, service/internal/lambdaproxy).
# `go test -fuzz` is the native tool; the Python `fuzz` target below is the
# Atheris one. FUZZER names a target (e.g. FuzzServeHTTP); FUZZ_SECONDS bounds it.
# `go test -fuzz` exits 0 with "no fuzz tests to fuzz" when FUZZER matches
# nothing, so the recipe says so and fails, as service-test-one does for a
# TEST that matched nothing: a typo must not read as a fuzzing pass.
#
# FUZZER and FUZZ_SECONDS are validated before use: both are spliced into
# the recipe, so an unquoted value containing a space (or a `;`) would
# split or inject a second flag/argument — FUZZER='FuzzHandle
# -bench=BenchmarkServeFind' would time a benchmark through the fuzz
# step, silently in the unoptimized-by-default test build. Only a bare
# fuzz-target name and a bare non-negative integer are accepted, the
# same shape service-test-one/service-bench enforce for TEST/BENCH.
service-fuzz:  ## Fuzz the Go service targets for FUZZ_SECONDS, or one via FUZZER=<name>
	@if [ -z "$(FUZZ_SECONDS)" ]; then \
		echo "make service-fuzz needs FUZZ_SECONDS=<seconds> (a bare non-negative integer, e.g. FUZZ_SECONDS=1)."; exit 1; \
	fi
	@case "$(FUZZER)" in \
		Fuzz*) ;; \
		"") ;; \
		*) echo "make service-fuzz: FUZZER='$(FUZZER)' is not a bare fuzz-target name (Fuzz...); pass one target, e.g. FUZZER=FuzzServeHTTP."; exit 1 ;; \
	esac
	@case "$(FUZZER)" in \
		*[\ \`\"\']*) echo "make service-fuzz: FUZZER='$(FUZZER)' carries whitespace or a quote; it would split or break out of the recipe. Name one bare target."; exit 1 ;; \
	esac
	@case "$(FUZZER)" in \
		*'&'*|*'|'*|*'('*|*')'*|*';'*) echo "make service-fuzz: FUZZER='$(FUZZER)' carries a shell metacharacter; it is spliced into the recipe, so name one bare target."; exit 1 ;; \
	esac
	@case "$(FUZZ_SECONDS)" in \
		*[!0-9]*) echo "make service-fuzz: FUZZ_SECONDS='$(FUZZ_SECONDS)' is not a bare non-negative integer; pass e.g. FUZZ_SECONDS=1."; exit 1 ;; \
	esac
	@$(GO_CHECK)
	@$(GO_EFFECTIVE_CHECK)
	@for t in $(if $(FUZZER),$(FUZZER),FuzzHandle FuzzServeHTTP); do \
		case $$t in FuzzHandle) d=service/internal/lambdaproxy ;; *) d=service ;; esac; \
		echo "== fuzz $$t in $$d for $(FUZZ_SECONDS)s"; \
		out=$$( ( cd $$d && GOFLAGS=-mod=readonly GOTOOLCHAIN=local $(GO_ISA) go test -run="^$$t$$" -fuzz="^$$t$$" -fuzztime=$(FUZZ_SECONDS)s . ) 2>&1 ) || { status=$$?; echo "$$out"; exit $$status; }; \
		echo "$$out"; \
		case "$$out" in *"no fuzz tests to fuzz"*) echo "service-fuzz: FUZZER='$$t' matched no fuzz test in $$d (nothing fuzzed)"; exit 1 ;; esac; \
	done

# Isolate the maintained Python 3.15 Atheris build from normal development.
# atheris lives in the `fuzz` extra, so the target asks uv for it instead of
# failing on an import the contributor has to guess at.  Naming one script
# (make fuzz FUZZER=fuzz_code_tokenize.py) is the common case while working
# on a single entry point; with no name, every fuzzer runs in turn.
FUZZERS = $(notdir $(wildcard fuzzers/fuzz_*.py))
FUZZER ?=

fuzz:  ## Fuzz every entry point for FUZZ_SECONDS, or one via FUZZER=<name> (installs the fuzz extra)
	@case "$(FUZZER)" in \
		*[!A-Za-z0-9_.-]*) echo "make fuzz: FUZZER='$(FUZZER)' is not a bare fuzzer name; it is spliced unquoted into the run line, so pass e.g. FUZZER=fuzz_code_tokenize.py."; exit 1 ;; \
	esac
	@case "$(FUZZ_SECONDS)" in \
		*[!0-9]*) echo "make fuzz: FUZZ_SECONDS='$(FUZZ_SECONDS)' is not a bare non-negative integer; pass e.g. FUZZ_SECONDS=1."; exit 1 ;; \
	esac
	@if [ -z "$(FUZZ_SECONDS)" ]; then \
		echo "make fuzz needs FUZZ_SECONDS=<seconds> (a bare non-negative integer, e.g. FUZZ_SECONDS=1)."; exit 1; \
	fi
	@if [ -z "$(if $(FUZZER),$(FUZZER),$(FUZZERS))" ]; then \
		echo "make fuzz found no fuzzers to run (fuzzers/fuzz_*.py is empty"; \
		echo "and FUZZER is unset), so it would pass having fuzzed nothing."; exit 1; \
	fi
	@if [ -n "$(FUZZER)" ] && [ ! -f "fuzzers/$(FUZZER)" ]; then \
		echo "make fuzz: fuzzers/$(FUZZER) does not exist."; \
		echo "Available fuzzers: $$(cd fuzzers && ls fuzz_*.py 2>/dev/null | tr '\n' ' ')"; \
		echo "Pass one as FUZZER=<name>.py."; exit 1; \
	fi
	@$(UV_CHECK)
	UV_PROJECT_ENVIRONMENT=.venv-fuzz $(UV_SYNC) --python 3.15.2 --locked --extra fuzz
	@for f in $(if $(FUZZER),$(FUZZER),$(FUZZERS)); do \
		echo "== fuzzers/$$f for $(FUZZ_SECONDS)s"; \
		UV_PROJECT_ENVIRONMENT=.venv-fuzz $(UV_RUN) --python 3.15.2 --extra fuzz ./fuzzers/$$f -max_total_time=$(FUZZ_SECONDS) || exit $$?; \
	done

# The order mirrors .github/workflows/tests.yml and pylint.yml: the file
# hygiene the commit gate enforces, then the static checks (cheap, fixable),
# then the suite.
check: sync  ## Run the Python gate CI runs (hygiene, ty, ruff, black, pylint, pytest), plus the commit-gate file checks
	@trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT; \
	$(MAKE) hygiene; \
	$(MAKE) types; \
	$(UV_RUN) ruff check .; \
	$(UV_RUN) black --check .; \
	$(UV_RUN) pylint resembl/ tests/ fuzzers/ benchmarks/; \
	$(MAKE) test

# The release build.  `uv build` alone is not reproducible: setuptools honors
# SOURCE_DATE_EPOCH for the wheel, but the sdist keeps the source mtimes, the
# build user's uid/gid, the member order it happened to walk and the gzip
# header's wall clock, so two runs of the same commit produce different bytes.
# The tar normalization below pins all four (reproducible-builds.org), so
# `make dist` twice from the same commit yields identical sha256 sums.
#
# The build runs in a snapshot of the committed tree, never the working
# tree: setuptools packages whatever files are present, so an untracked
# module under resembl/, an untracked (or gitignored) file under the
# sdist's grafted docs/ and tests/test_data/ trees, or an uncommitted
# edit to a shipped module all rode into the artifacts verbatim while
# the claim above said "same commit, same sums". The recipe refuses any
# such tree, naming the paths that differ, then builds the `git archive`
# of HEAD in a scratch directory, so the artifact is a function of the
# commit alone: not of leftover build output, not of a test run's
# bytecode, not of the builder's untracked files. `dist` is the only
# target that does this: a checkpointed local build of uncommitted work
# is a legitimate development loop, but a release artifact that pretends
# to be a commit must actually be one.
#
# The pathspec bias is deliberate: everything the wheel or the sdist can
# carry is checked, in both directions -- tracked edits and deletions
# (`git diff ... HEAD`), untracked files git would add, and ignored
# files a graft would still take. Files outside the pathspec (an
# untracked note at the root) cannot enter either artifact, so they do
# not block a release. Files the sdist needs but the pathspec does not
# name would fail closed here as "differs from HEAD", which the message
# spells out. `Makefile` and `.python-version` are guard inputs, not
# payload: the working tree's Makefile runs the recipe (its tar/gzip/
# wheel-rewrite normalization shapes the bytes) and `.python-version`
# is what a bare `uv build` would read, so an uncommitted edit to either
# changed the artifact while the pathspec gate passed and the claim
# "same commit, same sums" held only for the payload. Archiving them
# also puts the committed copies in the snapshot, so `dist-verify`'s
# second build executes the committed Makefile, not the editor's.
DIST_PATHSPEC := pyproject.toml build-constraints.txt MANIFEST.in README.md LICENSE NOTICE Makefile .python-version resembl docs tests
#
# `build/lib`, `build/bdist.*` and `resembl.egg-info/` in the snapshot go
# first because setuptools stages the wheel in `build/lib` and would
# otherwise zip whatever an earlier build left there: a module deleted
# from the source tree survives in the artifact until someone cleans the
# directory by hand. Only the staged-wheel rows go: the snapshot holds
# nothing else of the builder's. The sdist is unpacked under `.scratch/`
# rather than `mktemp -d`'s default, which is a tmpfs on Linux: the
# normalization of a full source tree then costs page cache, not RAM.
dist: sync  ## Build the sdist and wheel into dist/ reproducibly
	@tar --sort=name --help >/dev/null 2>&1 || { \
		echo "make dist needs GNU tar (--sort=name); on macOS install gnu-tar"; exit 1; }
	@set -e; \
	if [ -n "$${RESEMBL_DIST_SNAPSHOT:-}" ]; then \
		echo "note: RESEMBL_DIST_SNAPSHOT is set, so this dist build packs the tree in place (the dist-verify snapshot contract)"; \
		differ=; \
	elif ! git $(GIT_DIR_ARG) rev-parse --verify HEAD >/dev/null 2>&1; then \
		echo "make dist needs a git checkout with a HEAD commit to build from"; exit 1; \
	fi; \
	if [ -z "$${RESEMBL_DIST_SNAPSHOT:-}" ]; then \
		mkdir -p .scratch; guard_idx=$$(mktemp .scratch/dist-guard-XXXXXX); rm -f "$$guard_idx"; \
		GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) read-tree HEAD || exit 1; \
		differ=$$( { GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) diff --quiet HEAD -- $(DIST_PATHSPEC) || GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) diff --name-only HEAD -- $(DIST_PATHSPEC); \
			GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) ls-files --others --exclude-standard -- $(DIST_PATHSPEC); \
			GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) ls-files --others --ignored --exclude-standard -- $(DIST_PATHSPEC); } \
			| grep -v '__pycache__/' | grep -v '\.py[co]$$' || true); \
		rm -f "$$guard_idx"; \
	fi; \
	if [ -n "$$differ" ]; then \
		echo "make dist builds the committed tree. These paths differ from HEAD"; \
		echo "(edited, untracked, or ignored files the artifacts would carry):"; \
		echo "$$differ"; \
		echo "Commit, stash, or remove them, then re-run 'make dist'."; exit 1; \
	fi
	rm -rf dist
	@set -e; mkdir -p .scratch; \
	if [ -n "$${RESEMBL_DIST_SNAPSHOT:-}" ]; then \
		snap=.; \
	else \
		snap=$$(mktemp -d .scratch/dist-snap-XXXXXX); \
		umask 022; git $(GIT_DIR_ARG) archive HEAD --format=tar --output=$$snap.tar $(DIST_PATHSPEC); env -u TAR_OPTIONS tar --format=ustar -xf "$$snap.tar" -C "$$snap"; rm -f "$$snap.tar"; \
	fi; \
	trap 'if [ "$$snap" != "." ]; then rm -rf "$$snap"; fi' EXIT; \
	abs_snap=$$(cd "$$snap" && pwd); \
	cd "$$snap" && rm -rf build/lib build/bdist.* resembl.egg-info dist && \
	umask 022; \
	env -u PYTHONPATH -u PYTHONHOME -u UV_DEFAULT_INDEX -u UV_INDEX_URL -u UV_INDEX -u UV_EXTRA_INDEX_URL -u UV_FIND_LINKS -u UV_INDEX_STRATEGY -u UV_INSECURE_HOST -u UV_BUILD_CONSTRAINT -u UV_CONSTRAINT -u UV_OVERRIDE -u UV_NO_BUILD -u UV_NO_BUILD_PACKAGE -u UV_NO_BINARY -u UV_NO_BINARY_PACKAGE -u UV_NO_SOURCES -u UV_NO_SOURCES_PACKAGE -u UV_NO_BUILD_ISOLATION -u UV_REQUIRE_HASHES -u UV_NO_VERIFY_HASHES -u UV_SYSTEM_PYTHON -u UV_NO_SYSTEM_PYTHON SOURCE_DATE_EPOCH="$(SOURCE_DATE_EPOCH)" LC_ALL=C TZ=UTC UV_PYTHON=3.15.2 PYTHONHASHSEED=0 uv build --python 3.15.2 --build-constraints build-constraints.txt --require-hashes --out-dir dist; \
	cd "$(CURDIR)"; \
	for sdist in "$$abs_snap"/dist/*.tar.gz; do \
		unpack=$$(mktemp -d .scratch/sdist-XXXXXX); \
		env -u TAR_OPTIONS tar --extract --file "$$sdist" --directory "$$unpack"; \
		root=$$(ls "$$unpack"); \
		env -u TAR_OPTIONS tar --create --format=ustar --sort=name \
			--mtime="@$(SOURCE_DATE_EPOCH)" \
			--owner=0 --group=0 --numeric-owner \
			--mode='a+rX' \
			--directory "$$unpack" --file "$$sdist.tmp.tar" "$$root"; \
		env -u GZIP gzip -n -9 -c "$$sdist.tmp.tar" > "$$sdist.tmp"; \
		rm -f "$$sdist.tmp.tar"; \
		mv "$$sdist.tmp" "$$sdist"; \
		rm -rf "$$unpack"; \
	done; \
	for whl in "$$snap"/dist/*.whl; do \
		tmp=$${whl}.tmp; \
		UV_PYTHON=3.15.2 $(UV_RUN) --python 3.15.2 python -c "import sys, zipfile; src, dst = sys.argv[1], sys.argv[2]; zi = zipfile.ZipFile(src); zo = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=9); [exec('ni = zipfile.ZipInfo(i.filename, i.date_time)\nni.compress_type = i.compress_type\nni.create_system = 3\nni.create_version = i.create_version\nni.extract_version = i.extract_version\nni.internal_attr = i.internal_attr\nni.external_attr = (0o100644 << 16)\nni.flag_bits = 0\nzo.writestr(ni, zi.read(i.filename))') for i in sorted(zi.infolist(), key=lambda i: i.filename)]; zo.close(); zi.close()" "$$whl" "$$tmp"; \
		mv "$$tmp" "$$whl"; \
	done; \
	if [ "$$snap" != "." ]; then \
		mkdir -p dist; \
		mv "$$snap"/dist/*.whl "$$snap"/dist/*.tar.gz dist/; \
	fi

# Proves the claim above instead of asserting it: build twice, compare.  The
# second build gets no help from the first: `uv build` keeps no artifact cache
# and `dist` removes the output directory, so nothing but the source tree
# carries over, which is exactly what the comparison has to measure.  It
# builds the committed tree under a second scratch root, at a different
# absolute path than the first: a build path baked into an artifact
# (bytecode `co_filename` is the known carrier) changes the bytes only
# when the path changes, so the same-directory rebuild this replaces
# could never see one.  `sha256sum` is coreutils; macOS ships
# `shasum -a 256` instead.  Each recipe line is its own shell, so the choice is
# repeated rather than exported.  The sums sit under `.scratch/`, the
# repository's scratch directory, so a failed comparison leaves nothing behind
# in the tree a contributor would have to notice and delete.
# The second build runs with RESEMBL_DIST_SNAPSHOT set (and
# GIT_CEILING_DIRECTORIES at the snapshot's parent, so no git command in
# it discovers the parent repository). The archived snapshot has no
# .git of its own: nested under .scratch/ inside the real worktree, an
# unmarked build would borrow the parent repo -- its guard would report
# every archived file as untracked-differing, and its `git archive`
# step would re-archive the parent tree instead of packing the
# snapshot. The marker tells `dist` to pack the tree in place, and the
# ceiling keeps the epoch derivation honest (no parent HEAD to borrow);
# dist-verify passes SOURCE_DATE_EPOCH explicitly so the stamps match
# the first build's. It also names this tree's repository through
# DIST_GIT_DIR (resolved below as the `--git-dir` of the first tree), so
# its `dist` guards and archives against the commit it archived -- the
# tree being built as the work tree -- not against whatever repository
# an ancestor walk finds (none, outside a checkout; a parent
# checkout's, inside one).
dist-verify:  ## Build dist/ twice, compare bytes and the whole installed set against the declared deliverables
	@$(UV_CHECK)
	@$(MAKE) --no-print-directory dist
	@# Declared deliverables, checked exactly (not a name pattern): the wheel
	@# is resembl/ plus its dist-info metadata, nothing at any other top
	@# level; the sdist carries the documented install/example material and
	@# no service/ tree. A new file under resembl/ must be declared here in
	@# the same change, so a stray artifact cannot ride the wheel in.
	@$(UV_RUN) python -c "import glob,pathlib,tarfile,zipfile; whls=sorted(glob.glob('dist/*.whl')); assert len(whls)==1, whls; names=zipfile.ZipFile(whls[0]).namelist(); tops={n.split('/')[0] for n in names}; assert tops=={'resembl', names[0].split('/')[0]}, sorted(tops); have={n for n in names if n.startswith('resembl/')}; want={str(q) for q in pathlib.Path('resembl').iterdir() if q.is_file()}; assert have==want, (sorted(have-want), sorted(want-have)); sd=sorted(glob.glob('dist/*.tar.gz')); assert len(sd)==1, sd; sn=tarfile.open(sd[0]).getnames(); assert not any('/service/' in n for n in sn), 'service/ leaked into sdist'; bad=[n for n in sn+names if '__pycache__' in n or n.endswith('.pyc') or n.endswith('.pyo')]; assert not bad, ('bytecode leaked into artifact', bad[:3]); print('dist contents ok', len(names), len(sn))"
	@mkdir -p .scratch
	@if command -v sha256sum >/dev/null 2>&1; then \
		sha256sum dist/* > .scratch/dist-first.sha256; \
	else \
		shasum -a 256 dist/* > .scratch/dist-first.sha256; \
	fi
	@set -e; mkdir -p .scratch; \
	second=$$(mktemp -d .scratch/dist-second-XXXXXX); \
	trap 'rm -rf "$$second"' EXIT; \
	second_git_dir=$$(git rev-parse --absolute-git-dir) || { echo "dist-verify needs a git checkout to name for its second build"; exit 1; }; \
	git $(GIT_DIR_ARG) archive HEAD --format=tar --output=$$second.tar; env -u TAR_OPTIONS tar --format=ustar -xf "$$second.tar" -C "$$second"; rm -f "$$second.tar"; \
	if [ -n "$(strip $(findstring n,$(filter-out --%,$(MAKEFLAGS))))" ]; then \
		echo "make -n dist-verify: second build at $$second (dry run, not built)"; \
	else \
			RESEMBL_DIST_SNAPSHOT=1 GIT_CEILING_DIRECTORIES="$$(dirname "$$(cd "$$second" && pwd)")" $(MAKE) --no-print-directory -C "$$second" dist DIST_GIT_DIR="$$second_git_dir" SOURCE_DATE_EPOCH="$(SOURCE_DATE_EPOCH)"; \
		cp "$$second"/dist/*.whl "$$second"/dist/*.tar.gz dist/; \
	fi; \
	rm -rf "$$second"; trap - EXIT
	@if command -v sha256sum >/dev/null 2>&1; then \
		sha256sum --check .scratch/dist-first.sha256; \
	else \
		shasum -a 256 --check .scratch/dist-first.sha256; \
	fi
	@rm -f .scratch/dist-first.sha256

# The release inventory, exported by uv from the hash-pinned uv.lock rather
# than read back out of the built wheel, so it describes what the lock resolves
# to whether or not anything has been packed.  Same command the SBOM workflow
# runs, so the file a maintainer inspects before tagging is the file the
# release carries.  uv is the only tool involved: a third-party SBOM generator
# would be another dependency to keep current to answer a question the build
# tool already answers.
#
# It lands in build/ rather than dist/ because `dist` starts by removing that
# directory, and an inventory a release is assessed with should not be deleted
# by the next `make dist`.  Both are gitignored build output.
#
# `uv export` stamps a random `serialNumber` UUID and the wall-clock
# `metadata.timestamp` on every run, so two runs of the same lockfile differ
# in those two fields.  Normalizing them to a deterministic value — the
# commit-time SOURCE_DATE_EPOCH and a UUID derived from the lockfile digest —
# makes the inventory reproducible like the sdist/wheel: same commit, same
# bytes, so a maintainer can diff two releases' SBOMs for a real dependency
# change instead of a fresh UUID on every run. The normalization writes
# the JSON and its trailing newline in one open and then chmods to 644:
# the previous two-open form (`json.dump` to `open(p,'w')`, then
# `open(p,'a')` for the newline) leaked the builder's umask into the
# file mode and, if the second open failed, left an unterminated file
# that still parsed; a bare `umask 022` prefix does not fix the mode
# either, because `open(p,'w')` on an existing file truncates it and
# keeps the mode it already has.
sbom: sync  ## Write build/sbom.cdx.json, the CycloneDX 1.5 inventory of the runtime dependencies
	@mkdir -p build
	env -u PYTHONPATH -u PYTHONHOME -u UV_DEFAULT_INDEX -u UV_INDEX_URL -u UV_INDEX -u UV_EXTRA_INDEX_URL -u UV_FIND_LINKS -u UV_INDEX_STRATEGY -u UV_INSECURE_HOST -u UV_BUILD_CONSTRAINT -u UV_CONSTRAINT -u UV_OVERRIDE -u UV_NO_BUILD -u UV_NO_BUILD_PACKAGE -u UV_NO_BINARY -u UV_NO_BINARY_PACKAGE -u UV_NO_SOURCES -u UV_NO_SOURCES_PACKAGE -u UV_NO_BUILD_ISOLATION -u UV_REQUIRE_HASHES -u UV_NO_VERIFY_HASHES -u UV_SYSTEM_PYTHON -u UV_NO_SYSTEM_PYTHON uv export --frozen --preview-features sbom-export --format cyclonedx1.5 \
		--no-dev --python 3.15.2 --quiet --output-file build/sbom.cdx.json
	@SOURCE_DATE_EPOCH="$(SOURCE_DATE_EPOCH)" $(UV_RUN) python -c "import json, uuid, hashlib, os; from datetime import datetime, timezone; p='build/sbom.cdx.json'; d=json.load(open(p)); e=int(__import__('os').environ.get('SOURCE_DATE_EPOCH','0')); d['metadata']['timestamp']=datetime.fromtimestamp(e, tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); d['serialNumber']='urn:uuid:'+str(uuid.UUID(hex=hashlib.sha256(open('uv.lock','rb').read()).hexdigest()[:32])); f=open(p,'w'); json.dump(d, f, indent=2, sort_keys=True); f.write(chr(10)); f.close(); os.chmod(p, 0o644)"
	@echo "wrote build/sbom.cdx.json"
