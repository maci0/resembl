# Contributing to resembl

Complements `AGENTS.md` (agent rules); when the two disagree, the commands
in `AGENTS.md` are the ones exercised.

## Part 1: How we work
Bug reports, feature proposals, documentation fixes and code changes are all welcome. This guide covers setup, the quality gates, and how a change gets reviewed and released.

### Principles
resembl is a command-line tool that should stay reliable, easy to use, and maintainable for years. Four rules follow from that:

- **Users first.** A feature, fix, or decision must solve a problem that someone running resembl has.
- **Easy to contribute to.** Setup is one command, every gate runs locally, and the rules are written down here.
- **Tested and documented.** A change ships with its tests and the docs it affects, so the next contributor can read what it does.
- **Small changes.** One well-defined pull request reviews faster and breaks less than a large one.

## Part 2: Set up your development environment

### Prerequisites
Install:

- Git
- Python 3.15.2 for normal development (Python 3.14+ remains supported for consumers)
- uv 0.14.0 or newer; CI installs uv 0.14.0. `pyproject.toml` sets the minimum under `required-version`, so an older uv fails at the first uv command rather than after rewriting `uv.lock`.
- GNU Make, which drives the commands below (`make install`, `make check`, `make fuzz`). Every Makefile target prints the `uv` command it wraps, and setup and the full gate have make-free equivalents (Part 2, step 4), so nothing here needs `make`. On macOS, install Homebrew `make` (GNU Make 4.4, the series CI checks) and prepend `$(brew --prefix make)/libexec/gnubin` to `PATH`; the system's old Make ignores recipe shell flags. Windows has no `make` by default: run the commands under the make-free equivalents, or install `make` (Chocolatey, WSL, or `winget install GnuWin32.Make`).
- Go 1.27 or newer, only for a change under `service/` (`make service-check`): the version is `service/go.mod`'s, CI installs 1.27.4, and the Makefile names it up front instead of letting `go` refuse go.mod mid-run. A Python-only change never needs it.

### One-time setup
Every contributor gets the same environment from the lockfile:

1.  **Fork the repository**
    On the resembl GitHub page, click the "Fork" button in the top-right corner. This creates a copy of the project under your GitHub account.

2.  **Clone your fork**
    Replace `YOUR-USERNAME` with your GitHub username.
    ```bash
    git clone git@github.com:YOUR-USERNAME/resembl.git
    ```

3.  **Go to the project directory**
    ```bash
    cd resembl
    ```
4.  **Install the development environment**
    This creates `.venv` from `.python-version` and `uv.lock`, then installs the Git hooks. Both steps are exactly what CI runs, in one command:
    ```bash
    make install
    ```
    Activate the environment. Do this in every new terminal session.
    ```bash
    source .venv/bin/activate
    ```
    On Windows, use `.venv\Scripts\Activate.ps1` (PowerShell) or `.venv\Scripts\activate.bat` (cmd.exe). The manual equivalent, if you would rather not use `make`, is:
    ```bash
    uv sync --locked --extra dev
    uv run --frozen --extra dev pre-commit install
    ```
    `uv sync --locked` creates `.venv` itself, so `uv venv` beforehand is not needed. Every locked artifact is hash-pinned, so the install is reproducible and verified, matching what CI runs. The pre-commit hooks run `black`, `ruff`, `ty` and `pylint` on each commit, so you see a failure at commit time and not in review. The same make-free rule covers the full gate (`make check` is hygiene, `ty`, `ruff`, `black --check`, `pylint`, then `pytest`; `make hygiene` needs `git` on PATH) and the fast loop (`make format`, `make lint`, `make types`):
    ```bash
    uv run --frozen --extra dev ty check --error-on-warning
    uv run --frozen --extra dev ruff check .
    uv run --frozen --extra dev black --check .
    uv run --frozen --extra dev pylint resembl/ tests/ fuzzers/ benchmarks/
    uv run --frozen --extra dev pytest -q
    ```
    That block is every `make check` step except `make hygiene`'s trailing-whitespace and final-newline scans, which are POSIX shell over the `git ls-files` list and have no make-free spelling, plus its YAML-parse step, which is:
    ```bash
    uv run --frozen --extra dev python -c "import glob, yaml; [yaml.safe_load(open(f)) for f in sorted(glob.glob('.github/**/*.yml', recursive=True) + glob.glob('.github/**/*.yaml', recursive=True) + ['.pre-commit-config.yaml'])]"
    ```
    Without `make`, the whitespace/newline scans are covered only at commit time by the `trailing-whitespace` and `end-of-file-fixer` hooks, so a make-free contributor learns of them from a refused commit rather than from the gate above. `uv run` resolves the right interpreter from `.python-version`, so no activated venv is required.
 

