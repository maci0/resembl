# Contributing to resembl

Complements `AGENTS.md` (agent rules); when the two disagree, the commands
in `AGENTS.md` are the ones exercised.

## Part 1: How We Work
Bug reports, feature proposals, documentation fixes and code changes are all welcome. This guide covers setup, the quality gates, and how a change gets reviewed and released.

### Principles
resembl is a command-line tool meant to stay reliable, easy to use, and maintainable for years. Four rules follow from that:

- **Users first:** a feature, fix, or decision earns its place by solving a problem someone running resembl has.
- **Easy to contribute to:** setup is one command, every gate runs locally, and the rules are written down here.
- **Tested and documented:** a change ships with its tests and the docs it affects, so the next contributor can read what it does.
- **Small changes:** one well-defined pull request reviews faster and breaks less than a large one.

## Part 2: Getting Started: Your Development Environment
A one-time setup that gets the resembl codebase running on your machine.

### Prerequisites
Install:

- Git
- Python 3.15.2 for normal development (Python 3.14+ remains supported for consumers)
- uv 0.12.13 or newer; CI installs uv 0.13.10. `pyproject.toml` sets the minimum under `required-version`, so an older uv fails at the first uv command rather than after rewriting `uv.lock`.
- GNU Make, which drives the commands below (`make install`, `make check`, `make fuzz`). Every Makefile target prints the `uv` command it wraps, and setup and the full gate have make-free equivalents (Part 2, step 4), so nothing here is only reachable through `make`. On macOS, install Homebrew `make` (GNU Make 4.4, the series CI checks) and prepend `$(brew --prefix make)/libexec/gnubin` to `PATH`; the system's old Make ignores recipe shell flags. Windows has no `make` by default: run the commands under the make-free equivalents, or install `make` (Chocolatey, WSL, or `winget install GnuWin32.Make`).
- Go 1.27 or newer, only for a change under `service/` (`make service-check`): the version is `service/go.mod`'s, CI installs 1.27.4, and the Makefile names it up front instead of letting `go` refuse go.mod mid-run. A Python-only change never needs it.

### One-Time Setup
Every contributor gets the same environment from the lockfile:

1.  **Fork the Repository**
    Navigate to the resembl GitHub repository and click the "Fork" button in the top-right corner. This creates a personal copy of the project under your GitHub account.

2.  **Clone Your Fork**
    Clone your forked repository to your local machine. Replace `YOUR-USERNAME` with your actual GitHub username.
    ```bash
    git clone git@github.com:YOUR-USERNAME/resembl.git
    ```

3.  **Navigate to the Project Directory**
    ```bash
    cd resembl
    ```
4.  **Install the Development Environment**
    This creates `.venv` from `.python-version` and `uv.lock`, then installs the Git hooks. Both steps are exactly what CI runs, in one command:
    ```bash
    make install
    ```
    Activate the environment. You will need to do this every time you open a new terminal session to work on the project.
    ```bash
    source .venv/bin/activate
    ```
    On Windows, use `.venv\Scripts\Activate.ps1` (PowerShell) or `.venv\Scripts\activate.bat` (cmd.exe). The manual equivalent, if you would rather not use `make`, is:
    ```bash
    uv sync --locked --extra dev
    uv run --frozen --extra dev pre-commit install
    ```
    `uv sync --locked` creates `.venv` itself, so `uv venv` beforehand is not needed. Every locked artifact is hash-pinned, so the install is reproducible and verified, matching what CI runs. The pre-commit hooks run `black`, `ruff`, `ty` and `pylint` on each commit, so a hook failure is a fix-and-commit-again, not a surprise at review time. The same make-free rule covers the full gate (`make check` is hygiene, `ty`, `ruff`, `black --check`, `pylint`, then `pytest`; `make hygiene` needs `git` on PATH) and the fast loop (`make format`, `make lint`, `make types`):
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
 

## Part 3: The Development Lifecycle
Once your environment is set up, you are ready to start contributing. This section outlines the typical workflow for making a change to resembl.

### Find or Create an Issue
All work should be tracked via the GitHub Issues tab. This practice encourages communication and prevents multiple people from working on the same thing or effort being wasted on a change that doesn't align with the project's direction.  

