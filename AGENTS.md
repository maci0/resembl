# Agent rules: resembl

Scope: commands, conventions and invariants for changing this repository.
`CONTRIBUTING.md` is the human-facing narrative guide; when the two
disagree, the commands here are the ones that are exercised.

## Environment

Defaults to Python 3.15.2; Python 3.14+ remains supported. Requires uv
0.12.13 or newer; CI installs uv 0.13.10.
On macOS, install Homebrew `make` (GNU Make 4.4, the series CI checks) and prepend `$(brew --prefix make)/libexec/gnubin`
to `PATH`; Apple's old Make ignores the recipe shell flags. CI does this too.
`pyproject.toml` sets the floor under `[tool.uv] required-version` (a floor,
not a pin, because Dependabot's `uv` ecosystem regenerates `uv.lock` with its
own uv release), so an older uv fails at the first command instead of after it
has rewritten the lockfile.

```bash
make install   # uv sync --locked --extra dev, then the git hooks; same as CI
```

`uv.lock` is the source of truth. Never hand-edit it; only `uv add` / `uv lock`
write it. The hooks run `uv run --locked`, so a check that needs a re-resolution
fails instead of silently rewriting the lockfile under the contributor; plain
`uv run` re-resolves whenever `pyproject.toml` has drifted and then gates the
code against a lockfile nobody else has. The `Makefile` checks the lock once, in
`sync` (`uv sync --locked`, which `install`, `check` and the release targets
depend on), and runs every other command with `uv run --frozen --extra dev`,
which installs from `uv.lock` without re-checking it (the `Makefile` header
says why; the `--extra dev` keeps a clean clone's `make test`/`make lint`
working without a prior `make install`, since every tool they run lives in
the dev extra).

## Quality gates

The pre-commit hooks run over the project rather than the staged files
(`pass_filenames: false` on the four local hooks):

| Hook   | Command            | Scope                      |
| ------ | ------------------ | -------------------------- |
| black  | `uv run --locked --extra dev black .`   | project                    |
| ruff   | `uv run --locked --extra dev ruff check --fix --exit-non-zero-on-fix` | project |
| ty  | `uv run --locked --extra dev ty check --error-on-warning` | `include` in `pyproject.toml` |
| pylint | `uv run --locked --extra dev pylint`    | `resembl/ tests/ fuzzers/ benchmarks/` |