## Part 3: Make a change

### Find or create an issue
Track all work in the GitHub Issues tab, so that two people do not work on the same thing and nobody spends time on a change that does not fit the project.

- **New contributors.** Start with an issue tagged `good first issue`. These are usually small, well-defined tasks.
- **All contributors.** Before you start a new feature, a significant refactor, or a complex bug fix, check whether an issue exists. If not, open one and agree on the approach with the maintainers before writing code.

### Create a branch
Trunk-based: commit straight to `main` in small, verified, self-contained
commits; `main` stays releasable at every commit. Branch only for work that
must not land yet (a risky or long-running change, or one awaiting review),
merge it by fast-forward and delete the branch. Name a branch like this:

```bash
# General format: git checkout -b <type>/<issue-number>-short-description
# Example for a new feature:
git checkout -b feat/123-add-json-output

# Example for a bug fix:
git checkout -b fix/145-handle-api-errors
```
The name holds the Conventional Commit type and the issue number.

### Write code and tests
resembl is developed test-first.

- **Test-driven development (TDD).** We strongly encourage TDD.
    - For a new feature, write a failing test that captures its requirements before you implement it.
    - For a bug fix, first write a test that reproduces the bug. The test passes when the fix works.

- **Run the tests locally.** This command runs the full test suite:
    ```bash
    uv run --frozen --extra dev pytest
    ```
    The pre-commit hooks run formatting, linting, and type checks, but no tests. Run the entire suite before you submit your work.

    The full suite takes several minutes. While editing, run only what you touched:
    ```bash
    uv run --frozen --extra dev pytest tests/test_cli.py                                    # one file
    uv run --frozen --extra dev pytest tests/test_cli.py -k config_set                      # by name
    uv run --frozen --extra dev pytest tests/test_cli.py::TestCLIConfig::test_config_unset  # one test
    make test PYTEST_ARGS="tests/test_cli.py -k config_set"                     # same, via the Makefile
    make test-one TEST=tests/test_cli.py                                        # one file, via the Makefile
    make test-one TEST=tests/test_cli.py::TestCLIConfig::test_config_unset      # one test, via the Makefile
    ```
    The microbenchmarks in `tests/test_bench.py` are disabled by default (`--benchmark-disable` in `pyproject.toml`), so they never run in the plain suite. Run them explicitly:
    ```bash
    make bench
    ```
    `make help` lists every target: `help`, `sync`, `install`, `format`, `lint`, `types`, `hygiene`, `test`, `test-one`, `bench`, `benchmarks`, `coverage`, `db-test`, `backup`, `backup-drill`, `backup-restore-drill`, `service-check`, `service-test-one`, `service-bench`, `service-fuzz`, `fuzz`, `check`, `dist`, `dist-verify`, `sbom`.

- **Database integration tests.** `tests/test_pg_integration.py` and `tests/test_mysql_integration.py` skip themselves unless `RESEMBL_TEST_PG_URL` and `RESEMBL_TEST_MYSQL_URL` are set, so the suite is green without a database server. CI sets both and runs them, which means a local `uv run --frozen --extra dev pytest` covers strictly less than CI. If your change touches the PostgreSQL or MySQL dialects, point the variables at your own servers and run those two modules:
    ```bash
    RESEMBL_TEST_PG_URL=postgresql+pg8000://user:pass@host/db \
    RESEMBL_TEST_MYSQL_URL=mysql+pymysql://user:pass@host/db \
    make db-test
    ```
    `make check` prints a note naming the skipped modules when either variable is unset, so you can see the gap.

- **Platforms.** The test suite runs on `ubuntu-26.04`, `macos-15` and `windows-2025`, so CI tests the portability the docs claim: path separators and Windows-reserved filenames in `export`, `spawn` process pools, `msvcrt` config locking, text-mode line endings, and the `os.replace` port-file publication. Output that a user consumes (CSV records, exported `.asm` and YARA files) is written with LF on every platform, so a diff between two exports is a real change and not a line-ending one.
- **Check test coverage.** This project uses `pytest-cov` for line-level coverage measurement:
    ```bash
    make coverage
    ```
    This runs the test suite under coverage.py and reports the coverage per file, with the uncovered lines named. The Code Coverage workflow runs the same command, so the local number and the one Codecov stores come from the same invocation. It writes `build/coverage.xml` for the upload. Your change should keep or raise the coverage percentage.