- **For New Contributors:** A great place to start is by looking for issues tagged with `good first issue`. These are typically well-defined, smaller tasks that are perfect for getting familiar with the codebase and contribution process.  
- **For All Contributors:** Before starting work on a new feature, a significant refactor, or a complex bug fix, check if an issue already exists. If not, open a new one to discuss the proposed change with the maintainers. Agree on the approach there before writing code.

### Create a Branch
Trunk-based: commit straight to `main` in small, verified, self-contained
commits; `main` stays releasable at every commit. Branch only for work that
must not land yet (a risky or long-running change, or one awaiting review),
merge it by fast-forward and delete the branch. When you branch, use a
descriptive naming convention to keep the repository organized:

```bash
# General format: git checkout -b <type>/<issue-number>-short-description
# Example for a new feature:
git checkout -b feat/123-add-json-output

# Example for a bug fix:
git checkout -b fix/145-handle-api-errors
```
This convention, which incorporates the Conventional Commit type and the issue
number, provides valuable context at a glance.

### Write Code, Write Tests
resembl is developed test-first.

- **Test-Driven Development (TDD):** We strongly encourage TDD.
    - For new features, write a failing test that captures the feature's requirements before you implement the feature itself.
    - For bug fixes, first write a test that reproduces the bug. This verifies the bug's existence and provides a clear signal when the fix is working correctly.

- **Run Tests Locally:** You can run the full test suite at any time with the following command:
    ```bash
    uv run --frozen --extra dev pytest
    ```
    The pre-commit hooks run formatting, linting, and type checks, but no tests, so it is good practice to run the entire suite before submitting your work to catch any unintended side effects.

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

- **Database Integration Tests:** `tests/test_pg_integration.py` and `tests/test_mysql_integration.py` skip themselves unless `RESEMBL_TEST_PG_URL` and `RESEMBL_TEST_MYSQL_URL` are set, so the suite is green without a database server. CI sets both and runs them, which means a local `uv run --frozen --extra dev pytest` covers strictly less than CI. If your change touches the PostgreSQL or MySQL dialects, point the variables at your own servers and run those two modules:
    ```bash
    RESEMBL_TEST_PG_URL=postgresql+pg8000://user:pass@host/db \
    RESEMBL_TEST_MYSQL_URL=mysql+pymysql://user:pass@host/db \
    make db-test
    ```
    `make check` prints a note naming the skipped modules when either variable is unset, so the gap is never silent.

- **Platforms:** the test suite runs on `ubuntu-26.04`, `macos-15` and `windows-2025`, so the portability surface the docs claim (path separators and Windows-reserved filenames in `export`, `spawn` process pools, `msvcrt` config locking, text-mode line endings, the `os.replace` port-file publication) is exercised rather than assumed. A change that only works on the machine you wrote it on fails here, not in a user's report. Output that a user consumes (CSV records, exported `.asm` and YARA files) is written with LF on every platform, so a diff between two exports is a real change and not a line-ending one.
- **Check Test Coverage:** To ensure that your changes are well-tested, you can generate a test coverage report. This project uses `pytest-cov` for line-level coverage measurement.
    ```bash
    make coverage
    ```
    This runs the test suite under coverage.py, which measures how much of the codebase is exercised by the tests and reports coverage per file, with the uncovered lines named, when the run finishes. It is the command the Code Coverage workflow runs, so the local number and the one Codecov stores come from the same invocation, and it writes `build/coverage.xml` for the upload. Aim to maintain or increase the coverage percentage with your contributions.