The same config also runs three mirror hooks: `check-yaml`,
`end-of-file-fixer` and `trailing-whitespace`. No CI workflow runs them, so
`make hygiene` reproduces the two that touch repository files and `make check`
runs it first. `check-yaml` stays hook-only: workflows are validated by CI
running them. `make hygiene` also parses every `.github/**/*.yml` and
`.pre-commit-config.yaml` (via the dev extra's PyYAML), so a workflow that
does not parse fails locally instead of only on the runner.

The hooks run **no tests**. Before handing work over, run the full gate
yourself:

```bash
make check                         # hygiene, ty, ruff, black --check, pylint, pytest
make coverage                      # the same pytest-cov invocation the codecov workflow runs
```

`service/` is a separate Go module (the experimental query service) and is not
part of `make check`; `make service-check` runs gofmt (with `-s`),
`go vet`
(including a vet cross-compile for windows/darwin/js/wasip1),
`go test -race` and both binary builds there, and the `Go service` workflow
runs the same target. `make service-test-one TEST=<name>` runs one Go test
without `-race` for the edit loop. Run
it for any change under `service/`, and for a change to `/find-pinned`,
`/runtime-generation`, `resembl/pinned_snapshot.py` or
`resembl/runtime_attestation.py`, whose tests also drive the Go tests.

Coverage may rise, never fall; CI reports the number to Codecov from
`.github/workflows/coverage.yml`, so that file is the ratchet's record, not a
local threshold.

`make check` covers the source tree, not the artifacts. The `Build` workflow
(`.github/workflows/build.yml`) is what covers those: it runs
`make dist-verify`, so the sdist and the wheel are built twice and must be
byte-identical, then installs each into a throwaway environment and runs
`resembl --help`. Run `make dist-verify` locally when a change touches
`pyproject.toml`'s packaging, the package's data files, or anything the
wheel's contents depend on; no other gate would notice. A change to the
dependency graph wants `make sbom` as well, which writes the CycloneDX 1.5
inventory of the runtime graph that the `SBOM` workflow uploads as a
30-day artifact on `main` and on `v*` tags; it is `uv export`, so the
SBOM and the lockfile cannot disagree.

`tests/test_pg_integration.py` and `tests/test_mysql_integration.py` skip
themselves unless `RESEMBL_TEST_PG_URL` / `RESEMBL_TEST_MYSQL_URL` are set, so
the commands above cover less than CI does. A change touching either dialect
needs `make db-test` against real servers before it is handed over.

Never silence a finding to get a gate green: fix the code, or scope a single
inline `# noqa` / `# pylint: disable=` that names why. The global `disable` list
in `pyproject.toml` is for checks owned by another tool or blocked by a
deliberate convention; do not extend it to quiet a one-off.

## Tests

TDD: write the failing test first and watch it fail for the right reason. A
test drives the real entry point and asserts shipped output (stdout, a JSON
field, a written file). Re-doing the logic inside the test, feeding it a
finished result, or asserting only exit code 0 is not a test. Do not delete a
test to make a suite pass; change it so it still asserts the behavior.

`tests/conftest.py` removes `RESEMBL_DATABASE_URL` and `DATABASE_URL` and points
`RESEMBL_CONFIG_DIR` and `RESEMBL_CACHE_DIR` at a per-session temporary
directory, so the suite never touches a developer's own database or config. A
test sets the database it uses; a CLI child inherits that environment.

Fuzzers live in `fuzzers/`; `make fuzz` runs each for `FUZZ_SECONDS` (60 by
default), uses an isolated `.venv-fuzz` on Python 3.15.2, and asks uv for the
`fuzz` extra itself. The qualified wheel is Atheris 3.1.0+relumea.2 for
CPython 3.15 normal GIL on Linux x86_64, with GLIBC 2.38 and GLIBCXX 3.4.32.
Other 3.15 tuples and Python 3.16 resolve the published sdist and are not
qualified builds. Python below 3.15 keeps upstream Atheris:

```bash
make fuzz FUZZER=fuzz_code_tokenize.py
```

A crash writes `crash-<hash>` in the repository root; attach it to the bug
report.

## Branches and commits

Trunk-based: commit straight to `main` in small, verified, self-contained
commits; `main` stays releasable at every commit. Branch only for work that must
not land yet (a risky or long-running change, or one awaiting review), merge it
by fast-forward and delete the branch.

Conventional Commits v1.0.0, one type per commit, description in the
imperative, lowercase, no trailing period:

```
fix: answer 400 with one JSON error envelope on the serve endpoints
```

Allowed types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `perf`,
`ci`, `build`, `chore`. A breaking change carries a `!` after the type/scope
in the subject (`fix(server)!: ...`), which is what release-drafter's
autolabeler reads to resolve the next major; a `BREAKING CHANGE:` footer
alone leaves the version on a patch. `.pre-commit-config.yaml`
carries a header explaining why the hooks run through `uv run` rather than
pinned mirror hooks; keep that reasoning in sync with any change there.

## Function naming

`noun_verb` or `noun_noun_verb`, so the name states the object before the
action.

- `db_verb` for the database as a whole (`db_clean`, `db_reindex`, `db_merge`)
- `snippet_verb` for one snippet (`snippet_add`, `snippet_delete`)
- `snippet_name_verb` for a snippet's names (`snippet_name_add`)

## Documentation

Untested code is broken; an undocumented feature is incomplete. A change
touches the matching docs in the same change:

- Docstrings on every new module, class and function (purpose, arguments,
  returns).
- `README.md` when installation, a core concept, or basic usage changes. A new
  flag also lands in the tool's own `--help`.
- The relevant file in `docs/` (`api_reference.md`, `http_api.md`,
  `flowcharts.md`, `custom_database.md`, `user_stories.md`, `tutorial.md`,
  `man.md`, `restore.md`, `THREAT_MODEL.md`).
- `CHANGELOG.md` under `## [Unreleased]`, grouped `Added` / `Changed` /
  `Fixed`, written for a consumer: what changed for you, and the migration step
  for anything breaking.

Decisions are recorded by kind:

- **PRD**: product requirements, what to build and why (problem, requirements,
  acceptance).
- **RFC**: request for comments, the technical proposal, circulated before the
  decision locks. A decision still being made is an RFC, never a "proposed
  ADR".
- **ADR**: a decision already made (Context, Decision, Consequences), in
  `docs/adr/`, indexed in `docs/adr/README.md`. A reversal is a new ADR that
  supersedes the old one; an accepted record is amended only for provable
  factual drift, never rewritten in place.

## Invariants

Non-obvious, and cheap to break without noticing:

- `resembl/minhash.py` is a vendored, bit-compatible MinHash. `datasketch` is a
  test oracle only: never import it from package code. The oracle tests pin
  `scheme="legacy"`, a 2.0-only keyword, so the `datasketch>=2,<3` floor in
  `pyproject.toml` must not be lowered or uncapped. The vendored pieces and
  `resembl/lsh.py`'s band slicing derive from MIT-licensed datasketch, so
  `NOTICE` carries that grant and is listed in `license-files`; any new
  vendored or derived third-party code adds its notice to `NOTICE` in the same
  change, or nothing downstream can trace the grant.
- The `pygments>=2.21.0` floor clears CVE-2026-4539; `pylint>=4` is required
  because the tree is adapted to pylint 4's checks, including the two mutable
  module-level singletons in `resembl/database.py` and `resembl/scoring.py` that
  are scope-disabled inline. Lowering either floor makes CI fail.
- CLI commands import heavy modules lazily on use; the package is import-light
  by design, so do not hoist those imports to module scope.
- `resembl/__init__.py` resolves exports through a lazy `__getattr__` (PEP 562)
  so `import resembl` stays cheap. A new public symbol goes in `__all__` and in
  the `CORE_EXPORTS` or `MODEL_EXPORTS` set it dispatches through, never at
  module top level. `resembl/core.py` and
  `resembl/models.py` keep re-export blocks for external compatibility; treat
  them as the compatibility surface, not as the internal call path.

## Dependencies

Check the standard library and the existing dependency set first; a dependency
is a permanent upkeep and security cost. Open an issue before adding one.
Record it with uv, never by editing `pyproject.toml` by hand:

```bash
uv add <package-name>              # runtime
uv add --optional dev <package-name>  # development only
```

`uv pip install` touches only the environment, so a dependency added that way
never reaches `pyproject.toml` or the lockfile and is invisible to every other
contributor.

## Releasing

A release is a maintainer's one `release X.Y.Z` commit on `main`, followed by
tag `vX.Y.Z`; the tag is
what the published version is taken from. SemVer decides the
number: a removed or renamed public export, a changed signature, default,
stored format (fingerprint, database, cache) or `serve` response, or a raised
minimum Python version, is major; a new command, flag or config field is
minor; anything else is a patch. Any `**Breaking:**` bullet in `[Unreleased]`
makes the release a major whatever the commit subjects say: the drafter's
autolabeler reads subjects only, so a break committed without a `!` labels as
`fix` and the draft proposes a patch, and the changelog notes are the
authority that overrides it. The same commit turns `[Unreleased]` into
`## [X.Y.Z] - YYYY-MM-DD` and bumps `version` in `pyproject.toml`, then
`uv lock` (the lockfile records the project's own version) and the
supported-versions table in `SECURITY.md`; `tests/test_changelog.py` holds the
manifest, the sections, the break markers and that table to each other. Verify
`uv run --frozen --extra dev pytest` green and a wheel that answers `resembl --help` before
tagging; the `Build` workflow runs both halves of that on the tag before it is
cut. Publish the bytes that workflow attested (`attest` job), since an
attestation over artifacts nobody published proves nothing to a consumer.
The artifacts come from `make dist`, never a bare `uv build`: it pins the build
clock to the commit's `SOURCE_DATE_EPOCH` and normalizes the sdist archive
metadata, so the same commit always produces the same bytes. `make
dist-verify` builds twice and compares the sha256 sums.
Push the tag, then confirm the published version imports and runs. A
published version is immutable: something wrong means a new patch, never a
re-upload.

## Python type checking

Use `ty` for local Python type checking. Run `uv run --frozen --extra dev ty check` from the project root (the pinned `ty==1.3.0` in the dev extra; `make types` wraps the same command).