- **Fuzzers.** The fuzzers in `fuzzers/` look for bugs and crashes in core, security-sensitive functions. They use the `atheris` engine, and you can run them locally.

    The qualified wheel is Atheris 3.1.0+relumea.2 for CPython 3.15 normal GIL on Linux x86_64. It needs GLIBC 2.38 and GLIBCXX 3.4.32. Free-threading, PyPy, ARM, macOS, Windows, and Python 3.16 are not qualified and resolve the published sdist instead of that wheel. Python below 3.15 keeps upstream Atheris. Fuzzing uses Python 3.15.2 in its own `.venv-fuzz`, preserving the normal development environment. Atheris is an optional dependency in the `fuzz` extra. `uv run` syncs the environment to the lockfile before it runs, so name the extra on the command that runs the fuzzer:
    ```bash
    UV_PROJECT_ENVIRONMENT=.venv-fuzz uv run --python 3.15.2 --frozen --extra fuzz ./fuzzers/fuzz_code_tokenize.py
    ```
    The fuzzer runs until you stop it with `Ctrl+C` or it finds a crash. To run it for a fixed duration, use the `-max_total_time` flag:
    ```bash
    UV_PROJECT_ENVIRONMENT=.venv-fuzz uv run --python 3.15.2 --frozen --extra fuzz ./fuzzers/fuzz_code_tokenize.py -max_total_time=60
    ```
    When the fuzzer finds a crash, it stops and writes the input that caused it to a `crash-<hash>` file in the root directory. Include this file in the bug report.

    `make fuzz` wraps the same command: it runs every script in `fuzzers/` for `FUZZ_SECONDS` (60 by default) and asks uv for the `fuzz` extra itself, so it needs no separate sync step. Pass one script to fuzz only that entry point:
    ```bash
    make fuzz FUZZER=fuzz_code_tokenize.py FUZZ_SECONDS=300
    ```

- **Code style and quality.** Before each commit, the pre-commit hooks run `black` for formatting, `ruff` and `pylint` for linting, and `ty` for static type checking. You do not need to run these tools yourself. If a hook fails, the commit stops and the error says what to fix. Fix it and commit again.

### Commit your changes
Stage your changes and commit them. The commit runs the pre-commit hooks.

```bash
git add .
git commit
```
The next section gives the required format of the commit message.

## Part 4: Standards and conventions

### Commit messages
Commit messages follow the Conventional Commits specification v1.0.0. The release drafter reads them to draft the changelog and to choose the next version number.

A commit message has this structure:
```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```
- **Type** (required) is a noun that names the category of change. The table below lists the allowed types.
- **Scope** (optional) is a noun in parentheses that names the part of the codebase affected (e.g., `(parser)`, `(api)`, `(auth)`).
- **Description** (required) is a short summary of the change in the imperative mood. It starts with a lowercase letter and has no period at the end.
- **Body** (optional) explains what changed and why. A blank line separates it from the description.
- **Footer** (optional) references issue numbers (e.g., `Fixes #123`) or marks a breaking change. A blank line separates it from the body.

You MUST mark a change that breaks backward compatibility, in one of two ways:
1.  Append a `!` after the type/scope (e.g., `feat(api)!:`).
2.  Include a `BREAKING CHANGE:` section in the footer.

Examples:

A simple fix:
```
fix: resolve issue with form submission not triggering validation
```
A new feature with a scope:
```
feat(lang): add polish language support
```
A commit with a body and footer:
```
docs: add auth service instructions to README

The previous documentation was missing key steps for configuring
the authentication service, leading to confusion for new users.
This update provides a step-by-step guide.

Closes #78
```
A breaking change:
```
refactor(auth)!: overhaul token generation mechanism

The token generation logic is updated to use JWTs instead of
the previous opaque strings. This improves security and statelessness.

BREAKING CHANGE: The format of authentication tokens has changed.
All clients will need to be updated to handle JWTs.
```
### Function names

Function names follow a `noun_verb` or `noun_noun_verb` pattern, so the name states the object first and then the action.

- `db_verb` is for functions that operate on the database as a whole (e.g., `db_clean`, `db_reindex`).
- `snippet_verb` is for functions that operate on individual snippets (e.g., `snippet_add`, `snippet_delete`).
- `snippet_name_verb` is for functions that manage the names of a snippet (e.g., `snippet_name_add`).