- **Running Fuzzers:** This project uses fuzz testing to find bugs and crashes in core, security-sensitive functions. The fuzzers are located in the `fuzzers/` directory and are built on the `atheris` engine. You can run them locally to test for issues.

    The qualified wheel is Atheris 3.1.0+relumea.2 for CPython 3.15 normal GIL on Linux x86_64. It needs GLIBC 2.38 and GLIBCXX 3.4.32. Free-threading, PyPy, ARM, macOS, Windows, and Python 3.16 are not qualified and resolve the published sdist instead of that wheel. Python below 3.15 keeps upstream Atheris. Fuzzing uses Python 3.15.2 in its own `.venv-fuzz`, preserving the normal development environment. Atheris is an optional dependency in the `fuzz` extra, and `uv run` brings the environment in line with the lockfile before it runs, so the extra has to be named on the invocation that runs the fuzzer:
    ```bash
    UV_PROJECT_ENVIRONMENT=.venv-fuzz uv run --python 3.15.2 --frozen --extra fuzz ./fuzzers/fuzz_code_tokenize.py
    ```
    The fuzzer will run indefinitely until you stop it manually (with `Ctrl+C`) or until it finds a crash. To run it for a fixed duration, use the `-max_total_time` flag:
    ```bash
    UV_PROJECT_ENVIRONMENT=.venv-fuzz uv run --python 3.15.2 --frozen --extra fuzz ./fuzzers/fuzz_code_tokenize.py -max_total_time=60
    ```
    If a crash is found, the fuzzer will stop and create a `crash-<hash>` file in the root directory containing the input that caused the failure. This file is needed for debugging and should be included in any bug report.

    `make fuzz` wraps the same command: it runs every script in `fuzzers/` for `FUZZ_SECONDS` (60 by default) and asks uv for the `fuzz` extra itself, so there is no separate sync step to remember. Pass one script to fuzz only that entry point:
    ```bash
    make fuzz FUZZER=fuzz_code_tokenize.py FUZZ_SECONDS=300
    ```

- **Code Style and Quality:** As configured during setup, our pre-commit hooks will automatically run `black` for formatting, `ruff` and `pylint` for linting, and `ty` for static type checking before each commit. You do not need to run these tools manually. If a hook fails, the commit will be aborted, and you will see an error message indicating what needs to be fixed. Correct the issue and attempt the commit again.  

### Commit Your Changes
Once your code and tests are ready, stage your changes and commit them. This action will trigger the pre-commit hooks.

```bash
git add .
git commit
```
The commit message itself is part of your contribution and must follow a specific format, as detailed in the next section.

## Part 4: Quality, Standards, and Conventions
The standards every change is held to.

### Commit Message Guidelines: The Conventional Commits Standard
To maintain a clear, navigable, and machine-readable Git history, resembl strictly adheres to the Conventional Commits specification v1.0.0. This is not just for aesthetic reasons; a structured commit history allows us to automate changelog generation and semantic versioning, which is critical for project maintenance.  

A commit message must be structured as follows:
```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```
- **Type:** A noun that describes the category of change. This is mandatory. See the table below for allowed types.
- **Scope (Optional):** A noun in parentheses that provides a contextual clue about what part of the codebase is affected (e.g., `(parser)`, `(api)`, `(auth)`).
- **Description:** A concise, imperative-mood summary of the change, starting with a lowercase letter and without a period at the end.
- **Body (Optional):** A more detailed explanation of the change, focusing on the "what" and "why." It should be separated from the description by a blank line.
- **Footer (Optional):** Used for referencing issue numbers (e.g., `Fixes #123`) or indicating breaking changes. It should be separated from the body by a blank line.

**Breaking Changes:** A change that breaks backward compatibility MUST be indicated. This can be done in two ways:
1.  Append a `!` after the type/scope (e.g., `feat(api)!:`).
2.  Include a `BREAKING CHANGE:` section in the footer.  

**Examples:**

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
### Function Naming Conventions

To improve readability and consistency, function names should follow a `noun_verb` or `noun_noun_verb` pattern. This convention makes it clear what object the function operates on and what action it performs.

- **`db_verb`**: For functions that operate on the database as a whole (e.g., `db_clean`, `db_reindex`).
- **`snippet_verb`**: For functions that operate on individual snippets (e.g., `snippet_add`, `snippet_delete`).
- **`snippet_name_verb`**: For functions that manage the names of a snippet (e.g., `snippet_name_add`).

This consistent structure helps developers quickly understand the purpose of a function just by its name.

### Conventional Commit Types
Use the following table as a reference for choosing the correct commit type. Sticking to these types is essential for our automation tools.  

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

### Documentation is Not Optional
In this project, untested code is considered broken, and an undocumented feature is considered incomplete. Any change that affects users, developers, or the system's behavior must be accompanied by corresponding documentation updates.  

This includes:

- **Docstrings:** All new modules, classes, and functions must have clear, concise docstrings explaining their purpose, arguments, and return values.
- **README.md:** Update this file if your change affects installation, core concepts, or basic usage.
- **Project Documentation:** Update the relevant files in the `docs/` directory, such as `user_stories.md` or `flowcharts.md`, to reflect any changes to features or workflows.
- **Changelog:** Add a consumer-facing entry to `CHANGELOG.md` under `## [Unreleased]`, grouped `Added` / `Changed` / `Fixed`, with the migration step for anything breaking. The Release Drafter draft does not replace it: the release commit turns `[Unreleased]` into the version's notes (Part 6).

### Managing Dependencies
Dependencies represent a long-term maintenance cost and security liability. Therefore, they should be added sparingly and only when they provide significant value that cannot be reasonably achieved otherwise.

- **Principle of Parsimony:** Before adding a new dependency, consider if the functionality can be implemented with the existing toolset.
- **Discussion First:** If you believe a new dependency is necessary, open an issue first to discuss its purpose, benefits, and potential alternatives with the maintainers.
- **Adding a Dependency:** If a new dependency is approved, add it to the project using uv. Do not manually edit `pyproject.toml`.
    ```bash
    # For a runtime dependency
    uv add <package-name>

    # For a development-only dependency (lands in [project.optional-dependencies].dev)
    uv add --optional dev <package-name>
    ```
Unlike `uv pip install`, which only touches the virtual environment, `uv add` records the dependency in `pyproject.toml` and the lockfile, guaranteeing reproducible builds for all contributors.

## Part 5: Submitting Your Contribution
This final part walks you through the process of getting your work reviewed and merged into the project.

### Preparing Your Pull Request
Before opening a pull request, run through this checklist.

1.  **Run Everything CI Runs:** `make check` runs the file-hygiene checks the pre-commit hooks enforce, then ty, ruff, black, pylint, and the test suite. That covers the Python pull-request pipeline (`tests.yml`, `pylint.yml`) and the commit gate, so a green run means the commit will not be refused and the Python checks will not fail after the push. It does not run the Go gate (`make service-check`, below) or the artifact gate (`make dist-verify`, for packaging changes); those stay separate targets.
    ```bash
    make check
    ```
    A change under `service/` (the experimental Go query service) also needs `make service-check`, which needs Go 1.27 or newer; the `Go service` workflow runs it. For one Go test while editing, `make service-test-one TEST=<name> PKG=<pkg>` runs it without `-race`; the race run stays the gate.
2.  **Update Your Branch:** Make sure your branch is up-to-date with the
    latest changes from the `resembl` main branch. This helps avoid merge
    conflicts.
    ```bash
    # Fetch the latest changes from the remote
    git fetch origin

    # Rebase your branch on top of the latest main
    git rebase origin/main
    ```

3.  **Push Your Branch:** Push your changes to your fork on GitHub.
    ```bash
    git push --force-with-lease origin feat/123-add-json-output
    ```
### Opening the Pull Request
You are now ready to open a pull request on GitHub.

- **Clear Title:** The pull request title should be clear and concise. It's good practice to use the format of your primary commit message.
- **Detailed Description:** Describe your change to the maintainers.
- **Link the Issue:** Make sure to include a line like `Closes #123` in the description. This will automatically link the PR to the issue and close the issue when the PR is merged.
- **Summarize the "What" and "Why":** Briefly describe what the change does and why it's necessary.
- **Self-Review:** Before submitting, click on the "Files Changed" tab and review your own changes one last time. This is a great way to catch typos or small mistakes.

### The Review Process
Once your pull request is submitted, it will go through a review process. Here is what to expect:

- **Automated Checks:** As soon as you open the pull request, GitHub Actions will automatically run our full CI pipeline. This includes running the test suite on Linux, the one job that carries the two PostgreSQL and MySQL services, and a second portability job on macOS and Windows, where those two integration modules skip themselves, lint, type, and style checks (Python 3.14 compatibility and the default Python 3.15 runtime are tested), and building the release artifacts twice to confirm the two builds are byte-identical. The PR cannot be merged if these checks fail.
- **Human Review:** A project maintainer will review your code for correctness, architectural soundness, and adherence to project standards.
- **Responding to Feedback:** It is common for reviewers to request changes. This is a normal and healthy part of the collaborative process. Engage in the discussion and address the feedback by pushing new commits to your branch. The pull request will update automatically.
- **Approval and Merge:** Once all automated checks are passing and a maintainer has approved the changes, your pull request will be merged.