### Conventional Commit types
Use only these types, because the release automation reads them.  

| Type     | Title                | Description                                                  | When to Use                                            |
| :------- | :------------------- | :----------------------------------------------------------- | :----------------------------------------------------- |
| `feat`   | Features             | A new feature for the user.                                  | When you add a new functionality.                      |
| `fix`    | Bug Fixes            | A bug fix for the user.                                      | When you fix a bug.                                    |
| `docs`   | Documentation        | Changes to the documentation only.                           | When you add or update README, docstrings, etc.        |
| `style`  | Styles               | Formatting, missing semi-colons, etc.                        | Code style changes that do not affect the logic.       |
| `refactor`| Code Refactoring     | A code change that neither fixes a bug nor adds a feature.   | When you improve the code structure without changing behavior. |
| `test`   | Tests                | Adding missing tests or correcting existing tests.           | When you add or modify tests.                          |
| `perf`   | Performance          | A code change that improves performance.                     | When you make the code faster or more efficient.       |
| `ci`     | Continuous Integration| Changes to CI configuration files and scripts.               | When you modify GitHub Actions, etc.                   |
| `build`  | Build System         | Changes that affect the build system or external dependencies. | When you modify `pyproject.toml`, Dockerfiles, etc.    |
| `chore`  | Chores               | Other changes that don't modify `src` or `test` files.       | For maintenance tasks like releasing a new version.    |

### Documentation is required
Untested code is broken, and an undocumented feature is incomplete. A change that affects users, developers, or behavior updates the documentation in the same change:

- **Docstrings.** Every new module, class, and function has a docstring that explains its purpose, arguments, and return values.
- **README.md.** Update it if your change affects installation, core concepts, or basic usage.
- **Project documentation.** Update the files in `docs/` that describe the changed features or workflows, such as `user_stories.md` or `flowcharts.md`.
- **Changelog.** Add a consumer-facing entry to `CHANGELOG.md` under `## [Unreleased]`, grouped `Added` / `Changed` / `Fixed`, with the migration step for anything breaking. The Release Drafter draft does not replace it: the release commit turns `[Unreleased]` into the version's notes (Part 6).

### Dependencies
Every dependency is a long-term maintenance cost and a security risk. Add one only when it does something that cannot reasonably be done without it.

- **Check first.** See whether the standard library or an existing dependency can do the job.
- **Discuss it.** Open an issue about its purpose, benefits, and alternatives before you add it.
- **Add it with uv.** Do not edit `pyproject.toml` by hand.
    ```bash
    # For a runtime dependency
    uv add <package-name>

    # For a development-only dependency (lands in [project.optional-dependencies].dev)
    uv add --optional dev <package-name>
    ```
`uv add` records the dependency in `pyproject.toml` and the lockfile, so every contributor gets the same build. `uv pip install` changes only the virtual environment.

## Part 5: Submit your contribution

### Prepare the pull request
Before you open a pull request:

1.  **Run what CI runs.** `make check` runs the file-hygiene checks the pre-commit hooks enforce, then ty, ruff, black, pylint, and the test suite. That covers the Python pull-request pipeline (`tests.yml`, `pylint.yml`) and the commit gate, so a green run means the commit will not be refused and the Python checks will not fail after the push. It does not run the Go gate (`make service-check`, below) or the artifact gate (`make dist-verify`, for packaging changes); those stay separate targets.
    ```bash
    make check
    ```
    A change under `service/` (the experimental Go query service) also needs `make service-check`, which needs Go 1.27 or newer; the `Go service` workflow runs it. For one Go test while editing, `make service-test-one TEST=<name> PKG=<pkg>` runs it without `-race`; the race run stays the gate.
2.  **Update your branch.** Rebase it on the latest `resembl` main branch to
    avoid merge conflicts.
    ```bash
    # Fetch the latest changes from the remote
    git fetch origin

    # Rebase your branch on top of the latest main
    git rebase origin/main
    ```

3.  **Push your branch** to your fork on GitHub.
    ```bash
    git push --force-with-lease origin feat/123-add-json-output
    ```
### Open the pull request

- Use a short title in the format of your main commit message.
- Describe what the change does and why it is needed.
- Add a line like `Closes #123`. It links the PR to the issue and closes the issue when the PR is merged.
- Read your own changes in the "Files Changed" tab before you submit.