## Part 6: Releasing
Releases are cut by a maintainer from `main`. Every release is a single `release X.Y.Z` commit, followed by a tag `vX.Y.Z`; the tag is what the published version is taken from.

1. **Pick the number from the diff.** resembl follows [Semantic Versioning](https://semver.org/). A change that removes or renames a public export, changes a signature, a default, a stored format (fingerprint, database, cache) or the `serve` HTTP responses, or raises the minimum Python version, is a major. A new command, flag or config field is a minor. Everything else is a patch. The release-drafter draft follows the same rule: a `!` after the type/scope in the commit subject (`fix(server)!: refuse a request that would rebuild the served index`) resolves to the next major, never to a patch. The autolabeler reads commit subjects only, so a `BREAKING CHANGE:` footer on its own does not move the version: write the `!` in the subject and keep the footer for the reader.

   A break committed before the `!` was a convention still resolves nothing: the drafter reads the subjects that exist, and a break whose subject lacks the marker labels as `fix` or `refactor`, so the draft proposes a patch under a release that removes public names. For those, the `**Breaking:**` bullets in `[Unreleased]` are the authority, and they are the whole decision: any one of them makes the next release a major. `tests/test_changelog.py` reads the markers back out of the written section and fails before the tag does, so the number cannot be quietly wrong.
2. **Write the notes for a consumer.** Turn the `[Unreleased]` section of `CHANGELOG.md` into a `## [X.Y.Z] - YYYY-MM-DD` section, grouped as `### Added` / `### Changed` / `### Fixed`, with the migration step spelled out for anything breaking. A note is consumer-facing: what changed for you, not the commit hash. A name that is removed belongs in the notes with its replacement, even when nothing else calls it: a public export a consumer imported is the one removal they cannot discover from a traceback.
3. **Bump `pyproject.toml`.** `version = "X.Y.Z"`, in the same commit, plus the tag link reference at the foot of the changelog. `uv lock` follows, because the lockfile records the project's own version.
4. **Update the support policy.** In `SECURITY.md`, move the `yes` row of the supported-versions table to the new line and correct the sentence that names the current release. Without it the project tells a reporter that the line it just abandoned is the supported one, which is the one question that document exists to answer. `tests/test_changelog.py` holds both to the manifest version.
5. **Verify, then tag.** `uv run --frozen --extra dev pytest` green, plus `make dist` and an install of the wheel that answers `resembl --help` and one `resembl find` run. `make dist` writes `dist/resembl-X.Y.Z.tar.gz` and `dist/resembl-X.Y.Z-py3-none-any.whl`: the build clock comes from the commit's `SOURCE_DATE_EPOCH`, and the sdist is re-tarred with sorted members, a fixed mtime, root ownership and a name-free gzip, so two builds of the same commit are byte-identical. `make dist-verify` builds twice and fails unless the sha256 sums match, which is the check to run if you change anything in the packaging. `make sbom` writes `build/sbom.cdx.json`, the CycloneDX 1.5 inventory of the runtime dependency graph taken from `uv.lock`; the `SBOM` workflow runs that same target on a push to `main` and on every tag. Both halves of the dist run are also CI, in the `Build` workflow: it builds twice, then installs the wheel and the sdist into throwaway environments and runs `resembl --help`, so a packaging change that breaks the install cannot reach `main` on the strength of the test suite alone.
6. **Publish, then check the artifact.** Push the tag, publish, and confirm the published version imports and runs. A published version is immutable: if something is wrong, cut a new patch. Never re-upload over an existing version. Pushing the tag also starts the `attest` job in the `Build` workflow, which records a Sigstore-backed provenance attestation for the sdist and the wheel; `gh attestation verify resembl-X.Y.Z-py3-none-any.whl --repo maci0/resembl` checks a downloaded artifact against it. Publish the artifacts that job attested, so the attestation names the bytes a consumer actually received.

Nothing reaches a release without a changelog entry. If a change cannot be described for a consumer in one bullet, it is not ready to ship.