### Review
- **Automated checks.** GitHub Actions runs the full CI pipeline when you open the pull request. It runs the test suite on Linux, in the one job that has the PostgreSQL and MySQL services, and again on macOS and Windows, where the two integration modules skip themselves. It runs the lint, type, and style checks (Python 3.14 compatibility and the default Python 3.15 runtime are tested) and builds the release artifacts twice to confirm that the two builds are byte-identical. The PR cannot be merged if these checks fail.
- **Human review.** A maintainer reviews the code for correctness, architecture, and the project standards.
- **Feedback.** Reviewers often request changes. Answer in the discussion and push new commits to your branch; the pull request updates automatically.
- **Merge.** The pull request is merged when all automated checks pass and a maintainer has approved it.

## Part 6: Releasing
Releases are cut by a maintainer from `main`. Every release is a single `release X.Y.Z` commit, followed by a tag `vX.Y.Z`; the tag is what the published version is taken from.

1. **Pick the number from the diff.** resembl follows [Semantic Versioning](https://semver.org/). A change that removes or renames a public export, changes a signature, a default, a stored format (fingerprint, database, cache) or the `serve` HTTP responses, or raises the minimum Python version, is a major. A new command, flag or config field is a minor. Everything else is a patch. The release-drafter draft follows the same rule: a `!` after the type/scope in the commit subject (`fix(server)!: refuse a request that would rebuild the served index`) resolves to the next major, never to a patch. The autolabeler reads commit subjects only, so a `BREAKING CHANGE:` footer on its own does not move the version: write the `!` in the subject and keep the footer for the reader.

   A break committed before the `!` was a convention still resolves nothing: the drafter reads the subjects that exist, and a break whose subject lacks the marker labels as `fix` or `refactor`, so the draft proposes a patch under a release that removes public names. For those, the `**Breaking:**` bullets in `[Unreleased]` are the authority, and they are the whole decision: any one of them makes the next release a major. `tests/test_changelog.py` reads the markers back out of the written section and fails before the tag does, so a wrong number does not reach the release.
2. **Write the notes for a consumer.** Turn the `[Unreleased]` section of `CHANGELOG.md` into a `## [X.Y.Z] - YYYY-MM-DD` section, grouped as `### Added` / `### Changed` / `### Fixed`, with the migration step spelled out for anything breaking. A note is consumer-facing: what changed for you, not the commit hash. A name that is removed belongs in the notes with its replacement, even when nothing else calls it: a public export a consumer imported is the one removal they cannot discover from a traceback.
3. **Bump `pyproject.toml`.** `version = "X.Y.Z"`, in the same commit, plus the tag link reference at the foot of the changelog. `uv lock` follows, because the lockfile records the project's own version.
4. **Update the support policy.** In `SECURITY.md`, move the `yes` row of the supported-versions table to the new line and correct the sentence that names the current release. Without this step `SECURITY.md` names an old line as the supported one. `tests/test_changelog.py` holds both to the manifest version.
5. **Verify, then tag.** `uv run --frozen --extra dev pytest` green, plus `make dist` and an install of the wheel that answers `resembl --help` and one `resembl find` run. `make dist` writes `dist/resembl-X.Y.Z.tar.gz` and `dist/resembl-X.Y.Z-py3-none-any.whl`: the build clock comes from the commit's `SOURCE_DATE_EPOCH`, and the sdist is re-tarred with sorted members, a fixed mtime, root ownership and a name-free gzip, so two builds of the same commit are byte-identical. `make dist-verify` builds twice and fails unless the sha256 sums match, which is the check to run if you change anything in the packaging. `make sbom` writes `build/sbom.cdx.json`, the CycloneDX 1.5 inventory of the runtime dependency graph taken from `uv.lock`; the `SBOM` workflow runs that same target on a push to `main` and on every tag. Both halves of the dist run are also CI, in the `Build` workflow: it builds twice, then installs the wheel and the sdist into throwaway environments and runs `resembl --help`, so CI catches a packaging change that breaks the install even when the test suite passes.
6. **Publish, then check the artifact.** Push the tag, publish, and confirm the published version imports and runs. A published version is immutable: if something is wrong, cut a new patch. Never re-upload over an existing version. Pushing the tag also starts the `attest` job in the `Build` workflow, which records a Sigstore-backed provenance attestation for the sdist and the wheel; `gh attestation verify resembl-X.Y.Z-py3-none-any.whl --repo maci0/resembl` checks a downloaded artifact against it. Publish the artifacts that job attested, so the attestation names the bytes a consumer received.

Nothing reaches a release without a changelog entry. If a change cannot be described for a consumer in one bullet, it is not ready to ship.
