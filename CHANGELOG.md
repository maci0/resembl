# Changelog

All notable user-visible changes to resembl are recorded here.  The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [9.0.2] - 2026-12-29

### Changed

- The README states the measurements and their conditions without the history of
  the code. Headings and link names in the documentation are in sentence case.
- `find` and `resembl-find` end with what they ranked: "Showing the top 12 of 24
  candidates by hybrid score (0 to 100)." They said "12 matches from 24
  candidates", but the search ranks the candidates and tests none of them.
- `compare` shows how the hybrid score is made: "Estimated Jaccard" and "Indel
  similarity" with their weights. Control flow and shared tokens stand apart,
  because they are no part of the score. The label "Levenshtein" was wrong. The
  JSON keys are the same.
- The questions of `export`, `export-yara`, `backup`, `restore` and `collection
  delete` name the files and say what is replaced, deleted or kept. `restore`
  names the database that it replaces, and `backup` says that it deletes all but
  the newest `--keep` backups.
- `add`, `name add`, `name remove`, `tag add` and `tag remove` say what changed:
  "Added name 'setmem' to 8337da238231." They printed every name or tag of the
  snippet. `add` tells a new snippet from a new name of a stored one.
- `import` counts "Files processed", "Snippets added" and "Names added" apart, and
  prints an average for two or more files. Its progress bar goes away at the end.

### Fixed

- `verify-backup` prints one error line with the file, SQLite's reason and the
  next step when a backup fails, with `--quiet` too. `--quiet` hid the reason of
  the exit status.
- `find` with `--threshold 0` and no result no longer advises a lower threshold.
  The error for a wrong `--threshold` states both limits: "at least 0 and less
  than 0.99".
- `find` in an empty database does not say that it builds the search index.
- The help and the schema of `--format` and `--output` say which one takes
  precedence and what `auto` and `text` print.
- `find`, `find-batch`, `search` and `verify` in an empty database say "No
  snippets" and how to add one, as `list` does. The searches advised a lower
  threshold or a shorter pattern, and `verify` warned of old fingerprints.
- On a narrow terminal `resembl-find` keeps its table inside the width, and its
  messages and the questions of `resembl` break between words. Below 72 columns
  the help prints the text of an option under its name. It cut long names, such
  as `--no-normalization`. A usage line breaks between words at 40 columns.
- `config set` says that a value must be a number or a whole number. It named the
  Python type.
- `verify-backup --max-age-days` prints the age and the limit in days. It printed
  the name of the parameter, "exceeds max_age_days=7".
- `make service-check` prints the output of a failing `go test`, saves it in
  `build/junit-go.json` and names the failed tests at the end. It stopped with
  "Error 1" and no reason.
- Two tests of the Go service hold the order of the replies they compare. They
  used sleeps of a millisecond, which a busy CI runner reordered.
- `resembl serve` reads the body of a request that it refuses before it closes
  the connection. It closed at once when the client had asked for
  `Connection: close`, so a client on Windows could see a reset in place of the
  answer.

## [9.0.1] - 2026-12-28

### Changed

- The README's mascot has a version for GitHub's dark page, where its name
  could not be read, and no gray box. The badges share one style, the benchmark
  table keeps a number and its unit together, and code blocks name their
  language. It says when a search rebuilds the index. It said that a search
  never does.
- Only the job that writes the draft release has write access to the repository;
  the job that notes a skipped fork had it too. `uv run` in the workflows builds
  no package (`--no-build`).
- SonarCloud knows which files are tests, fuzzers and benchmarks
  (`.sonarcloud.properties`). It rated them as product code, and 93% of the
  duplicated lines it counted were theirs.

### Fixed

- A finished command leaves its rows in the SQLite database file. In 9.0.0 a
  command in a terminal ended without closing the database: a copy of the `.db`
  file alone, taken after it, can lack the newest rows. They are in the
  `<db>-wal` file beside it and nothing is lost; resembl and SQLite read both.
  Before you copy the file of a 9.0.0 database, run a command of 9.0.1 that
  reads it, such as `resembl stats`, or
  `sqlite3 <db> 'PRAGMA wal_checkpoint(TRUNCATE)'`, while no `resembl serve`
  uses it. `resembl backup` copies every row, in 9.0.0 too.
- A log message is one line. A name, a path or what SQLite says about a damaged
  backup could contain a line break and so add a line that reads as a record of
  its own. Control characters are written as escapes (`\n`, `\x1b`).

## [9.0.0] - 2026-12-27

### Changed

- Vulnerabilities can be reported privately: GitHub's private vulnerability
  reporting is enabled on the repository, and `SECURITY.md` and the threat model
  say so.
- The minimum uv is 0.14.0 (was 0.12.13), and CI installs 0.14.0.
- The `verify` warnings and issues (also in its JSON output and in the return
  value of `db_verify`) use a semicolon where they had a dash, and so does the
  log warning for a backup directory on the live database's filesystem. Update a
  script that compares the full text.
- The help of `import`, `find-batch`, `verify` and `collection show` is shorter,
  and the README, the contributor guide and the Go service README are rewritten
  in plain language.
- The README describes the text score as what the code computes, the normalized
  Indel similarity of `rapidfuzz.fuzz.ratio`. The name `levenshtein` in the API
  and the output is unchanged.
- **Breaking:** `resembl.theme` no longer has `ACCENT`, `SCORE_STRONG`,
  `SCORE_WEAK` and `score_color`. The CLI prints scores without a color, because
  a score is no proof that two snippets are identical.
- Green stays reserved for byte-identical code, so no result, title, frame,
  progress bar or help page is green. An error label is red, and a warning label
  has the warning color of the shared palette, which reads on a black and on a
  white background.
- Text output is plain columns with a bold or gray label and no boxes. A table
  on a terminal has one line under its head. Redirected output has no lines and
  no box characters.
- `compare` prints the names joined with commas, the scores with their scale and
  a plain diff. `show` prints the code without a background. Both print code that
  was typed on one line without the blank after each `;`.
- Durations print as `0.6 ms`, `7 ms`, `2.2 s` or `2 min 5 s`. A figure that
  could not be measured is left out.
- `find` and `resembl-find` end in one line: `3 matches from 5 candidates.`, or
  `No similar snippet found. Try a lower --threshold.` `find-batch` prints each
  query on one line.
- `list --range 10-30` numbers its rows 11 to 30, as the full list does. The
  help says that the first number is the count of skipped rows.
- `rm` asks with the short checksum and the names of the snippet.
- `collection remove`, `config unset`, `name` and `tag` say when there was nothing
  to change: `Snippet 8337da238231 already has the name memset.`
- `resembl` without a command prints the same help as `resembl --help`.
- On a terminal, `resembl-find` prints the columns of `find`. Its redirected
  lines are unchanged. Its error and warning labels look like those of `resembl`.
- On a terminal, log records print as plain messages without a timestamp and a
  logger name. The warning about a backup on the disk of the database is one
  sentence that names `--backup-dir`. With `-v`, in `serve` and in redirected
  output, the log format is unchanged.
- Usage errors name the command whose `--help` explains the options. The help
  pages group the commands by task and state each default.

### Fixed

- `stats` counts the vocabulary over the whole code of the sampled snippets. It
  read only the first character of each snippet, so `vocabulary_size` was far too
  small, also in the JSON output and in `db_stats`.
- `collection show` with an unknown name prints an error and exits with 1, as the
  manual says for a missing collection. It exited with 0. JSON and CSV output keep
  the empty document and exit code 0.
- `collection delete` checks that the collection exists before it asks and before
  it writes a backup.
- `find-batch` prints brackets in a query without a backslash.
- The error for a fixed `--tz` offset ends in one period.

## [8.1.0] - 2026-12-17

### Changed

- CI installs uv 0.13.15; the dev extra moves to ruff 0.17.7 and ty 1.4.0.

## [8.0.1] - 2026-12-13

### Fixed

- Preserve forced color in redirected help on Windows and honor `--no-color`.
- Close temporary database handles before cleanup and exercise native build settings in portability tests.

## [8.0.0] - 2026-12-12

### Fixed

- `snippet.names` and `snippet.tags` are now enforced as JSON string
  lists at the database level (`ck_snippet_names`/`ck_snippet_tags`
  require a valid JSON array of strings on every backend). Previously a
  hand-edited or buggy row could store non-JSON text that passed the
  old non-empty check and then crashed every later read of that row.
  A database carrying such a row now refuses the constraint migration
  loudly instead of silently blessing it; remove or repair the corrupt
  row (its `names`/`tags` must be a JSON string list) and re-run.
- Adding a snippet now publishes its fingerprint-population stamps in
  the same transaction as the snippet row and its LSH buckets. A crash
  between the row commit and the separate stamp commit could leave a
  mixed-format population stamped clean, so `find` never healed it and
  foreign-format snippets stayed invisible until a manual
  `reindex --force`.

- The pytest and Go-service CI jobs now name in their job logs the
  suites they skip: every `tests.yml`/`coverage.yml` job names the
  `--benchmark-disable` microbenchmarks it runs untimed (no CI job
  times `tests/test_bench.py`; `make bench` is local), and the
  `service.yml` job names the two real-engine Go tests it skips
  without `RESEMBL_TEST_ENGINE_URL` (a `tests.yml`/`coverage` run
  with Go proves them). A green job no longer reads as covering
  work it never ran.
- `make dist` can no longer report success on a half-built sdist:
  its tar normalization ran `tar | gzip`, and on a shell without
  `pipefail` (dash) a failing `tar` still left a valid, empty
  gzip archive, so `make dist` moved it over the shipped sdist
  and exited 0. The tar and gzip steps now run sequentially, and
  the `git archive` snapshot steps are de-piped the same way (via
  `--output` files) for the same reason.
- The Go collection guard now fails, not skips, when no `go` is on
  `PATH`: a green local run on a go-less machine read as proving
  every declared Go test collected while the guard ran nowhere
  (CI installs the pinned Go in every pytest job, so this is a
  broken local environment, the DuckDB shape). The shared
  `SKIP_NOTES` trap names its refusal beside the attestation half's
  skip in both the absent and old-Go shapes, and the
  `tests.yml` portability legs now name the PostgreSQL/MySQL
  suites they skip on macOS/Windows in the job log (they run on
  the Linux test job).
- Merging a database ("merge") no longer copies empty aliases or tags
  from a source row into the destination: a source storing `[""]` (or a
  whitespace-only entry) passes the JSON-list shape check but no writer
  ever produces it, so it is now dropped on both merge paths instead of
  leaving an unreachable empty primary name or tag stored. The
  fingerprint stamp setters likewise refuse a non-integer value with
  `TypeError` instead of persisting a stamp the readers parse as unset
  (which forced a reindex on every find).
- The reserved-prefix export stem test now pins the 200-byte budget
  the production fix enforces (`con.<padding>` truncates with the
  prefix byte reserved), so `make test` is green on a clean clone
  instead of failing `200 != 201` after the fix landed without its
  test update.
- `make check` / `make test` skip notes no longer claim coverage a
  green run did not get: the DuckDB note said its suite was skipped
  when the suite fails loud on a missing dev extra, and the Go-half
  attestation note said the CI service job runs that side when the
  service job's two real-engine tests skip without a warm engine
  (only a `tests.yml`/`coverage` run with Go proves them). Both notes
  now name the real verdict and the run that proves it.
- The Go service edit loop and bench gate no longer let a
  tab-separated timing flag or a GOENV-file `GOFIPS140` smuggle a
  non-shipped figure past their refusals: `service-test-one` now
  refuses tab/CR-separated `-bench`/`-cover` spellings and
  `-coverprofile` like its sibling flags, `service-bench` scans the
  same normalized text, and both it and `service-check` refuse a
  non-empty effective `GOFIPS140` before timing or gating. The same
  effective read-back now also gates `service-test-one` and
  `service-fuzz` (one shared `GO_EFFECTIVE_CHECK`): a GOENV-file
  `GOEXPERIMENT=simd` or `GOFIPS140=latest` previously passed the
  edit loop and fuzzed different codegen while every line named
  the shipped pin. The runtime-attestation Go half likewise skips
  visibly on an effective experiment instead of passing on it.
  Clear a refusal with `go env -u GOEXPERIMENT` /
  `go env -u GOFIPS140`.
- The database now rejects stored LSH parameters above the
  4096-permutation cap and empty `app_meta` stamp values at write
  time (existing databases gain the checks on the next `table_ensure`),
  and `create_db_engine` opens bare `sqlite://` / `?mode=memory`
  in-memory databases instead of failing on pool options the
  singleton pool does not accept.
- `make dist` and `make sbom` now build from the locked environment
  regardless of the builder's shell: an ambient `PYTHONPATH`/
  `PYTHONHOME` no longer prepends or redirects the interpreter for
  `uv run`/`uv build` children, and an ambient
  `UV_DEFAULT_INDEX`/`UV_INDEX_URL` no longer resolves
  `make install`/`make dist` against a different index than
  `uv.lock` names (tests set a `PYTHONPATH` per-subprocess). The
  `-o pipefail` probe now calls the shell with an explicit argv
  form, so a bash-as-sh system keeps pipeline fail-fast instead of
  silently falling back to `-eu` on dash's subshell `set` failure;
  the SBOM normalization writes JSON and newline in one open and
  chmods to 644, so the inventory is byte- and mode-identical from
  any umask.
- The bandit (`S`) lane in `ruff` is now actually selected: S101, S104,
  S105, S108, S110, S310, S311, S324, S602, S603, S607 and S608 were
  only named in `per-file-ignores`, which does not enable a rule, so
  the shipped-package lane the comments described never ran. They are
  now selected tree-wide with file-scoped exemptions only where their
  proven deliberate hits live, the remaining clean stable groups
  (COM818/COM819, T100, DJ/FAST/AIR/PD, PLW0604/PLW0245 and the
  docstring-whitespace D codes) are enabled, and `ty` promotes
  `import-not-found` to an error.
- Documentation now matches the code on three points: the defaults
  comment in `resembl/find_client.py` sits on `_CFG_DEFAULTS` again
  instead of the unrelated `_MAX_RESPONSE_BYTES` ceiling below it, and
  the package-root `string_normalize`, `string_checksum`, and
  `code_tokenize` docstrings state their normalization behavior
  (comments stripped, whitespace collapsed, registers folded to `REG`)
  instead of one bare line.
- The API reference now documents `db_restore`, the restore half of
  the `db_backup` / `db_verify_backup` pair it already described; the
  function and its `resembl restore` CLI form existed with no entry.
- `make check` is green on a fresh clone again: the two fuzz
  harnesses that patch `config_path_get` now install a named stub
  with a rule-scoped `ty: ignore`, the MySQL integration class
  annotates `_DELETE_REVERSED` as its sibling suites do, `ruff`
  no longer flags `version.split(".")` in `tests/test_changelog.py`,
  and one benchmark test is black-formatted, so the documented
  gate passes instead of failing only after `make install`.
- `make dist` ships the same sdist bytes from any shell: the tar
  normalization pinned mtime, owner, mode, order and gzip header but
  not the archive format, which GNU tar derives from the builder's
  `POSIXLY_CORRECT` (gnu by default, ustar under it), so two builders
  of one commit could ship different sdists while `dist-verify`
  compared equal. The create and snapshot-extract steps now pin
  `--format=ustar` and the Makefile exports `POSIXLY_CORRECT=1` for
  every recipe.
- `make service-check` refuses a GOENV-file `GOEXPERIMENT` before
  vet/test/build run: an empty `GOEXPERIMENT=` env prefix does not
  override a `go env -w` value (the same gap `service-bench` already
  gated on), so a contributor with an experiment in their GOENV
  file gated and built wide code while every line named the shipped
  empty pin. The target now reads the effective value back and
  refuses, naming `go env -u GOEXPERIMENT`.
- `make check` is green on a fresh clone again: the average-similarity
  parity check in `tests/test_data/test_vector_lane_parity.py` now
  narrows the nullable `db_calculate_average_similarity` result before
  the `_float_bits` bit comparison (naming a `None` lane as a defect
  over the multi-row corpus), the lane selftest imports in
  `resembl/_lane_contract_selftest.py` are sorted, and the
  shipped-ISA assertion message in `tests/test_suite_isolation.py` is
  split under the line-length limit, so `make types` and `make lint`
  pass instead of failing only after `make install`.
- `make service-bench` no longer prints a wide-level figure before
  refusing it: a level set in the GOENV file (`go env -w
  GOAMD64=v3`) was invisible to the target's environment refusals,
  so the benchmark timed wide code, printed its `ns/op`, and was
  refused only by the post-run grep. The timed invocation now pins
  the shipped levels like every other Go recipe (overriding the
  file), and a GOENV-file `GOEXPERIMENT` — which an empty env
  prefix does not override — refuses from the effective `go env`
  value before any timing. An exported wider level still refuses
  before timing, as before.
- Empty child keys (`snippetversion.snippet_checksum`, `lsh_bucket.checksum`)
  are now refused at the write (`ck_snippetversion_checksum`,
  `ck_lsh_bucket_checksum`), matching `ck_snippet_checksum` on the parent:
  on DuckDB (which creates no foreign keys) or a raw FK-off connection an
  empty key previously stored silently as orphan history no lookup names.
  Existing databases gain the checks on the next `db_create`/`serve`
  startup; the SQLite rebuild discards such orphan rows rather than blessing
  them, as it already does for rows whose snippet no longer exists.
- Documentation now matches the code on four points: the
  `RESEMBL_SERVE_ALLOW_UNAUTHENTICATED` comment in `resembl/paths.py`
  names the `0`/`false`/`no`/`off` opt-out the getter honors, the
  malformed-config startup claim in `config.toml.example` and
  `docs/api_reference.md` excepts `--version` and `schema` (and notes
  the `resembl-find` thin client reports and continues on defaults),
  and the scaling benchmark no longer describes a cold find as an
  LSH cache rebuild plus save now that the index lives in the database.
- The static-analysis gate now fails on clean-tree defect classes it
  previously did not select: `ruff` enables the verified-clean
  PLC/PLR/PLW correctness codes, D104/D106, the remaining bandit
  codes (including S301 `pickle.loads`, scoped to the one
  self-round-trip test), T203/TRY201, ARG001 on the shipped
  package, INP001 and PYI034, and `ty` promotes
  `possibly-unresolved-reference` to an error. The one real hit,
  an uninitialized `payload` in the HTTP-handler fuzzer, is
  initialized before its branches.
- `make check` is green on a fresh clone again: `resembl/core.py` no
  longer imports `minhash_num_perm` unused (it stays importable from
  `resembl.core` through the re-export block), the shapeless-stats
  probes in `tests/test_bench.py` carry the scoped `ty` ignores the
  other deliberate wrong-type probes use, and CONTRIBUTING's
  make-free gate now names the `make hygiene` steps it cannot spell
  (the whitespace/newline scans, covered only at commit time without
  `make`) instead of claiming full parity.
- The Pylint workflow's two-leg matrix now sets `fail-fast: false` like
  the test and CodeQL matrices, so a failure on one interpreter no
  longer cancels the sibling leg unseen and the run keeps both verdicts.
- The static-analysis gate is green again and stricter where the tree
  already passes: `ruff` SIM102 and `ANN201` on the shipped package and
  the warn-default `ty` rules are now errors, and two disjoint
  `cast("typer.FileText", ...)` test doubles are real `FileText`
  instances, so a warning-level defect can no longer scroll by.
- `--no-color` now emits no ANSI escapes at all: rich's `no_color`
  keeps weight attributes (bold/dim), so the flag still leaked
  `\x1b[1m` sequences into stats/list/add/config-list output; the
  consoles now also set `color_system=None`.
- The declared key lengths (`VARCHAR` bounds on collection names,
  checksums, `lsh_bucket` bands, and `app_meta` keys) are now enforced
  on SQLite too, where `VARCHAR(n)` alone is unenforced. An overlong
  key that PostgreSQL/MySQL rejected at the write previously stored
  silently on SQLite, so the same writer converged on one backend and
  failed on another. Existing databases gain the checks on the next
  `db_create`/`serve` startup (SQLite rebuilds the table; other
  backends gain named constraints); a database already holding an
  overlong key refuses that migration until the row is rebuilt or
  removed, exactly as the existing empty-key checks refuse.
- The Build workflow now names its skipped provenance attestation on
  non-tag runs (a `note:` line in the `dist` job log), so a green
  push or pull-request run no longer reads as attested when the
  tag-only `attest` job minted nothing.
- `make check` is green on a fresh clone again (`make types`): the
  `lsh_meta` DDL lookup in `tests/test_database.py` now asserts its row
  exists through `require_value` instead of passing the `ty`-unprovable
  optional to `assertIn`/`assertNotIn`. CONTRIBUTING's make-free path
  now spells out the full gate (`ty`, `ruff`, `black --check`, `pylint`,
  `pytest`), not only the install, so a contributor without `make`
  (Windows) runs the same pre-push checks CI runs.
- The `lsh_meta` permutation-count CHECK now requires at least 2
  permutations (`ck_lsh_meta_num_perm_min2`): a count of 1 passed the old
  `>= 1` bound yet no banding can be built from it, so a stray writer
  could persist an index-parameters row that only failed later as a
  corrupt-index rebuild. Existing databases gain the tighter bound on
  the next `db_create`/`serve` startup (SQLite rebuilds the table);
  a database holding such a row refuses that migration until the index
  is rebuilt.
- Documentation now matches the tokenizer and backup code: the tutorial
  states that `$f1` normalizes to `REG` through the RISC-V `f` names
  and that bare `fp` lexes as `FP`, the API reference names the
  `num_perm` default for the LSH cache helpers, and the restore guide
  and the pre-delete backup docstring describe backups as
  point-in-time copies rather than point-in-time recovery.
- `make hygiene` without uv on PATH now names uv (with its install
  docs) instead of relabelling the shell's `uv: not found` as a
  workflow YAML parse failure, and `make help` drops its ANSI colour
  under `NO_COLOR` or a dumb terminal and aligns descriptions past
  the longest target name instead of jamming against it. The
  `make types` gate is green again: the deliberately non-numeric
  `max_age_days` probe in `tests/test_backup.py` now carries the
  scoped `ty: ignore` the other non-numeric probes use.
- A snippet row whose `collection` is the empty string is now refused
  at the write (`ck_snippet_collection`; on MySQL, which refuses a CHECK
  on a foreign-key column with a referential action, the collection
  foreign key enforces it): grouping is NULL or a
  collection name, and `''` matched neither state, so such a row
  counted as grouped while answering no collection query. Existing
  databases gain the constraint on the next `db_create`/`serve`
  startup (SQLite rebuilds the table); a database already holding
  `collection=''` rows refuses that migration until they are set to
  NULL. Pooled engines also recycle connections idle past 30 minutes
  (`pool_recycle=1800`), so a long-lived `serve` pool does not hold
  sockets a server-side idle timeout has already reaped.
- `make dist-verify` now completes its second build: the archived
  snapshot it rebuilds under `.scratch/` carries no `.git` of its own,
  so the snapshot build borrowed the parent repository and every
  archived file read as an untracked path differing from HEAD. The
  second build now packs the snapshot in place
  (`RESEMBL_DIST_SNAPSHOT`, with git discovery ceiled off and
  `SOURCE_DATE_EPOCH` passed explicitly), so the twice-built artifacts
  compare byte for byte as documented. The SBOM normalization now also
  sorts JSON object keys, so two exports of one lockfile are
  byte-identical regardless of key order.

### Changed

- `make benchmarks SCRIPT=<name>` and `make fuzz FUZZER=<name>` now name
  the missing script and the available ones before running anything,
  instead of an interpreter file-not-found (for `fuzz`, after a full
  `.venv-fuzz` sync). `make hygiene` without git on PATH likewise names
  git instead of quoting `git: not found` three times, and
  `make dist-verify` without uv names itself instead of the delegated
  `make dist`. The `make types` gate is green again: the `lsh_meta`
  DDL probe in `tests/test_database.py` now narrows its nullable
  `scalar()` result before asserting on it. The `make check` help and
  CONTRIBUTING's checklist now
  scope the claim to the Python pipeline, with the Go and artifact
  gates named as the separate targets they are.
- The static-analysis gate is stricter where the tree was already
  clean: ruff enables the `FA100`/`FA102` future-annotations rules,
  `ARG003`/`ARG004` and the tree-wide-clean pytest-style rules,
  and holds `resembl/` alone to annotation, subprocess, `SIM115`/
  `SIM117` and `PLR0402`. `ty` promotes nine default-off rules to
  error (bare `ty: ignore`, literal zero, name mismatches, legacy
  positional parameters, dynamic bases, version-gated imports).
  The dead `# type: ignore[<mypy-code>]` comments are gone, and
  `make service-check` now runs `gofmt -s`. `make hygiene` also
  parses every workflow YAML. Nothing shipped changes behavior.
- The static-analysis gate tightens again where the tree was already
  clean: ruff enables the Pylint error-level group (`PLE`) and the
  verified-clean `PLR1704`, `PLR1708`, `PLC3002`, `PLW2101`,
  `PLW3301`, `EM103`, `TRY002`, `TRY203`, `TC010`, `SLOT002`,
  `RUF022`, `PT010` and `PT013`-`PT017` rules (`PT029` stays off:
  preview). Three ty probes in the benchmark and database tests
  carry scoped `# ty: ignore[invalid-argument-type]` comments with
  reasons, so `ty check --error-on-warning` passes again. Nothing
  shipped changes behavior.
- The ruff gate now actually enforces its shipped-package lanes:
  the per-file ignores that switched them off are gone, so
  `resembl/**` is held to the annotation rules
  (`ANN001`/`ANN002`/`ANN003`/`ANN202`/`ANN204`/`ANN205`/`ANN206`)
  and the flake8-bandit security rules (`S101`/`S104`/`S105`/`S108`/
  `S110`/`S310`/`S311`/`S324`/`S602`/`S603`/`S607`/`S608`) with only
  named carve-outs (the lane-contract self-test's asserts and random
  lanes, two type-narrowing asserts, and the test/fuzzer/benchmark
  harnesses' assert/subprocess/random shapes). The fingerprint SHA1
  now declares `usedforsecurity=False` (same digest, bit-compatible).
  `ruff check .` passes again: the backup-lock annotation, the
  computed-request fuzzer's except-block assert and a reversed
  argument order in the MinHash equivalence test are fixed. Nothing
  shipped changes behavior.
- `make test` and `make coverage` now name the suites they skip (the
  PostgreSQL/MySQL and DuckDB integration tests, the Go half of the runtime
  attestation and the microbenchmarks) the way `make check` already did,
  instead of a green run reading as covering them. The CI fuzz job and the
  tokenless Codecov upload likewise print what they did not do. The uv
  cache setup and the release drafter now do the same: every job prints
  whether its uv cache hit exactly, restored by prefix, or started cold
  (with the key), and a fork pull request prints why no draft was made.

### Added

- `make service-bench BENCH=<name>` times one Go service benchmark in the
  shipped mode only, refusing `-race`/`-cover`/unoptimized `-gcflags`
  spellings, `-asmflags`, `-compiler`, `-pgo`, external-link `-ldflags`,
  `-tags`, a widened instruction-set level or experiment, and a
  `BENCH` matching nothing, before any figure prints. (An `-asmflags`
  or non-allow-list `-gcflags -d` spelling previously printed its
  `ns/op` figure before the post-run refusal; it now refuses first,
  like `-race` already did. No shipped build passes these flags.) `make
  service-test-one` likewise refuses a `Benchmark*` name and timing flags
  in `GO_TEST_ARGS`, so a comparable-looking `ns/op` can no longer come
  from a race, coverage or unoptimized build through the edit-loop step.
  The edit-loop step also refuses `-trace`/`-blockprofile`/`-mutexprofile`
  in `GO_TEST_ARGS` or the inherited `GOFLAGS`, and a `TEST` matching a
  test that skips (`--- SKIP`) now fails with nothing run named, instead
  of passing on an env-gated skip. `service-bench` likewise refuses
  profile/trace flags in `GO_TEST_ARGS` and notes that an inherited
  `GOFLAGS` does not reach its timed build (it pins `-mod=readonly`).
  Both steps also refuse the `-test.*` spellings (`go test` forwards
  them, so `-test.bench=` timed a benchmark through the edit-loop step
  and overrode `BENCH` in the bench step) and a `-buildmode`, and the
  bench step runs verbose and refuses any figure whose bench log does
  not name the shipped mode. `make bench` likewise refuses a
  `--benchmark-disable` in `PYTEST_ARGS` (the last enable/disable flag
  wins, so it flipped the timed run back to an untimed pass under the
  bench name), and `make service-test-one` refuses a second
  `-run`/`-count` in `GO_TEST_ARGS` (`go test` takes the last, so
  `-run=<other>` ran a different test under TEST's name and
  `-count=0` served the cache its `-count=1` exists to bypass).
  Both Go steps likewise refuse a flag in `PKG` (unquoted on the
  `go test` line, so `PKG='./ -bench=...'` timed the wrong benchmark
  or profiled through a step that times nothing) and a single quote
  in `TEST`/`BENCH` (spliced inside single quotes, so a quote broke
  out and appended flags past every refusal), and `make test-one`
  refuses `--benchmark-disable` after `--benchmark-enable` in
  `PYTEST_ARGS` (last flag wins, so a named benchmark passed untimed).

### Fixed

- A legacy SQLite database whose tables predate the current columns
  or constraints now opens instead of failing the constraint rebuild:
  a `snippetversion` table created before its fingerprint column
  existed has that fingerprint filled from its snippet, duplicate
  `lsh_bucket` rows (from a crash before the unique constraint
  landed) collapse to one, and version/bucket rows whose snippet is
  gone are dropped rather than blessed by the new foreign keys.
  Primary content violating a CHECK (for example blank snippet code)
  still refuses the migration.
- A pre-constraint SQLite database that already carries the current
  secondary indexes (the shipped `assembly.db` shape) now migrates
  instead of failing to open with "index ... already exists": the
  constraint rebuild renames the old table's indexes along with it,
  and they are now dropped before the replacement table is created
  (the replacement recreates the model's indexes).
- On DuckDB, `snippet delete` and `collection delete` now work after
  an index build instead of failing with a foreign-key violation:
  DuckDB creates no FK constraints (its parser rejects `ON DELETE`
  actions and its checker cannot see same-transaction child deletes),
  so the application's explicit same-transaction cleanup is the
  enforcement there. SQLite/PostgreSQL/MySQL still emit the cascades.
- The macOS GNU Make install is held to the GNU Make 4.4 series in CI's
  setup-uv action and in the contributor docs, instead of floating to
  whatever Homebrew serves that day, and the Windows uv installer fetch
  refuses redirects outright (the PowerShell counterpart of curl's
  `--proto-redir '=https'`) with the final URI re-checked https before
  its checksum. The SBOM workflow's JSON validation now runs
  `uv run --frozen --extra dev` like every other CI `uv run`, instead
  of a runtime-only environment no job synced. Build only.

- A compiled Go test binary (`service/service.test`, 13 MB, committed by
  accident in 0a5a95b) is untracked and `*.test` is gitignored: no checkout
  carries a stale binary no gate rebuilds or runs, and the hygiene test
  counting tracked text files passes again. Build only.

- `make lint`/`make check` pass on a clean clone again: pylint now
  ignores the optional `atheris` fuzz runtime by name
  (`ignored-modules` in `pyproject.toml`, the form `ty` already
  uses), instead of failing E0401 on every fuzz target when only the
  dev extra is synced. Build only.

- The lint gate is stricter and leaner: ruff now enforces flake8-slots
  (`SLOT`), class-attribute builtin shadowing (`A003`) and the stable
  flake8-pytest-style rules the tree already passes (`PT011`, `PT012`,
  `PT019`-`PT026`, `PT028`, `PT030`, `PT031`), the 25 stale
  `# pylint: disable=import-error` suppressions in the fuzz targets are
  gone (pylint's `useless-suppression` check flagged each one), the two
  findings that left `make lint` red (a seven-expression boolean chain
  and a 106-column regex line) are split to the 100-column cap, and
  `make service-check` runs `go vet` with no analyzer flags, so the
  default set (copylocks, unreachable, appends, lostcancel and the
  rest) cannot be narrowed away by a stale flag list. Build only.
- Empty stored values that no writer produces are now rejected by the
  database on SQLite, PostgreSQL, MySQL and DuckDB: a snippet with empty
  `names`/`tags` text or an empty fingerprint, a snippet version with an
  empty fingerprint or timestamp, and a collection with an empty
  timestamp. Existing SQLite, PostgreSQL and MySQL databases gain the
  checks on open; a row violating one refuses the open rather than being
  silently blessed. DuckDB gains them on fresh creation.
- Empty primary keys are now rejected by the database on every backend:
  a collection with no name, a snippet with an empty checksum, and an
  `app_meta` row with an empty key cannot be written, matching the
  application-level validation that already refused empty collection
  names. Existing SQLite, PostgreSQL and MySQL databases gain the checks
  on open; a row violating one refuses the open rather than being
  silently blessed. The snippetversion history index also gains the
  `id` tiebreak column both history readers order by, so equal
  timestamps no longer force a sort.
- `make dist` and `make dist-verify` now build the committed tree, not the
  working tree: an untracked module, a gitignored database under a grafted
  `docs/` file, or an uncommitted edit to a shipped module no longer rides
  the release artifacts verbatim, and the build refuses such a tree,
  naming the paths that differ from HEAD. The second `dist-verify` build
  runs from a different absolute path, so a build path baked into an
  artifact changes the bytes it refuses. The `Build` workflow's sdist
  smoke install likewise hashes its build backend against
  `build-constraints.txt` instead of trusting the index. Migration: none
  for consumers; a release now starts from a clean tree (`git stash` or
  commit the packaging inputs first).
- The `dist` guard now covers the build inputs the snapshot executes, not
  only the payload: an uncommitted `Makefile` edit (the tar/gzip/wheel
  normalization) or `.python-version` change previously passed the gate
  and shipped bytes labelled HEAD that a clean checkout could not
  reproduce. `make dist` also pins `UV_PYTHON=3.15.2` on its build line,
  so an exported matrix leftover cannot build the release on another
  interpreter. Build only.
- The setup-uv cache restores the directory each platform's uv writes:
  macOS builders now cache `~/Library/Caches/uv` instead of the Linux XDG
  roots the macOS build never read, so a restored cache is one the build
  actually uses. Build only.
- `make check` is green again: the concurrent-fold test's loop closures
  now pass their shared state as arguments (the loop-variable binding
  the linter flagged), the schema/help tests drive the Typer app through
  ty's own runner instead of a mismatched click Command, and stale
  suppressions (`# noqa: BLE001`, a boxed-exception disable) are gone.
  Build only.
- Ruff now also enforces the min/max builtin rules, useless `return`,
  nested min/max, star-import usage, unnecessary lambda assignment and
  private-name imports on lazy imports, and `ty` warnings now fail
  `make types`, the commit hook and CI alike (a deprecated `execute()`
  warning previously scrolled past a green gate). Build only.
- `make check` on a Python 3.14 environment now names the 3.15.2 leg it
  did not run (CI runs both), the SQLite WAL/SHM sidecars of the default
  database are gitignored and excluded from the hygiene test's binary
  set so a clean clone no longer fails it, and the concurrent-fold test
  binds its loop variables so `ruff check .` passes again.

- Snippets and version rows with empty or whitespace-only code are now
  rejected by the database on every backend, matching the lexer that
  already refuses such code (a stored blank row could never be
  fingerprinted or found). Existing SQLite databases rebuild the two
  tables on open and PostgreSQL/MySQL add the check in place; a blank
  row refuses the open rather than being silently blessed. DuckDB
  enforces the check on databases it creates; it cannot add one to an
  existing table, so a pre-existing DuckDB database keeps its rows and
  the application-level refusal still applies.

- Existing PostgreSQL and MySQL databases now receive the foreign keys
  (`snippet.collection`, `snippetversion`/`lsh_bucket` cascades) and the
  `lsh_bucket` shape checks (`band >= 0`, non-empty bucket key) on open,
  matching a fresh database instead of keeping orphaned index rows
  forever. A row that violates a backfilled constraint refuses the open
  rather than being silently blessed.

- The README quickstart's `resembl import tests/test_data` now passes
  `--force`, so the example works in a non-interactive shell (the command
  otherwise refuses with "needs a terminal to confirm"), and the
  `find-batch` example names the `queries.txt` file it needs. `make
  test-one` no longer refuses ordinary tests whose names merely start
  with `test_bench_` (for example in `tests/test_scaling.py`): the
  benchmark gate now names the benchmark file and benchmark nodeids.
  `make bench` output (`.benchmarks/`) is gitignored, so the first
  benchmark run no longer leaves an untracked directory for the next
  commit to add.
- Ruff now also rejects the redundant `e` argument in
  `logger.exception(...)` calls (the traceback already prints it),
  a repeated equality in an `or` chain that could be one membership
  test, a redundant `int` beside `float` in a parameter union, and an
  unannotated `setUpClass`/`_opener_with` test helper; the four
  violations found were fixed in `resembl.core`, `resembl.config`,
  `resembl.find_client` and the fuzz/test helpers. The benchmark that
  `black` reformats to 3.14's parenthesized-`except` removal is now
  formatted too, so `make check`'s formatting step passes. Build only.
- The Go gate now keeps its per-test times. `make service-check` runs
  `go test -json` beside `-v` and saves the event stream to
  `build/junit-go.json`, which the Go service workflow uploads
  `if: always()` with `if-no-files-found: error` like the Python
  junit timings; before, the Go leg's times lived only in its live
  log. `make check` likewise prints its skipped-PG/MySQL, skipped-Go
  and disabled-benchmark notes even when an earlier check fails (via
  an `EXIT` trap that preserves the exit code), instead of only on a
  green run. Build only.
- The Go bench step no longer times a figure through a `--flag` spelling,
  a flag-like `BENCHTIME`, or a build with no recorded settings, and the
  shipped-mode verdict now names a `CGO_ENABLED=1` build. A comparable-looking
  `ns/op` from those builds previously passed `make service-bench` (or
  `service-test-one` for `--bench`) as shipped.
- The collection guard now covers nested suites (`tests/test_data/…`) and
  the `benchmarks/` tests, not only top-level `tests/test_*.py`, so a
  collected-nowhere file there fails the gate instead of rotting green.
  The pytest-benchmark mode line now names the interpreter flags
  (`optimize`/`dev_mode`/`debug`/GIL) beside every figure and survives a
  reshaped numpy runtime dict, mirroring the bulk benchmark scripts.
  Build only.
- `make check` now also names a skipped DuckDB suite. The trap printed
  the PG/MySQL, Go-half and benchmark notes but not the DuckDB
  integration tests, which skip the same way when the `duckdb` extra is
  absent from the dev environment, so a green check on a runtime-only
  sync read as covering them. Build only.

- The lint gate passes again end to end. `ty` flagged four diagnostics
  the configured ignores no longer matched: `_fail` now returns
  `NoReturn` so the `file.read()` narrowing follows, one fuzzer stub
  uses its own chunked-response type instead of a bare `BytesIO` with
  an attached attribute, the MySQL integration query goes through
  `col(...)` like the production queries, and the benchmark's private
  numpy import carries a scoped `ty` ignore naming the renamed rule.
  Ruff gains the simplify subrules the tree already passes
  (SIM101/107/109/110/112/113/114/116/118/201/202/208/210/211/212/220/
  221/222/223/300/401/905/910/911), with the still-failing subrules
  (SIM102/105/115/117) recorded in `pyproject.toml`. Two pre-existing
  gate failures also clear: Black reformats one pooled-executor
  signature in `benchmarks/test_generate_data_pool.py`, and Pylint's
  `superfluous-parens`/`consider-using-with` findings there and in
  `tests/test_runtime_attestation.py` are fixed in code. Build only.
- Documentation that disagreed with the code now matches it: ADR 001 and
  ADR 004 no longer claim constant-time / O(1) LSH queries (query work grows
  with the candidate count), ADR 002 names the stateless token exception to
  the non-loopback opt-in, the `resembl-find` flag list in `docs/man.md`
  includes `-q` / `--quiet`, `-v` / `--verbose` and `--version`, and the
  `resembl.scoring`, `resembl.database`, `resembl.models` and `resembl.core`
  module and function docstrings no longer describe imports, cloning,
  engine creation, name lookup and versioning the code does not do.
- The runtime-attestation test now proves its Go half ran: it drives both
  real-engine Go tests (`TestActualWarmEngine` and
  `TestRealPinnedEngineWithAuthorityBoundary`) against its warm engine
  with `go test -v` and fails unless each reports exactly one
  `--- PASS` and no `--- SKIP`. A renamed, deleted or env-skipped Go test
  previously exited 0 (`no tests to run` / `--- SKIP`), so the Python
  half passed having exercised no Go adapter; `TestActualWarmEngine`
  ran in no gate at all. `make service-check` likewise runs
  `go test -race -count=1 -v ./...`, so every Go test's verdict and
  per-test time name themselves in the CI log instead of hiding behind
  a plain `ok` line. Build only.
- The type gate passes end to end again. `benchmarks/benchmark.py`'s
  private numpy import now carries a scoped `ty` ignore (mirroring
  `tests/test_bench.py`), and `tests/test_suite_isolation.py` narrows
  its regex match before reading the count, so `ty check` reads
  clean on every push instead of red. Ruff's select gains
  TC004/TC005/TC007, PLR1716/PLR5501/PLW1510, and the FIX/TD
  marker-hygiene groups, each verified clean on this tree; two stale
  `protected-access` suppressions in `tests/test_scaling.py` that
  the module-level disable already covered are deleted. Build only.

- The release build (`make dist`) is now pinned end to end: it builds on
  Python 3.15.2 and verifies the pinned setuptools build backend against
  the hashes in `build-constraints.txt` (`uv build --require-hashes`), so
  the index cannot serve different bytes under `setuptools==84.2.1`. The
  wheel normalization also pins the zip creating-OS field instead of
  preserving the build host's, so one commit built on Windows and on
  Linux yields the same bytes. Build only.

- The service image build no longer depends on GNU `date`: its mtime
  normalization now uses `touch -d "@$SOURCE_DATE_EPOCH"`, which busybox
  (the `golang:…-alpine` build stage) and GNU `touch` both accept, where
  `touch -t $(date -u -d @…)` needed a GNU `date` the alpine stage does
  not ship. The `uv` installer fetch in CI now also restricts redirect
  schemes to HTTPS (`--proto-redir`), not only the initial request. And
  the Makefile pins `PYTHONHASHSEED=0`, so hash randomization cannot
  reorder a build-time collection between two builds of one commit.
  Build only.

- `make lint` and `make types` pass again on a clean clone: five
  diagnostics the gates had stopped seeing are fixed at the root (the
  `find` file path no longer passes a possibly-`None` read to the UTF-8
  check, the MySQL integration test uses the tree's `col(...).in_(...)`
  idiom, the response fuzzer's `BytesIO` stub is a named subclass, and
  two pylint findings in the attestation and benchmark-pool tests are
  rewritten rather than suppressed). `AGENTS.md`'s release and
  type-check commands now name the pinned `--frozen --extra dev` form
  (`uv run --locked pytest` and `uvx ty check` failed or drifted from CI
  on a clean clone). Build only.

- The MIPS register examples in `docs/tutorial.md` and `docs/api_reference.md`
  and the candidate-scoring description in `docs/flowcharts.md` now match the
  tokenizer and the chunked find path they describe. A bare `$t0` lexes as a
  single `REG` token; the `$` plus name form (`$`, `REG`) appears only inside
  an instruction, as in `mov $a0, $t9`. Candidate Jaccards are fetched and
  scored one bounded chunk at a time, not in a single pass over every
  candidate fingerprint. `docs/user_stories.md` is re-dated to this review.
- The man page configuration example and the README LSH banding example now
  match the code. The example `config.toml` in `docs/man.md` showed
  `lsh_threshold = 0.8` and `jaccard_weight = 0.5`; both now show the defaults
  (`0.5` and `0.4`), and the band-minimum note says "about 0.981" because
  0.981 is the first three-decimal threshold that leaves one band at 128
  permutations, not the exact cutoff. The README example said 32 bands of 4
  at the defaults; `banding_params(0.5, 128)` chooses 25 bands of 5.

- `make backup`, `make backup-drill`, `make backup-restore-drill` and
  `make fuzz` now name a missing `uv` (version and install link) instead of
  failing with `uv: not found` or retrying the sync three times, and the Go
  targets (`service-check`, `service-test-one`, `service-fuzz`) name an
  older-than-1.27 `go` up front instead of letting it fail later inside
  `go vet`/`go test` on go.mod. The attestation test likewise skips with the
  found version on an old toolchain. Build only.

- Four gate steps that could pass having checked nothing now fail instead.
  `make fuzz` refuses an empty fuzzer list (no `fuzzers/fuzz_*.py`, no
  `FUZZER`) rather than exiting 0 over an unrun loop; `make service-fuzz`
  fails when `FUZZER` matches no Go fuzz target (`go test -fuzz` exits 0
  with "no fuzz tests to fuzz") rather than reading a typo as a fuzzing
  pass; `make hygiene` now
  covers every tracked text file (`*.sh`, `*.mod`, `*.sum`, `*.example`,
  `.python-version` join the pathspec list), so a trailing-whitespace edit
  to `uv_sync.sh` or `service/go.mod` is caught here as the commit hook
  catches it; and the junit timing uploads in the Test Suite and Code
  Coverage workflows fail (`if-no-files-found: error`) when pytest wrote
  no report, instead of passing with the per-test times silently absent.

- `docs/man.md` and `docs/tutorial.md` now match the code they describe. The
  man page's `serve` entry names the exact configured loopback bind IP among
  the `Host` values a loopback bind answers, lists the `501` paths a
  `--stateless` server refuses (`/find`, `/find-batch`, `/find-pinned`,
  `GET /runtime-generation`), and shows `[-v]` in the synopsis. The tutorial
  no longer lists the RISC-V register `fa7` as ARM, and drops an
  unreproducible hybrid score for cross-architecture adds in favor of the
  measured `add eax, ebx` / `add r0, r1` pair (72.7).

- The pre-commit hooks, the Build workflow's smoke install and the documented
  service image build now pin what they run. The black, ruff and pylint hooks
  name `--extra dev` like the ty hook and `make test` (those tools live in the
  dev extra, so a runtime-only sync left the commit gate unable to spawn
  them). The Build workflow exports the locked hashes and installs the wheel
  and sdist with `--require-hashes` (a `--constraint` without hashes pinned
  versions only, so a wrong wheel served for a right version installed
  unchecked). The `docker build` examples in `service/README.md` and
  `service/Dockerfile` pass the HEAD commit time as `SOURCE_DATE_EPOCH` like
  CI, instead of the Dockerfile's 1970 default. Build only.

- The Lambda bootstrap and a coverage-instrumented service build now name
  their build mode as `resembl-service` does: the bootstrap logs the
  `buildinfo` line at startup, and a `-cover` build reads
  `coverage-instrumented (not the shipped mode)` instead of the optimized
  shipped mode, so a timing from either cannot pass as the shipped mode's.
  `benchmarks/benchmark.py` and `benchmark_scale.py` likewise print one
  `resembl bench: python ...; optimize=...; dev_mode=...; debug=...; gil=...`
  line before their figures, naming a pinned `RESEMBL_NOW` when set (the
  subprocess `time_elapsed` figures then read 0.0).
- `resembl-service -version` also names a build whose recorded `-gcflags`
  carry a value on the shaping flag (`-gcflags=all=-l=1`, `-l=-1`,
  `-N=true`) `unoptimized` instead of the shipped mode. The compiler
  records those spellings verbatim and the mode line matched only the
  bare `-N`/`-l`/`-B`, so a timing from such a build passed as the
  shipped mode's. The Go `/metrics` exposition likewise carries
  `resembl_service_build_shipped` (1 only in the shipped mode) beside
  its latency histogram, so a scrape taken from a race, coverage or
  unoptimized test build no longer reads as the shipped mode's figures
  from the exposition alone.
- F16-resembl-001. `resembl verify-backup` reads only the backup file. It
  opened the configured database first, so `make backup-drill` with no
  `RESEMBL_DATABASE_URL` or `DATABASE_URL` set created an empty `assembly.db`
  in the working directory.
- Opening a pre-existing database through `serve` (or any caller that goes
  through `table_ensure` rather than the CLI's `db_create`) now applies the
  same index backfill as `db_create`, so indexes declared after the
  database was created reach it instead of leaving collection, version
  history, and bucket-delete queries on full scans. Clearing the LSH
  index likewise drops its metadata before its bucket table: a crash
  between the drop and the recreate no longer leaves metadata advertising
  a complete index over an empty table, which `find` mistook for a valid
  index and answered with no matches.

- D-engines10-527. The test suite no longer writes into the directory it runs
  in. The CLI tests run each test in its own scratch directory, so `rm`,
  `clean`, `merge` and `collection delete` put their default
  `.resembl-pre-delete-backups/` there; and the two backup drill tests run
  `make` with their scratch database, so `verify-backup` no longer creates
  `assembly.db` in the checkout. Test only.
- D-engines10-528. `test_result_cache_computes_a_missed_key_once` releases the
  first find only after all eight racers have joined the key's compute lock.
  It released at the first racer's entry, so a racer arriving after the first
  find finished read the result cache, and the test passed with no
  single-flight at all. Test only.

### Changed

- **Breaking:** the database schema now enforces its own invariants. Deleting
  a snippet cascades to its LSH bucket rows and version history, deleting a
  collection ungroups its snippets (`collection` becomes NULL), and
  `lsh_meta` carries CHECK constraints (`id = 1`, threshold in [0, 1],
  `num_perm >= 1`). Fresh databases get the constraints from `create_all`;
  existing databases migrate on the next `db_create` (SQLite rebuilds the
  affected tables in place, PostgreSQL/MySQL add the CHECKs; DuckDB keeps
  the application-level cleanup because its FK parser rejects ON DELETE
  actions). A corrupt `lsh_meta` row (e.g. a second row, a threshold above
  1) refuses the migration instead of being silently adopted — fix or drop
  the row and reopen. Tag/name/collection updates are now compare-and-swap,
  so concurrent writes no longer silently overwrite each other. The alias
  merges inside `snippet_add`, `snippet_add_batch` and `db_merge` use the
  same compare-and-swap now, so a concurrent alias write is no longer
  silently dropped by a re-add, a batch import or a merge.
- The `README.md` mascot image now reserves its 200x200 rendered box before it
  loads (`height="200"` beside `width="200"`, from the asset's intrinsic
  640x640 aspect) and loads lazily off the critical path (`loading="lazy"`,
  `decoding="async"`). It is the only image the entry page renders, at
  38,765 bytes for a 200px box; with only `width` set, the browser had no
  height to reserve until the PNG arrived.
- **Breaking:** `POST /score` bounds the work of one request, not only each text. A `source` or
  candidate is at most 256 KiB as UTF-8 (`resembl.server.MAX_SCORE_TEXT_BYTES`, was 1 MiB), and a
  request whose `source` bytes times its candidates' total bytes is over 2^36
  (`resembl.server.MAX_SCORE_WORK`) answers `400` naming both numbers. One request could carry
  many 1 MiB candidates at 25 s of CPU each in a handler thread that goes on after the caller
  gives up; a request at the new bound took 1.5 s. Split the candidates across requests.
  (D-engines10-002)
## [7.0.1] - 2026-12-09

### Changed

- The type gate runs `ty` instead of mypy: the `ty` pre-commit hook and
  `make check` call `ty check` over the `include` list in `pyproject.toml`.
  No runtime change.

## [7.0.0] - 2026-12-07

### Fixed

- `make service-test-one` without `TEST=` names the missing `TEST` before it
  checks for Go, so the usage error is the same on a host without Go. The
  macOS portability job, whose runner has no Go, failed
  `test_service_test_one_names_missing_test` on the Go message (run
  47747571538).
- The Test Suite and Code Coverage jobs install Go 1.27.4, the patch
  `service.yml` pins. Since the Makefile runs Go with `GOTOOLCHAIN=local`,
  the runner's Go 1.26.11 refused `service/go.mod`'s `go 1.27` and
  `test_service_test_one_no_match_fails` failed on Linux, Windows and in
  coverage. `tests/test_ci_images.py` checks every pytest job pins it.
- When no home directory resolves, the cache and config directories are
  normalized like a resolved home path: on Windows the temp fallback was
  `...\resembl-home-fallback\.cache/resembl`, and a `~` override kept `..`
  segments. Files landed in the same directory; only the returned string
  differed.
- `resembl schema` declares `find` and `find-batch` `idempotent` instead of `read_only`, and their descriptions say
  what they write: without a running server they recompute stale fingerprints and build and stamp the LSH index.
  The `confirmation_required` error now names `restore`, which already asked for a terminal or `--force`.
- `resembl-service -version` and its startup line name a build whose recorded `-gcflags` turn off optimization or
  inlining (`-N`, `-l`) `unoptimized`, and a binary with no recorded build settings `unknown mode`; both were called
  the optimized shipped mode, so a figure from an unoptimized build could still pass as one.
- `docs/api_reference.md` and the tutorial list the registers `code_tokenize` really normalizes. They named ARM `ip`,
  which stays a literal token, and MIPS registers, which lex as a literal `$` plus a name that becomes `REG` only
  where RISC-V shares it. Tokenization is unchanged; a test now tokenizes every register the reference names.
- Three `tests/test_makefile.py` tests run the gate they cover instead of searching files for its text:
  `service-check` runs with a logging stand-in `go`, which must vet all four cross targets and stop at a failing one;
  `dist-verify`'s contents check runs against planted archives with a stray, a missing and a `service/` file; and
  `tests/test_bench.py` runs disabled, with one recorded `build_mode` required per benchmark test.
- The parallel-import order test forces the completion order instead of relying on file sizes: it replaces the pool
  and its `wait` so each round finishes the latest-submitted file, and fails against a consumer that yields each
  finished batch.
- `resembl serve` answers a request in flight when a stop signal lands while the accept loop is handing a connection
  to its handler thread. The stop was raised as `KeyboardInterrupt` there, and `socketserver` closes the connection
  on anything raised inside `process_request`, so the client read an empty reply. The first SIGTERM, SIGINT or
  SIGBREAK now asks `serve_forever` to return between requests; a second one still ends the drain at once.
- The random-sample test pins its drawn keys. It asserted two unseeded 100-row draws from 500 rows always differ,
  but a sample is the checksum run from the first key at or above the drawn one, so two keys in the same gap return
  the same run (0.4% per run for its 500 rows; macOS portability, run 47846251052). It now checks the run, the
  shared gap, the wrap and an over-count limit for fixed keys. Sampling is unchanged.

### Changed

- **Breaking:** `resembl serve --port` exits 2 for a port from 1 to 1023, which it used to bind. `resembl-find` now
  refuses a port-file port below 1024 as no server, as `resembl find` already did, so a planted port file can no
  longer steer the thin client's query to a privileged local service (22, 3306). Both clients and `serve` read one
  rule, `resembl.paths.server_port_allowed` (1024-65535; `--port 0` still asks the OS for a port). A server run on a
  low port was never used by `resembl find`; move it to 1024 or above.

## [6.0.0] - 2026-12-07

### Fixed

- A snippet added (or batch-added, merged, or deleted) in the same process while an
  index rebuild was scanning is no longer lost from the finished index: the writer
  now waits for the rebuild lock, so the rebuild cannot stamp `lsh_meta` complete
  over an index missing the snippet. No migration step.
- `benchmarks/benchmark_scale.py`'s thin-client figure timed server result-cache hits
  (the same query repeated) and averaged failed client runs into a warm-find time;
  each timed run now sends a distinct query, a failed client or a dead `serve` refuses
  the run, and the figure is labelled amortized client-startup-inclusive cost.
  `benchmarks/benchmark.py` picks its query with a fixed seed.

### Changed

- **Breaking:** `POST /score` refuses a `source` or a candidate longer than 1 MiB as UTF-8
  (`resembl.server.MAX_SCORE_TEXT_BYTES`) with `400` naming it (`source`, `candidates[i]`). The text ratio is
  quadratic in length and the only bound was the 8 MiB body: two 80,000-line listings took 15.6 s of CPU in one
  handler thread, which went on after the caller gave up. A caller with longer listings splits or truncates them
  before scoring. (D-engines10-002)
- **Breaking:** `resembl serve`'s `/find` and `/find-batch` answer `503` `{"error": "index missing; restart or
  reindex"}` when another process dropped the index (`resembl clean`) or left the fingerprints stale (`merge`,
  `reindex` at other settings), where they rebuilt the shared index or reindexed every fingerprint inside the request
  thread while other requests read it, so the documented read-only `POST` endpoints wrote. Restart the server or run
  `resembl reindex`. `snippet_find_matches` takes `build_missing=False` for this and raises
  `resembl.core.IndexMissingError` (an `IndexBuildError`). (D-engines10-516)
- **Breaking:** `resembl backup` exits 1 when the backup directory shares a volume with the live database even with
  `--force`, which now only skips the confirmation prompt; the new `--allow-shared-volume` accepts that risk. Every
  unattended run needs `--force`, so `make backup` and a cron-wrapped `resembl backup DIR --force` could never fail
  for a mis-mounted directory (the mount absent, the path on the root volume): the backups were green and did not
  survive instance loss. A co-located backup taken on purpose adds `--allow-shared-volume`. (D-engines10-524)
- Every CI `uv sync` and `make install` retry a failed sync twice, after 5 s and then 10 s
  (`.github/actions/uv-sync/uv_sync.sh`). uv reads the release-URL atheris wheel's metadata with a suffix range
  request, which GitHub's release storage answers `501 Unsupported client range` with an XHTML page; now and then
  the bytes uv reads start with that page ("unexpected header (actual: 0x783f3c0a)", the test (3.15.2) job of run
  46561539824) and the sync failed without a retry. The fuzz job's sync goes through it too. The lock's hashes
  still refuse a wrong artifact on every attempt.
- The retried sync is the only uv call that resolves. Make targets and CI steps run `uv run --frozen` (the
  Makefile's `$(UV_RUN)`) and `uv export --frozen`, which read uv.lock as it is and touch no network once the
  environment is synced; `uv run --locked` re-checked the lock against the atheris URLs on every call, and one
  such check failed `make coverage` in the Code Coverage workflow (run 46577099815) after the retried sync had
  passed. The lock-drift check moves to the new `make sync` (`uv_sync.sh --locked --extra dev`), which `install`,
  `check`, `dist` and `sbom` run first; `make fuzz` syncs its own environment through the script.
- `README.md` and `CONTRIBUTING.md` now teach `uv run --frozen` for every post-install command, as the
  Makefile and CI run it, instead of `uv run --locked`; the documented loops no longer re-check the lock
  against the atheris release URLs on every call. The one-time `uv sync --locked` and the pre-commit hooks'
  `uv run --locked` are unchanged (the hooks stay on `--locked` so a commit never resolves against a drifted
  lock). `tests/test_ci_images.py` holds the contributor docs to that flag.
- `make test`, `lint`, `types`, `format`, `bench`, `coverage`, `test-one` and `db-test` now check for uv on
  PATH first and name the install docs when it is missing, as `make install` already did, instead of failing
  with `uv: command not found` from the recipe shell.

### Fixed

- Every Go build invocation is pinned to the local toolchain: `make service-fuzz` and the service Dockerfile's module download now run with `GOTOOLCHAIN=local` (and `-mod=readonly`) like `service-check`, instead of letting `service/go.mod`'s toolchain line fetch a newer Go over the network, so a fuzz or image build cannot silently use a compiler patch no pin names. `tests/test_makefile.py` and `tests/test_ci_images.py` hold both pins.
- `stats`' average similarity now accumulates integer equality counts and divides once, instead of summing per-pair floats with numpy's pairwise reduction; at non-power-of-two permutation counts the last bits depended on the build's reduction blocking. The reported mean is the correctly rounded exact rational mean on every build.
- `resembl.clock.parse_instant` now returns the UTC instant it converted to
  (`2024-06-01T12:00:00+02:00` reads back as `10:00:00+00:00`); it discarded the
  `astimezone(UTC)` result and returned the original offset. Corrupt stored
  `tags` now raise the same `ValueError` as corrupt `names` in
  `Snippet.tag_list` instead of a raw `JSONDecodeError` or a non-list value.
- A boolean or non-numeric threshold, permutation count or error weight now raises `ValueError` at the banding boundary instead of being silently read as `1.0`/`1` (`True` threshold previously banded as `(1, 128)`), and an integer too large for a float (`10**400`) raises the same refusal instead of leaking `OverflowError` from `math.isfinite` or the server's float fields. A stored non-finite LSH threshold likewise never matches a requested one, so a corrupt index row is rebuilt rather than queried.
- Lexing no longer tries the Pygments NASM lexer's shadowed bare-newline rule in
  `instruction-args`: `[\r\n]+` ahead of it matches every input it can, so it was
  tried on roughly one position in ten over the test corpus and matched never.
  Token streams, checksums and fingerprints are unchanged.

- `config.toml.example` and `docs/man.md` state the `ngram_size` range the code enforces (1 to 32), not an unbounded positive integer. `docs/api_reference.md` no longer claims every name lookup probes both canonical spellings (`get_by_collection` and `Collection.get_by_name` look up the normalized spelling only) or that `Snippet.collection` is a soft reference (it is a foreign key to `collection.name`).
- `make service-fuzz` runs both Go fuzz targets: each iteration now cds in a subshell, so the second target (`FuzzServeHTTP`) resolves instead of failing with `cd: service: No such file or directory`. `make service-check` also vet-compiles every GOOS the tree names (windows, darwin, js/wasm, wasip1/wasm) instead of only the host, so a cross-only file cannot rot uncompiled. A new `make service-test-one TEST=<name> PKG=<pkg>` runs one Go test without `-race` for the edit loop; `service-check` keeps the race gate.
- `make dist-verify` now compares the whole installed wheel set with the declared deliverables (`resembl/` plus dist-info, no `service/` tree in wheel or sdist), not only two-build byte equality, so an undeclared artifact cannot ride the release in. `tests/test_collection_guard.py` requires every `tests/test_*.py` with a declared test to appear in `pytest --collect-only`, so a test file collected nowhere fails instead of running nowhere.
- Benchmark and single-test runs now name their build mode instead of reporting a silent pass: `tests/test_bench.py` records `build_mode` in its stats and prints it (Python version plus `benchmark-enable`/`benchmark-disable`), `make test-one` refuses a benchmark test without `PYTEST_ARGS='--benchmark-enable'` instead of running it disabled, and `resembl-service -version` (logged at startup) names `optimized` shipped mode versus a `race-instrumented` build, so a figure from an unoptimized or instrumented run cannot be read as the shipped mode.

- The file-replace cache test asserts on Windows that the served database cannot be replaced while `serve` holds it (`os.replace` raises `PermissionError`, so `db_restore` fails there instead of swapping the file), and that the served find is unchanged. It replaced the file unconditionally, which only POSIX allows.
- The suite-isolation test closes the connection it reads the user database with (a `sqlite3` connection's `with` block commits but does not close), so Windows can delete the temporary directory; the test now asserts the file is no longer held open.
- Three fuzz harnesses drive the shipped code instead of a copy of it: `fuzz_find_batch_request.py` and `fuzz_find_pinned_request.py` call `_handle_find_batch` and `_handle_find_pinned` on a socketless handler and assert on its answers, with only the database step stubbed; `fuzz_yara_escape.py` parses the rule `snippet_export_yara` writes, now rendered by `resembl.core._yara_rule`. Each catches a defect injected into its handler, which the copies could not. (D-engines10-512)
- Five concurrency tests prove their guard without a timeout or a sleep: the pinned-snapshot writer runs with SQLite's busy timeout at 0, so the held fence makes it fail at once; the two `db_clean` tests and the template-cache and sampling-generator races wait until the other threads reach the guarded lock (`tests/lock_probe.py`). Each fails with its guard removed. (D-engines10-528)
- Four user docs match the code: the README's first `find` example queries the full `MOV EAX, EBX` it added (`MOV EAX` alone finds nothing); the tutorial says register normalization does not make ARM and x86 builds similar (a two-argument add scores a hybrid 31.9); `docs/flowcharts.md` shows `find`'s automatic reindex and says lookups are not constant-time; `docs/user_stories.md` describes the two color roles resembl renders instead of statuses it never shows. (D-engines10-529)
- `docs/THREAT_MODEL.md` no longer states four behaviours the code does not have: `RESEMBL_SEED` changes the rows `stats` samples and seeded request ids, not fingerprints (those use the constant `MINHASH_SEED`); `add` takes no `--force` (the list now names the ten commands that do); the name search builds no `LIKE`; the config lock waits 30 s, not 5 s. (D-engines10-526)
- The Go service releases a custody slot when the engine answers `409`, `/find-pinned`'s index identity mismatch, which it answers before running any query. The slot stayed held, so after any write to the served database, `concurrency` such answers filled the custody directory and every later query answered `503 capacity unavailable`, across restarts. (D-engines10-506)
- `make backup-restore-drill` walks the backups newest-first by the timestamp in the filename and falls back to the next older copy when a restore or verify fails, as `backup-drill` and `docs/restore.md` describe. It restored the copy with the newest modification time and stopped at the first failure, so a hand-copied older backup or a corrupt newest one decided the drill. Both drills keep their scratch copies under `.scratch/` instead of `mktemp`'s default, a tmpfs on Linux. (D-engines10-525)
- `AGENTS.md` and `CONTRIBUTING.md` name uv 0.13.10, the version CI installs, and `AGENTS.md` says the `Makefile` checks the lock once in `sync` and then runs `uv run --frozen`, where it claimed every `Makefile` command passed `--locked`. `tests/test_ci_images.py` holds the stated version to `.github/actions/setup-uv/action.yml`. (D-engines10-523)
- `benchmarks/benchmark_scale.py` stops with the failed command's exit code and output when `import`, `find` or `reindex` exits non-zero, as `benchmark.py` does; it timed and printed the failure as a result. (D-engines10-522)
- `docs/http_api.md`'s Errors table lists `401` (a missing or wrong bearer token), the `403` for a computed endpoint on a non-loopback bind without a token, and the `503` `/find` and `/find-batch` answer when the index is missing; the metrics section names `/find-pinned` and `/runtime-generation` among the labelled paths. `tests/test_http_api_doc.py` checks both against the server. (D-engines10-520)
- Two suite tests check output, not only the exit code: the thin-client test reads the top match the server returned, and `test_reindex_command` stores a 64-permutation fingerprint and asserts `reindex --force` rewrote it, and the stamp, at 128. (D-engines10-519)
- The suite's pooled-connection cache test renames the top match from another connection and asserts the answer shows the new name. It asserted only that a fresh dict came back, which a cache hit also returns, so it could not fail. (D-engines10-518)
- The suite's file-replace cache test asserts the documented contract: a database renamed over the served file (as `db_restore` publishes) is served from the result cache until `serve` restarts. It claimed a removed file fingerprint caught the replace, and passed only because its in-place copy happened to change the SQLite change counter. (D-engines10-517)
- `resembl merge` stores a new snippet's names as `add` does (NFC, surrounding whitespace removed, JSON-encoded) instead of copying the source's `names` text. A source spelling names as raw UTF-8, padded, or with a needless escape left names that `Snippet.get_by_name` could not find. (D-engines10-530)
- `fuzzers/fuzz_snippet_names.py` asserts what its docstring promised: in a row spelled the way resembl writes names, `Snippet.get_by_name` and `snippet_search_by_name` find each accepted name. It checked only types and repeatability with a random probe. (D-engines10-514)
- `fuzzers/fuzz_pinned_snapshot.py` stores a fuzzed `Inf` as `lsh_meta.threshold` and asserts `index_digest` refuses it with `ValueError`, and writes the other fuzzed scalars to `app_meta`. Its guard (`isinstance(..., object)`) was always false, so neither insert ran. (D-engines10-513)
- `fuzzers/fuzz_http_handler.py` reports a `500` as an undocumented status, as its docstring says; it accepted one, so a request that made a handler raise passed the fuzzer. (D-engines10-511)
- `resembl compare`'s hybrid score uses the configured `jaccard_weight`, as `find` does; it always used 0.4, so with `jaccard_weight = 0.8` one pair scored 70.5 in `compare` and 56.3 in `find`. A fingerprint `compare` recomputes from code uses the configured `ngram_size` and `num_permutations`. `snippet_compare` takes those three as keyword arguments with the old defaults. (D-engines10-509)
- `resembl serve` (with or without `--stateless`) exits 1 at startup when the configured `lsh_threshold` leaves fewer than 2 LSH bands at `num_permutations`, naming both. A stateless server started and then answered every request 400, `GET /scheme` included, which the backend reports as its own malformed request. (D-engines10-507)
- `benchmarks/benchmark.py` works in a new temporary directory and no longer writes or deletes `data/` and `benchmark.db` in the checkout; `data/` is where the README's `generate_data.py` example writes. `benchmarks/benchmark_scale.py` refuses an existing `--data-dir` or `--db` instead of deleting it before the run. The suite's benchmark test deleted `data/` too, before and after the run. (D-engines10-521 residual)
- While `resembl serve` drains after SIGTERM or Ctrl-C, every answer carries `Connection: close`. A pooled keep-alive client (the backend uses Go's default transport) kept a connection the draining server answered on and sent its next call over it after the process exited, which failed with a broken pipe; it now opens a new connection, as Go's own `Shutdown` arranges. (D-engines10-505 residual)
- The test suite no longer reads or writes the developer's own database, config or cache. It isolated itself with the unprefixed `DATABASE_URL`, which an exported `RESEMBL_DATABASE_URL` outranks, and an exported `RESEMBL_CONFIG_DIR` was used as is, so `make test` or `make check` added, merged, reindexed and deleted snippets in the user's database and wrote `config set` values into the user's config (one such value then failed three tests). `tests/conftest.py` removes both database variables and points `RESEMBL_CONFIG_DIR` and `RESEMBL_CACHE_DIR` at a per-session temporary directory before any test runs. (D-engines10-527)
- `find --no-normalization`, and `POST /find` / `/find-batch` with `"normalize": false`, answered no matches even
  for the exact text of a stored snippet: the query was fingerprinted from raw tokens and probed into an index of
  normalized fingerprints, so the two shared no shingle. Candidates now come from the normalized index, and each is
  kept only when the Jaccard of raw-token fingerprints (its stored code fingerprinted again) reaches the threshold;
  that Jaccard ranks it. A renamed register or changed immediate still drops out (D-engines10-003).
- Fingerprinting a long listing no longer allocates memory in proportion to its shingle count times the permutation
  count. `MinHash.update_batch` built one `(shingles x num_permutations)` uint64 array plus same-size temporaries,
  1 KiB per weighted shingle at 128 permutations, so one `/band-keys`, `/score` or `/find` listing under the 8 MiB
  body cap could exhaust the shared server: a stateless server under a 1 GiB address-space limit answered 500 to a
  100,000-line listing of distinct names. It now folds 4096 shingles per pass, with the same fingerprint (the
  minimum is associative), and answers 200 to a 500,000-line listing at 421 MB peak resident memory under that
  limit. (D-engines10-001)
- `resembl merge` of a source whose collection name is not in Normalization Form C or carries padding (a database
  written before names were normalized) adds its snippets under the normalized collection. The collection row was
  created under the normalized name and the snippet row kept the source's spelling, so the destination's foreign key
  refused the insert, and the merge answered "merge collided with a concurrent writer" with no other writer and
  kept the 5,000-row chunks it had already committed. (D-engines10-501)
- `resembl merge` checks each source row's checksum against its code. The checksum was copied as the primary key
  unchecked, so a source could store any code under the checksum of other code; a later `resembl add` of that other
  code then became an alias of the planted row, and `find`, `show` and `export` answered the planted code under the
  user's name. A row keyed by the checksum its code has today merges as before. A row keyed by the checksum its code
  had before 4.0.0 collapsed whitespace (4.0.0 kept such rows unmigrated) merges into the destination's row under that
  same key when there is one, and otherwise under today's checksum, joining any row of the same code the merge already
  holds. A row matching neither is skipped, with a warning and in `skipped`. A source written before 3.0.0's NFC
  checksums keeps its non-ASCII rows out until it is re-imported, as that release required. (D-engines10-502)
- `resembl reindex` fingerprints at the configured `num_permutations`. It always used 128 and stamped 128, so on a
  database configured otherwise the next `find` (or a running `serve`'s next find) saw the stamp differ and rebuilt
  every fingerprint again, and `verify`'s advice to run `reindex --force` cost two full rebuilds. (D-engines10-504)
- `resembl add NAME "a; b"` stores both statements: on one line `;` separates statements, as it already did for
  `find --query`. It started a NASM comment, so `add memcpy "mov ecx, ebx; add eax, 1"`, `add`'s own help example,
  stored only `mov ecx, ebx` and became an alias of any snippet holding that instruction, and `find --query` with the
  same string could not find it. A one-line `add` with a trailing `; comment` now stores the comment text as a second
  line; put such code in a file or on several lines. (D-engines10-503)
- `benchmarks/benchmark.py` and `benchmarks/benchmark_scale.py` point every database variable resembl reads at their
  scratch database. They set only `DATABASE_URL`, which an exported `RESEMBL_DATABASE_URL` outranks, so on such a
  machine the benchmark imported its generated functions into the user's own corpus (and `benchmark_scale.py` also
  served and reindexed it), then deleted only its own empty file. (D-engines10-521)
- `resembl serve` (and `serve --stateless`) drains on SIGTERM or Ctrl-C: it stops accepting and answers the requests
  already in flight, for up to 30 s (`resembl.cli.SERVE_DRAIN_SECONDS`, the Go service's bound), before it disposes
  the engine and exits; a second signal exits at once. It exited at once, so every rolling restart of the engine cut
  off the similarity calls in flight with no answer. `resembl.server.serve` is annotated with the server class it
  returns. (D-engines10-505)
- The index migration every command runs when it opens the database sends MySQL and MariaDB statements they accept:
  the indexes are built from the models' definitions (with the prefix length a TEXT column needs) and dropped with
  `DROP INDEX name ON table`, and MySQL's "already exists" and "nothing to drop" errors (1061, 1091) stand for the
  `IF [NOT] EXISTS` it lacks. It sent `CREATE INDEX IF NOT EXISTS` and a table-less `DROP INDEX`, which MySQL refuses,
  so a `mysql+pymysql://` database could not be opened. Verified by compiling the statements with SQLAlchemy's MySQL
  dialect, not on a MySQL server. (D-engines10-510)

## [5.4.2] - 2026-12-01

### Fixed

- CI installs uv 0.13.10 with the installer hash astral publishes for it. 5.4.1 moved the pinned uv from 0.13.6
  to 0.13.10 and kept 0.13.6's installer hash, so from 2026-11-28 every Python CI job (Test Suite, Pylint, Build,
  SBOM, Code Coverage) failed at installing uv and no test ran in CI. The 5.4.1 wheel and sdist were built
  outside CI; this release's are built and attested by the `Build` workflow. A test holds the uv version and its
  installer hash to one recorded pair.
- The Go version check accepts the service build image pinned by patch and digest
  (`golang:1.27.4-alpine@sha256:...`), and requires that patch to be the one `service.yml` pins. It looked for
  `golang:1.27-alpine` and failed on main from 5.4.1.
- The 5.4.1 notes sit under a bracketed `## [5.4.1]` heading below `[Unreleased]` with their compare link, and
  SECURITY.md names 5.4.1 as the current release. The section was above the preamble and unbracketed, so the
  release tests found no section for the manifest's version.

## [5.4.1] - 2026-11-28

- Refresh the Python dependency graph, CI action pins, and Go service build image.

## [5.4.0] - 2026-11-15

### Added

- `resembl serve --stateless` reads a bearer token from `RESEMBL_SERVE_TOKEN` (environment only). With it set, every path but `/health` answers `401` without `Authorization: Bearer <token>`, and a non-loopback bind needs no `--allow-unauthenticated` and answers `/score`, `/band-keys`, `/scheme` and `/metrics`, so stateless replicas can run behind a load balancer again: since 5.0.0 a non-loopback bind refused those four endpoints with `403` whatever the opt-in, which left the documented replica mode serving only `/health`. The token is 32 to 256 RFC 6750 `b64token` characters; a malformed value, or a token without `--stateless`, fails startup. To run replicas, set the variable from a secret and send the header from the client.

### Fixed

- `docs/http_api.md` listed `POST /scheme` (the endpoint is `GET /scheme`) and showed a non-loopback stateless example that answered `403` to every computed endpoint.

## [5.3.0] - 2026-11-13

### Fixed

- Preserve both UTF-8 bytes when escaping C1 controls in YARA patterns instead of matching a different single byte.
- Preserve shutdown interrupts arriving as a request thread starts, so SIGTERM cannot be replaced by a duplicate semaphore release that keeps the server alive.
- Skip corrupt stored alias JSON in name lookup and search while preserving the original metadata and refusing mutations until malformed aliases are repaired.
- Refuse timestamp offsets that would normalize outside Python's UTC date range, preserving the original stored text instead of raising an overflow.
- Keep portability fixtures on one Windows drive, close restored test databases before cleanup, run recipes with a POSIX shell, and emit backup candidate paths with LF line endings. Fuzz tail checks now mutate unused values within the fingerprint rather than append malformed bytes.
- MySQL can create the snippet history timestamp index by indexing a bounded TEXT prefix without limiting stored timestamps.

- Clarify database setup, benchmark cleanup, durability warnings and restore documentation.

## [5.2.0] - 2026-11-13

### Changed

- Advance the minor release line for the coordinated engine release.

## [5.1.0] - 2026-11-12

### Fixed

- Pinned batch queries enforce the same 8 MiB response cap as the local adapter while assembling results, including query labels and JSON overhead, preventing individually bounded replies from accumulating into an oversized batch.

- Named shared-memory SQLite connections now share the process-local rebuild fence across engines, preventing concurrent clean from dropping an in-progress index. Filename-less SQLite databases use one fallback lock, including private scratch databases; separate file databases keep independent locks.

- The Lambda HTTP adapter rejects events with a missing or empty HTTP method with a JSON 400 before dispatch, instead of interpreting them as GET requests.

- Correct the library search reference: every candidate fingerprint is read, and full-row fetches can exceed the requested top-N despite score-bound pruning.

- Qualify the warm-query scaling claims: recorded benchmark timings are preserved, while crowded LSH buckets increase candidate scoring work.

- Correct the HTTP reference: an unsupported OPTIONS request includes a JSON error body; only HEAD suppresses it.

- The Lambda adapter preserves a handler's explicit `Content-Length` on HEAD responses instead of replacing it with zero when the handler correctly omits the body.

- The Lambda HTTP adapter keeps the handler's JSON error body for `head` and other case variants. Only the exact `HEAD` method suppresses a response body, matching the HTTP service.

- Malformed requests on a reused HTTP connection no longer inherit the previous request's correlation ID or route in metrics. Failures before the target is parsed get a fresh ID and count under `other`.

- Very large integer settings no longer crash configuration loading or the thin client during a float conversion. Bounded settings warn and keep their defaults; `top_n` keeps its documented unbounded positive integer range.

- The Python HTTP server rejects duplicate Content-Length and all Transfer-Encoding fields with 400 and a closed connection before reading a body or dispatching a route. Conflicting framing can no longer be ignored while a request runs.

- Restore copies through an exclusively created private temporary file instead of a predictable PID filename, so a planted file link cannot redirect the copy and overwrite another file.

- Runtime verification now stops reading a manifest at its 2 MiB limit plus one detection byte. An oversized manifest is refused without first allocating memory for the whole file.

- The Go service accepts ASCII case variants of the Bearer authentication scheme, as HTTP requires. Credential bytes, resource and verb remain exact, and the existing whitespace policy is unchanged.

- SQLite engines over the same database file now share the process-local rebuild lock, including relative paths and symlinks. A concurrent clean through another engine can no longer erase rows during a rebuild and leave an incomplete index marked complete. Separate processes remain outside this lock.

- Go service error logs apply the existing path filter to backend and adapter errors, so CR/LF and ASCII terminal controls cannot escape their log record.

- Database URL passwords are masked in messages and logs even when the URL has an empty username, so password-only credentials are not printed by client failures or merge progress.

- Database URL masking also covers literal slashes and whitespace accepted by SQLAlchemy's user-info parser, instead of exposing those passwords in client failure messages.

- Database URL query values are all redacted in diagnostics, including dialect-specific secrets and ordinary options. Query key names remain visible, including percent-encoded names, so operators can see which settings were supplied.

- A server bound to a custom loopback IP such as `127.0.0.2` now accepts that exact IP in the Host header, with or without its port. Only that literal is added to the existing allowlist; IPv6 bind literals use brackets.

- A write committed during a warm find no longer leaves the pre-write result cached as current. The next lookup sees the changed corpus instead of serving stale candidates until another write.

- Server shutdown no longer raises a Unicode decoding error when its port file was replaced with non-UTF-8 contents. Cleanup leaves the replacement untouched.

- Both warm find clients handle JSON decoder recursion failures as malformed replies: the thin client reports its usual error and the CLI falls back to the local query without deleting the server's port file. This also covers recursion failures while reading HTTP error bodies.

- The Go service now refuses to dispatch when persisting a custody claim fails, retains the occupied slot for operator repair, and reports release persistence failures. Windows directory sync remains best effort; directory open and close errors propagate on every platform.

- The Go service releases an in-process query slot after a completed engine response even when client cancellation races with completion. Later requests no longer remain stuck at 429; uncertain timed-out executions still retain capacity.

- `resembl-find` strips terminal controls from displayed match names, checksums and error messages, matching the main CLI. JSON output preserves the original values with normal JSON escaping.

- Find clients reject malformed result columns and non-finite scores before rendering or reporting JSON success. Batch replies must also preserve the requested queries and entry count; the CLI falls back to its local query on an invalid reply.

- The Go service rejects request bodies containing invalid UTF-8 with 400 instead of silently replacing query bytes, and rejects invalid UTF-8 engine results with 502 instead of forwarding malformed JSON text.

- The Go pinned batch adapter returns the same `results` envelope and per-entry `query` fields as the Python batch endpoint. Invalid query entries report their own error while valid entries continue. Transport and snapshot-proof failures still fail closed.

- `resembl serve` rejects a body shorter than its declared Content-Length with 400, even when the received prefix is valid JSON, instead of running an incomplete request.

- Python and Go servers reject request IDs containing C1 controls or Unicode line separators and strip those characters from logged paths, preventing supplied values from splitting a log record.

- `resembl serve` refuses Content-Length values containing signs or separators rather than interpreting them as Python integers. Invalid lengths also close connections after an early route refusal.

- The Go service releases durable execution capacity after completed engine validation rejections (400 and 413), preventing malformed parameters from exhausting all slots. Other engine errors and transport failures still retain capacity.

- The Go service treats truncated or oversized engine error bodies as transport failures instead of completed rejections.

- The Go service waits for graceful shutdown to finish draining queries before exiting, so a stop signal does not interrupt active requests and orphan their custody slots.

- JSON scalars and arrays returned by a warm server no longer crash find clients. `resembl-find` reports a malformed response, and the CLI falls back to its local query without removing the server advertisement.

### Changed

- Dependencies refreshed to their latest releases, with the declared minimums
  raised to match (among them `sqlalchemy` 2.1.8, `duckdb` 2.0.0, `typer`
  0.29.1, `pylint` 4.1.3 and `black` 26.10.1). The Go service moves to Go
  1.27 (`golang:1.27-alpine`, go1.27.4, in the image and the `Go service`
  workflow) and `aws-lambda-go` 1.55.1; `make service-check` now needs Go
  1.27 or newer.

## [5.0.0] - 2026-11-09

### Added

- `resembl restore BACKUP [--dest PATH] [--force]` copies a verified backup over the live database (single-file copy, stale `-wal`/`-shm` removal, atomic rename, post-restore `verify` through a fresh engine on the restored file) and refuses unverifiable backups instead of overwriting the live store with a corrupt copy. `make backup-restore-drill BACKUP_DIR=...` proves the full restore path on a throwaway live path. `resembl backup` now reports `shared_volume: true` and the CLI exits 1 when the backup directory shares a volume with the live database, unless `--force` accepts the risk; see `docs/restore.md`.
- The wheel and sdist now ship the `resembl/py.typed` marker (via `MANIFEST.in`), so type checkers treat `resembl` as typed on install.

### Fixed

- `ngram_size` is now capped at 32 in `config.toml`, the CLI and the `serve` request validation: an unbounded value turned shingle construction into quadratic memory on large snippets, and an explicit in-range key such as `ngram_size = 1000000` previously passed every gate. A value above the cap is warned about and ignored in the config file (keeping the default), and refused with a clean usage error / 400 on the CLI and HTTP. The cap is generous headroom over real configurations (2-5); the Go service log and the Python server now record authentication refusals (forbidden host, non-loopback gated endpoints) so token-brute-force and rebinding probes leave a trace.

- `make service-check` now builds both Go binaries with `-ldflags='-s -w'` like `service/Dockerfile`, so the local check produces the shipped bytes instead of a larger unstripped binary; the Go service workflow now installs the exact Go patch pinned by the Dockerfile digest instead of resolving the latest patch from `go.mod`, so CI and image binaries agree.
- The CodeQL, dependency-review and release-drafter workflows now declare the same `defaults.run.shell: bash` (`set -euo pipefail`) as the other workflows, so a failed command in a pipeline cannot pass silently if one of them later gains a `run:` step, and the service Docker build context now excludes `*.duckdb`/`*.duckdb-wal` (DuckDB corpora, like the SQLite ones) so local DuckDB data cannot enter the image.
- Documentation now matches the tree: the README project-structure listing names `resembl/clock.py`, the DuckDB extra instruction reads `uv sync --extra duckdb` (instead of the environment-only `uv pip install`), and the `SnippetVersion` API-reference section notes the table has no production writer, matching `resembl/models.py` and the `version` command's always-empty history.
- `db_verify_backup` and `resembl verify-backup` now take `--max-age-days` / `max_age_days`: a backup whose manifest `created_at` is older than the bound fails as stale (a hard failure), measured against the logical clock (`RESEMBL_NOW`), not mtime, so a directory whose newest copy silently ages past the RPO target is reported instead of passing on contents alone. Legacy manifests without `created_at` are skipped. See `docs/restore.md`.
- **Breaking:** every `resembl` command (except `--version`/`schema`, which answer before the database is opened) now fails startup with exit 2 when `config.toml` exists but is malformed or unreadable, instead of running on built-in defaults with an `ERROR` log line and exit 0: `load_config` keeps its report-and-default contract for library callers (and `serve` already failed this way), but a CLI `find`/`stats`/`list` that silently discards a tuned `top_n`/`lsh_threshold` answers a different result set than the operator configured. Scripts that relied on a malformed config being ignored now get a startup failure; fix the file to proceed.
- `serve_allow_unauthenticated_get` (and therefore `RESEMBL_SERVE_ALLOW_UNAUTHENTICATED`) now treats `0`, `false`, `no`, `off` (case-insensitive) as an explicit opt-out instead of authorizing a non-loopback bind: a conventional `=0` exported by a base image or an earlier deploy no longer silently opens the unauthenticated corpus read (R1). `1`/`true`/`yes`/`on`/any other non-blank value still opts in.
- The Go service's `PinnedSQLiteEngine.FindBatch` now forwards the request's find parameters (`top_n`, `threshold`, `normalize`, and the rest of the `/find-batch` body) into each fanned-out `/find-pinned` query instead of dropping them: a batch that named them previously searched every query with the engine defaults while reporting success.
- A held config-file lock now times out immediately when `RESEMBL_NOW` is set instead of spinning forever: the pinned monotonic reading never advances, so the old `start + 30s` deadline never fired and a contested `update_config` hung instead of raising `TimeoutError`.
- The Go service's `RESEMBL_NOW` validator now matches the Python `parse_instant` it mirrors on every offset spelling: it accepts the hour-only (`+00`), colon-less (`+0000`, `+000000`) and offset-with-seconds (`+HH:MM:SS`, `+HHMMSS`) forms Python accepts, and rejects out-of-range offsets (`+24:00`, `+23:60`) that Go's `time.Parse` previously accepted, so one process no longer validates a pin the other fails fast on.
- `resembl.cli` now imports `db_stats` from `resembl.diagnostics`, the module that actually defines it, instead of through the compatibility re-export in `resembl.core`: the CLI no longer reaches a statistics function through the core that merely forwards it.
- `resembl.core._duckdb_sql_literal` now records why it stays in `core` rather than moving into `resembl.lsh` next to `sql_text_literal`, so a later cleanup does not fold two differently-shaped literal helpers into one.
- The Go query service's overloaded-concurrency answer is now `429` with `Retry-After: 1` instead of `503`, so clients can distinguish a full slot pool (retry shortly) from a dead engine (fail over); the `{"error": "busy"}` envelope is unchanged.
- The Go service RESEMBL_NOW validator now agrees with the Python clock on every offset spelling: it accepts offset-with-seconds forms Python accepts and now rejects out-of-range offsets Go silently accepted, so a pin can no longer validate in one process and fail fast in the other. A contended config-file lock under a pin now times out deterministically instead of busy-spinning forever.
- `create_db_engine` now enables `pool_pre_ping` and a 30 s `pool_timeout` (except on SQLite's in-memory pool, which rejects the timeout), so a PostgreSQL/MySQL connection closed by the server behind the pool is discarded on checkout instead of failing the first statement on it and an exhausted pool no longer blocks indefinitely.
- The pinned clock (`RESEMBL_NOW`, `timestamp_now`, `monotonic_now`, `_retry_sleep`) moved from `resembl.models` to a new standard-library-only `resembl.clock`, re-exported from `resembl.models` for compatibility: `resembl.config`, `resembl.cache`, `resembl.core`, `resembl.cli` and `resembl.server` no longer import the ORM tables just to read a monotonic clock or a retry wait, so `import resembl.config` stays off the SQLAlchemy/sqlmodel stack the same way `resembl.find_client` stays off it via `resembl.paths`.
- `db_backup` now logs a warning when the backup directory shares the live database's filesystem device (`st_dev`): a co-located backup protects only against a deleted file, not instance/disk loss, and the silent downgrade is now visible before the disaster.  `make backup-drill` now walks newest-first by the timestamp embedded in the filename (the same `_db_backup_candidates` order `db_backup` retains and prunes by) instead of `ls -t` mtime order, copies the manifest and config/runtime sidecars under their original names so `verify-backup` cross-checks the manifest rather than reporting "no readable manifest", and fails loud when `BACKUP_DIR` is not a directory; `docs/restore.md` now states the drill covers SQLite only and gives the DuckDB/PostgreSQL/MySQL scratch-copy procedure.  The two tracked `.resembl-pre-delete-backups/*.json` manifests that shipped before the gitignore existed are untracked from the tree.
- `make dist`'s wheel normalization now runs on the uv-managed interpreter instead of the host's bare `python3`, so a build machine without a pinned Python (or with a different one) no longer produces wheel bytes that differ from CI.
- `make sbom` output is now reproducible: the CycloneDX inventory's random `serialNumber` UUID and wall-clock `metadata.timestamp` are normalized from `SOURCE_DATE_EPOCH` and the lockfile digest, so two runs of the same commit produce identical bytes and a diff between releases shows a real dependency change.
- **Breaking:** `resembl serve --port` outside 0-65535 now exits 2 with a clean usage message instead of dumping a traceback and exiting 1: the socket layer raises `OverflowError` for an unbindable port, which is not an `OSError`, so the old handler missed it. A script that branched on exit 1 for an unbindable port must now handle exit 2.
- `RESEMBL_NOW` without an offset is now documented and tested as UTC, never the host's local zone: a pinned replay previously had an undocumented naive-pin rule, so two hosts in different zones could stamp different `created_at` values from the same pin.
- **Breaking:** `resembl serve` now fails startup when `config.toml` exists but is malformed or unreadable instead of binding with built-in defaults: `load_config` keeps reporting and defaulting for interactive commands, but a warm server answers every `find` from the config, so a silently discarded tuned threshold would serve a different result set than the operator configured. Scripts that relied on `serve` binding with defaults despite a malformed config now get a startup failure; fix the config file to proceed.
- `make check`'s type gate passes again: the five-column content-hash query in `resembl/core.py` carries a scoped `# type: ignore[call-overload]`, since SQLModel's generated `select` overloads cap at four columns and a 5.0 release of SQLAlchemy broke the implicit fallback the tree relied on.
- The clispec schema now declares `serve` as `idempotent` instead of `non_idempotent`: a second start for the same database reports the already-running server and leaves the database unchanged, so a retry is safe.
- CI now lints `benchmarks/` in the pre-commit hook as well as in the Makefile and the pylint workflow (the hook had been left on the old scope when the benchmark scripts moved out of `tests/`, so a finding there could pass locally and fail remotely); the SBOM workflow validates its JSON with the uv-managed interpreter instead of the runner's bare `python3`; and the uv installer fetch refuses non-HTTPS redirects and retries transient failures. No behavior change for contributors beyond the hook now covering `benchmarks/`.
- The clispec schema now declares `clean` in its `confirmation_required` error and adds its `--force` confirmation bypass: the CLI already required a terminal (or `--force`) for `clean`, but the schema document omitted it. The schema now also declares the `--force` confirmation bypass for `merge` and `collection delete`: the CLI prompts (or refuses without a terminal) unless `--force` is given, matching the long-standing `clean` behavior.
- **Breaking:** `merge` and `collection delete` now honor `--force` as a real confirmation bypass instead of never prompting: a terminal run now asks for confirmation, and a non-terminal run without `--force` exits `1` with `confirmation_required` instead of proceeding unattended. Scripts that invoked `resembl merge <file>` or `resembl collection delete <name>` off a terminal without `--force` previously ran unattended and must now pass `--force`.
- The Go service's custody claim no longer fails when the platform cannot fsync a directory handle (Windows): the best-effort directory sync now matches the Python `_sync_dir` contract instead of returning the sync error and dropping the slot.
- The `resembl-service` container image now carries the `LICENSE` and `NOTICE` text at `/licenses/`: the image previously shipped only the binary with the GPL-3.0-only grant in an OCI label, so the license text did not accompany the copy as GPL-3.0 requires. `service/.dockerignore` now mirrors the root `.dockerignore`'s cache, docs and test exclusions, so the two contexts cannot drift again.
- The `resembl-service` image now also carries the `org.opencontainers.image.url` label (the repository URL) alongside `source`, so registries and scanners can resolve the project homepage from the image metadata alone.

### Added

- `resembl serve` now honors `RESEMBL_SERVE_ALLOW_UNAUTHENTICATED` as an environment alternative to `--allow-unauthenticated` for a non-loopback bind, and every command honors `RESEMBL_LOG_LEVEL` (an explicit `-v`/`-q` wins; an invalid value aborts the command) — so systemd/container deployments can configure the bind authorization and log level without rewriting the unit file when only the environment changes. `config.toml.example` in the repository root now documents every tuning key with its range and default.
- `make test-one TEST=<file-or-nodeid>` runs one test file or one test via the Makefile (e.g. `make test-one TEST=tests/test_cli.py::TestCLIConfig::test_config_unset`); without `TEST` it names the missing variable instead of running the full suite. Extra pytest flags pass through as `PYTEST_ARGS`.
- **Breaking:** `resembl backup` now also copies the `RESEMBL_RUNTIME_MANIFEST` file (when set) verbatim to a `<backup-stem>.runtime-manifest.json` sidecar beside each SQLite backup (mode `0600`), records its SHA-256 in the manifest as `runtime_sha256`, and `verify-backup` cross-checks it — a missing or mismatched sidecar fails verification. A host loss that took the manifest previously left `/find-pinned` unrestorable even when the corpus restored cleanly; see `docs/restore.md`. A backup directory that previously passed verification while a present runtime-manifest sidecar was missing or mismatched now fails it.
- `make backup BACKUP_DIR=<off-host-dir>` schedules the operator backup and `make backup-drill BACKUP_DIR=<off-host-dir>` proves the newest backup restores (scratch copy + `verify-backup` + `.restore-drill.log` record); both fail loudly when `BACKUP_DIR` is unset, closing the silent gap where no backup job ran and restore was never exercised. See `docs/restore.md`.
- `.resembl-pre-delete-backups/` is now ignored by git, and `docs/restore.md` calls out scheduled off-host backups and quarterly restore drills. The pre-delete backup directory held tracked corpus copies and WAL/SHM sidecars `verify-backup` rejects; the ignore keeps a backup that re-enters the tree from shipping corpus data with the repo.
- **Breaking:** `rm`, `clean`, and `collection delete` now take a verified pre-delete backup (`db_backup_for_delete`) before deleting; pass `--no-backup` to opt out. A failed backup aborts the deletion instead of proceeding unverified, closing the foot-gun where a destructive command had no restore point. On non-SQLite backends the backup raises `ValueError` and the deletion is refused, so a deletion that previously ran on PostgreSQL/MySQL/DuckDB now needs `--no-backup` to proceed (matching the pre-merge backup for `merge`).
- A caller-supplied `X-Request-Id` is now adopted end to end: the Go query service forwards the id it minted for the client to the Python engine (`LocalEngine` sets the header from the request context), and `resembl serve` adopts an incoming id (bounded to 64 chars and printable-only, so a log-forging or unbounded header falls back to a minted one) instead of reminting per hop. The Go service's logs, the engine's log records, and the `X-Request-Id` response header now quote one id for a request, so an operator can pivot from a service log line to the engine records that explain it. A client-caused engine rejection (4xx) is now logged at the Go service too, instead of being silent there.
- New fuzz targets cover the remaining untrusted-input readers: `fuzz_stored_metadata.py` drives the merge-source `names`/`tags` JSON readers (`_string_list_or_none` / `_source_lists_or_none`) with corrupt, deeply nested and non-list documents, `fuzz_runtime_manifest.py` drives the `/find-pinned` runtime-manifest reader (`verify_runtime`) with malformed, truncated and deeply nested manifests, `fuzz_find_pinned_request.py` / `fuzz_find_batch_request.py` drive the find-pinned and find-batch request gates, `fuzz_http_handler.py` drives the full HTTP request surface of the find server, and `fuzz_cli_display.py` drives the CLI output sanitizers (`_csv_safe` / `_csv_safe_tree` and `_display` / `_strip_controls`) that stand between a merge-sourced name and a spreadsheet cell or a terminal. Run them with `make fuzz FUZZER=<name>`; `make fuzz` and the CI smoke run pick them up automatically.

### Changed

- The benchmark scripts moved from `tests/` to the top-level `benchmarks/` package (`benchmarks/benchmark.py`, `benchmarks/benchmark_scale.py`, `benchmarks/generate_data.py`): they are standalone drivers, not tests, and living in `tests/` made the suite import them as `tests.benchmark`. Run them with `uv run --locked python benchmarks/benchmark.py` (or `benchmark_scale.py` / `generate_data.py`) instead of the old `tests/` paths.
- **Breaking:** `resembl serve` now refuses a non-loopback `--host` unless `--allow-unauthenticated` is given; it previously only printed a warning and bound the unauthenticated corpus to the network. Scripts and operators that launch `serve --host 0.0.0.0` without the flag now get exit code 1 instead of a running server. The Go `resembl-service` likewise now requires `-token-file` for a non-loopback `-listen`.
- **Breaking:** `snippet_list` now caps an unbounded call (`end=None`, no explicit `limit`) at 1000 rows so it cannot materialize the whole corpus (the `code` column included) in memory. Calls that relied on getting more than 1000 rows back now need `limit=None` explicitly with `end=None` for a full unbounded list, or `Snippet.stream_all` for a bounded-memory full scan. The unbounded and capped listings also return lightweight `Snippet` objects with empty `code` and `minhash` (only `checksum` and `names` are loaded); callers that need the code use a windowed call (`end` given), `Snippet.get_all`, or `Snippet.stream_all`.
- **Breaking:** `resembl.minhash.MinHash(hashvalues=...)` now raises `ValueError` for a value outside `[0, 2**32)` instead of silently truncating it on pack. Callers that passed larger values and relied on the truncated fingerprint now get an exception.
- **Breaking:** `monotonic_now` now raises `ValueError` for an unparseable `RESEMBL_NOW` instead of silently pinning every duration to `0.0`. A typo in `RESEMBL_NOW` now fails fast on any read path, not only on a stamping write; fix the env var to a valid ISO 8601 instant or unset it.
- `resembl/server.py`: scheme ids are no longer cached. The old `lru_cache` keyed on the canonical JSON of attacker-controlled parameters (`normalize`, `bands`, `rows`), so a client cycling them could grow process memory with the number of distinct parameter sets; each id now costs one probe fingerprint per request and retains no state. The serve result cache's version guard is now the `PRAGMA data_version` counter alone: the file-fingerprint pair did not catch a replaced database file either, so the pair was no stronger than the counter; a database file replaced under a running server requires that server to restart.
- **Breaking:** `resembl backup` now copies the live `config.toml` verbatim to a `<backup-stem>.config.toml` sidecar beside each SQLite backup (mode `0600`), records its SHA-256 in the manifest as `config_sha256` (`null` when no config existed), and `verify-backup` cross-checks the sidecar: a missing or mismatched sidecar fails verification instead of passing on the database copy alone. Backups written before this change have no sidecar; re-running `backup` writes a fresh one. A restore can now recover tuned config, not just the corpus; see `docs/restore.md`.
- **Breaking:** The `serve` port-file name now hashes the database URL with SHA-256 instead of SHA-1; stale `server_<sha1>.port` files from older versions are ignored, so a running server and any `find` client must be restarted once after upgrading (the client and server compute the name independently and will not discover each other across the rename).
- **Breaking:** `resembl serve` now answers `413` with the `{"error": "request too large"}` envelope to a request body larger than 8 MiB, matching the Go service and the Lambda proxy for the same cap; it previously answered `400`, indistinguishable from a malformed body. Clients that branch on `400` for oversized bodies must now handle `413`.
- **Breaking:** `cfg_similarity` now rejects non-integer counts and block sizes (NaN, infinity, bools, floats) with `ValueError` instead of returning `NaN` for a `NaN` block count, and clamps the cosine term so float rounding can no longer push the score just above `1.0`. Callers that passed fractional or non-finite counts and relied on a numeric result now get an exception.
- **Breaking:** `resembl backup` no longer reuses a retained backup that no longer verifies: a corrupt on-disk copy whose manifest hash still matches the live content is dropped and a fresh self-verified backup is written instead of reporting success for an unrestorable file; `verify-backup` now fails a backup with a `-wal`/`-shm` sidecar beside it, since a single-file restore would not carry those pages. A backup directory that previously passed verification while holding a WAL sidecar now fails it.
- **Breaking:** `resembl merge` now takes a verified pre-merge backup (`db_backup_for_delete`, SQLite only) before rewriting names, tags, collections, and fingerprint stamps; pass `--no-backup` to opt out. A failed backup aborts the merge instead of proceeding unverified. On non-SQLite backends the backup raises `ValueError` and the merge is refused, so a merge that previously ran on PostgreSQL/MySQL/DuckDB now needs `--no-backup` to proceed.
- **Breaking:** `resembl.minhash.MinHash(num_perm=...)` now raises `ValueError` for `num_perm == 2**32` instead of allocating its hash array and failing later in `minhash_pack` with a bare `struct.error`. Callers that constructed a 2**32-permutation fingerprint now get the exception at construction.
- **Breaking:** `resembl.scoring.minhash_new` now raises `ValueError` for a non-integer `num_perm` (including `bool`) or a count outside `2..4096` instead of delegating the rejection to `MinHash` or a downstream pack. Callers that relied on the old passthrough now get the exception at the call.
- **Breaking:** `RESEMBL_SEED` is now parsed as decimal only: a leading-zero spelling (`0123`, previously a `ValueError` under base-0 parsing) is now a valid decimal seed, and hex/octal spellings (`0x123`, `0o123`, previously accepted) now raise `ValueError` in the Python reader and fail startup in the Go service. A deployment that pinned a hex seed must rewrite it in decimal.
- **Breaking:** `resembl backup` content hash now includes the `minhash` payload. A backup taken before a reindex (new n-gram, new permutation count, or healed blob) no longer matches the live corpus hash, so it is not reused as current; the next `backup` writes a fresh copy instead of reporting success for a stale restore point.
- **Breaking:** `resembl backup` now exits `1` when the published copy fails verification, not only when its manifest could not be written. A script that treated a `verified: false` result as success must now read the exit code.
- **Breaking:** `score_hybrid` now raises `ValueError` for `bool` and non-numeric inputs (strings, `None`) instead of silently scoring `True` as `1` or raising `TypeError` from `math.isfinite`. Callers that passed a bool or string and relied on a numeric result now get a `ValueError` at the call.
- The `snippet_version_list` API gains an optional keyword-only `limit: int | None = None` argument to cap the version-history fetch; `None` keeps the historical unbounded behavior, and `limit <= 0` returns `[]`.
- **Breaking:** the Go `resembl-service` now requires a valid `Authorization` bearer token for `GET /metrics`, answering `403` without it, where an unauthenticated scrape previously returned the counters. A Prometheus scraper or dashboard that read `resembl-service`'s `/metrics` without a token must now present one. In the same change, `resembl serve` on a non-loopback bind now answers `403` for `POST /score`, `POST /band-keys`, `POST /scheme`, and `GET /metrics`, where those endpoints previously answered on a non-loopback `--allow-unauthenticated` bind; a monitoring or computed-endpoint client on a non-loopback bind must now bind loopback, or read via the find endpoints that keep their existing operator gate. `/health` stays open for probes on both servers.
- **Breaking:** `resembl serve` and `resembl backup` now fail fast when `RESEMBL_RUNTIME_MANIFEST` is set but the named file is missing or unreadable, instead of binding and answering `503` for `/find-pinned` (or writing a backup with no manifest sidecar). A deployment that set the variable without mounting the file must now mount it or unset the variable to start; a scheduled `backup` job with the variable set but the file absent now exits `1` instead of succeeding without the sidecar.

### Fixed

- `db_backup` no longer prunes or reuses backups by filename order: retention now sorts by file modification time, so a hand-supplied `assembly-*.db` with a late timestamp cannot make pruning delete the genuinely newest restore point, and the reuse scan finds the newest matching copy instead of a stale one. A retained backup with a `-wal`/`-shm` sidecar is dropped and replaced with a fresh single-file backup rather than returned as verified.
- `pinned_snapshot.index_digest` now rejects a non-finite `REAL` value in the snapshot tables with `ValueError` instead of crashing in `json.dumps` with an encoder-internal message, and serializes a `bool` snapshot value as its integer form so the digest matches what the writer stored. A stored `Inf` threshold is now a clean refusal.
- **Breaking:** `minhash_pack` now raises `ValueError` for a permutation count outside 2..4096 instead of emitting a blob that `minhash_unpack` rejects as implausible; `ResemblLSH.insert`/`insert_batch` skip such a fingerprint with a warning like any other unbandable item. Callers that packed a 1-perm or over-cap `MinHash` and relied on the unreadable blob now get an exception at pack time.
- `db_merge` now disposes the source engine when opening its session fails, instead of returning the error with the engine's connection pool still live for the life of the process.
- The Python HTTP server and the Go service no longer log a request path (or method) verbatim: control characters (including CR/LF) are stripped before the path reaches `logger.exception`/`log.Printf`, so a crafted URL cannot forge log lines; the 404 `unknown path` error message strips them the same way.
- `resembl serve`'s loopback guard now uses the full `127.0.0.0/8` loopback test (via `ipaddress`) instead of matching only `127.0.0.1`/`localhost`/`::1`, matching the server's own `Host` allow-list; the `resembl-find` thin client and the `resembl` CLI's warm-server request now bound the response body they read (16 MiB ceiling) instead of buffering it unbounded.
- `db_backup` no longer reports a reused backup as verified without re-verifying it: a backup corrupted after it was written is now replaced by a fresh verified copy instead of being handed back as the newest restore point. `docs/restore.md` now covers the DuckDB file-backed backup gap (stop-process copy, DuckDB 2.0 format pinning) and the `synchronous=NORMAL` OS-crash loss window, and the count-based retention flooding risk for logical-corruption restores.
- `db_merge` now skips a source row whose `names`/`tags` column is a deeply nested JSON document instead of aborting the whole merge: the JSON decoder recurses once per level and raises `RecursionError`, which is not a `ValueError`, so the corrupt-metadata guard now catches it and skips the row like any other unreadable metadata.
- The `/find-pinned` runtime-manifest reader now answers every malformed manifest (deeply nested document, truncated JSON, missing or directory path) with `ValueError` instead of letting `RecursionError` or `OSError` escape as a `503` with internal error text in the log.
- The on-disk JSON manifest readers (`_export_manifest_read`, `_db_backup_reuse`, and the manifest loop in `db_verify_backup`) now skip a deeply nested manifest instead of aborting the export, backup or verification: the JSON decoder raises `RecursionError`, which is not a `ValueError`, so the unreadable-manifest guard now catches it and treats the manifest as unreadable, matching the stored-metadata and runtime-manifest readers. A new fuzz target, `fuzz_manifest_readers.py`, drives all three readers with corrupt, deeply nested and non-shape manifests; run it with `make fuzz FUZZER=fuzz_manifest_readers.py`.
- `db_merge` now converges when two merges of the same source run concurrently: a chunk whose bulk insert hits a primary-key collision from the other merge is rolled back and the merge is re-run once, taking the existing-row path for the now-present checksums, instead of failing with a spurious `IntegrityError` and aborting the whole merge.
- CI runners are now pinned to versioned labels (`ubuntu-24.04`, `macos-15`, `windows-2025`) instead of the floating `-latest` labels, so a GitHub OS migration can no longer move the test platform under a green run; `tests/test_ci_images.py` now fails a workflow that reintroduces a `-latest` label.
- `db_merge` no longer returns raw driver/SQL error text to callers; the exception stays in the log and the return value names only the masked source database, so a hostile or misconfigured source cannot leak host, file-path, or SQL details through the merge error.
- `docs/THREAT_MODEL.md` now records the fsync-before-publish durability controls (`_sync_path` / `_sync_dir` in `resembl/core.py`) and the `.dockerignore` build-context exclusions for local databases and benchmark data, and its header now names the current 4.0.0 release instead of 3.12.0.
- `make install` now names the missing `uv` prerequisite (uv 0.12.13 or newer, with an install link) instead of failing with a bare `uv: command not found`.
- `make dist` no longer stamps the wheel with 1980 when GitHub Actions injects `SOURCE_DATE_EPOCH=0`: the epoch falls through to the HEAD commit time, so CI and local builds of the same commit produce identical bytes (an explicit operator value still wins).
- `parse_instant` / `timestamp_normalize` now treat the ISO 8601 `-00:00` unknown-offset form as not-an-instant (left verbatim) instead of silently stamping it as UTC, so an imported `created_at` with an unknown offset is no longer fabricated into a UTC instant.
- `docs/THREAT_MODEL.md` and `SECURITY.md` now record that `db_merge` masks credentials in its source-URL error path (`0afeba7`) and that `serve` answers `413` for oversized bodies (`2cd23c9`), and correct stale `file:line` references (including two out-of-range `resembl/scoring.py:1315` citations) so the model matches the code it describes.
- The service `Dockerfile` now runs `go mod download` before copying sources, so a source-only edit reuses the cached module layer instead of re-fetching every dependency; `service/.dockerignore` now carries the nested `**` database patterns and states that the root `.dockerignore` is the file Docker actually reads for the documented root-context build.
- The CLI warm-server client now logs a server refusal that arrives as a 200 `{"error": ...}` envelope before it falls back to the in-process path, so a server that only ever refused with envelopes is no longer silent in the operator's log.
- The Go `resembl-service` now drains in-flight queries on SIGINT/SIGTERM (`http.Server.Shutdown` with a 30 s bound) instead of being killed mid-request, so a stopped service no longer orphans custody slots and engine calls.

## [4.0.0] - 2026-11-05

### Fixed

- `resembl-find` (the thin client) now rejects a fractional float for an
  integer config field (e.g. `top_n = 2.9`) and falls back to the default,
  matching the `resembl` CLI's `config` loader; previously it silently
  truncated the value and searched with a different result set.
- Fixed documentation that contradicted the code: `docs/custom_database.md` claimed importing `Snippet` creates only the `snippet` table, when importing `resembl.models` registers and creates all six resembl tables; `docs/api_reference.md` now documents `snippet_search_by_name`, `snippet_name_add`, `snippet_tag_add`, `snippet_export_yara`, and `db_verify`, includes the `quiet` parameter on `snippet_delete`/`collection_delete`, and clarifies that `lsh_cache_save`/`lsh_cache_load` stamp metadata only and never load legacy pickle caches; the README project tree now lists `pinned_snapshot.py`, `runtime_attestation.py`, and `status_colors.py`.

- Trimmed whitespace in database and directory environment overrides and rejected boolean-style values in `config.toml` (including `"true"`/`"false"`) and in `resembl-find`, so a padded `RESEMBL_DATABASE_URL` opens the intended database and a mistyped boolean no longer becomes `1` or `0`.

### Added

- `snippet_search_by_name` now scans the name column in bounded keyset
  pages and stops as soon as the requested number of matches is found,
  so a common pattern no longer materializes the whole table's
  (checksum, names) rows before returning its first page.
- Go service `GET /metrics` now exposes `resembl_service_uptime_seconds` and a `resembl_service_request_duration_seconds` histogram (same buckets as the Python server); failure paths that previously answered `503` without a log record (custody unavailable, busy, capacity claim/release, invalid engine response, response write) now log with the request correlation id.
- Two new Atheris fuzz harnesses: `fuzzers/fuzz_yara_escape.py` covers the YARA export escaping (`_yara_string_escape`) and filename sanitizer (`_export_safe_filename`) with round-trip and traversal invariants, and `fuzzers/fuzz_config_file.py` covers the `config.toml` TOML reader (`_read_config_file`) over raw bytes, truncation, invalid UTF-8, and deeply nested documents. Both run via `make fuzz FUZZER=<name>`.
- `make bench` runs the microbenchmarks in `tests/test_bench.py` with `--benchmark-enable`; they are disabled by default so a plain `make test` never measures them.

### Changed

- Fingerprint stamp reconciliation now batches stamp reads in a single
  query rather than three separate lookups per write.
- The Go service now requires Go 1.26 everywhere: `service/go.mod`, `service/Dockerfile`, the Makefile and the docs named 1.25 while the Dockerfile built with 1.26, so a contributor with Go 1.25 got a toolchain switch instead of a named error.
- **Breaking:** Snippet checksums are now taken over a whitespace-collapsed
  normalized string. Before, `mov eax,1` and `mov  eax,  1` tokenized and
  fingerprinted identically but hashed to different checksums, so the same
  snippet was stored twice. Stored rows keep their old checksums (they stay
  findable by fingerprint); re-importing a snippet after upgrading writes it
  under its new checksum instead of deduplicating against the old row, and
  the duplicate appears in `find` until it is deleted by hand.
- The root `.dockerignore` (the context for `service/Dockerfile`, built from
  the repository root) now also excludes local databases and benchmark
  data, matching `service/.dockerignore`: sensitive corpus data stays
  out of the build context even though only `service/` is COPY'd.
- The Go service CI job now smoke-tests the built image by running
  `resembl-service -h` and checking its usage output, so a broken
  entrypoint or COPY path fails in CI instead of on an operator's host.

### Fixed

- A `config.toml` containing invalid UTF-8 or deeply nested TOML now yields the documented empty-config-plus-error answer instead of an uncaught `UnicodeDecodeError` or `RecursionError` traceback: `resembl/config.py:_read_config_file` and the thin client's `_load_config` catch both, matching their never-raise contract.
- The Go service no longer masks a warm-engine `4xx` (bad parameter, index mismatch) as `503 "engine unavailable"`: it relays the engine's status and `{"error": ...}` text, so a client-caused rejection is the caller's `400`/`409` again; engine `5xx` and transport failures still answer `503`.
- The Lambda event adapter now answers its own refusals (bad path/header, oversized body, oversized response) with the same `{"error": ...}` JSON envelope and `application/json` content type as the HTTP service, instead of an empty body.
- The Python server now rejects a boolean or numeric-string `threshold` / `jaccard_weight` (`true`, `"0.5"`) with `400`, matching the strictness the integer fields (`top_n`, `ngram_size`, `num_permutations`) and `/score`'s `jaccard_floor` already enforced instead of silently coercing them via `float()`.
- `docs/THREAT_MODEL.md` now records the Go service `/v1/find-batch` `501` on the pinned binary (the handler's `BatchEngine` assertion against `PinnedSQLiteEngine`, which implements `Find` only), the Go latency histogram and uptime gauges in `/metrics`, the Python `GET /health` database probe, and that the Go tree gets `gofmt`/`go vet`/`go test -race` via `service.yml` plus CodeQL SAST for both Python and Go.
- CLI logging now writes ISO-8601 timestamps (`%(asctime)s %(levelname)s %(name)s %(message)s`) instead of the bare `LEVEL:name:message` default, so log aggregators can parse and order records; unhandled server errors now log with traceback instead of relying on the stdlib default.

- Backups, manifests, config writes, and exports are now fsynced before
  being published (and the directory entry fsynced after the rename), so
  an OS crash cannot leave a half-written backup or export at its final
  name; a backup whose manifest cannot be written now fails instead of
  silently succeeding; `snippet_export` writes each file atomically instead
  of truncating the live export file first. Added `docs/restore.md`, a
  restore runbook covering instance loss, logical corruption, stale WAL
  sidecars, and periodic verify-backup scheduling.
- Backup files are now written mode `0600` (matching their manifests),
  and `resembl backup` exits 1 when the backup's manifest could not be
  written, so a complete-but-unverifiable backup is never reported as
  success; the restore runbook now requires removing stale WAL sidecars
  after the copy and recording each restore drill.
- `docs/http_api.md` and `docs/THREAT_MODEL.md` no longer describe the
  stdlib's header-less HTML `501` as the answer to an unimplemented verb;
  the handler answers the JSON `405` envelope for any unhandled verb
  (`resembl/server.py:1180` and `resembl/server.py:1168`), and the
  threat model now records the 96 handler-thread bound
  (`resembl/server.py:117`) and the Lambda event adapter
  (`service/internal/lambdaproxy/`, R18) instead of the removed claims.
  `SECURITY.md` now points at R13-R18.
- `CONTRIBUTING.md` now matches `AGENTS.md` on trunk-based development
  (commit straight to `main`, branch only for work that must not land
  yet) instead of requiring a feature branch for every contribution;
  the PR checklist no longer references an `upstream` remote or a pull
  request template that does not exist.
- `AGENTS.md` no longer claims the `SBOM` workflow attaches its inventory
  to a release; it uploads a 30-day artifact on `main` and on `v*` tags.
  It also states the actual `pygments>=2.21.0` floor from
  `pyproject.toml` instead of `2.20.0`.
- `resembl backup` reuse is now on the full corpus identity (names, tags, collection, not checksums alone), so an alias/tag change after a backup writes a fresh one instead of reusing the stale copy.
- `resembl backup` now re-verifies the published backup against its manifest (via `db_verify_backup`) before reporting success, and removes an unverifiable copy instead of leaving it as the newest restore point a drill would trust. Backup pruning never deletes the backup just written, even when the directory already holds more than `--keep` files.
- `resembl backup` is now idempotent: re-running it on unchanged content
  returns the existing backup instead of writing a new copy and pruning
  the oldest retained one, so a retried or double-scheduled run can no
  longer drain the retention window and delete a restorable copy.
  Backups written before this change carry no content hash and are
  never reused, so the first run after upgrading always writes a fresh
  backup.
- `resembl backup` now stamps its filename from the same logical clock
  as every other run output (`RESEMBL_NOW`), instead of a second
  hardwired wall-clock read: a replay pinned with `RESEMBL_NOW` now
  reproduces its backup filenames and manifests byte-for-byte, not
  just its database rows. Distinct backups at the same pinned instant
  keep distinct names.
- `AGENTS.md` no longer carries the historical 3.7.0 exception that
  released the Python 3.14 floor migration as a minor; the section now
  states the SemVer rule without that one-time exemption.
- `make service-check` now names the missing Go 1.25+ toolchain and where
  to install it, instead of failing with a bare `gofmt: command not found`
  on a machine without Go.
- `CONTRIBUTING.md` lists `service-check` among the `make help` targets
  and shows the `make test PYTEST_ARGS=...` form of the single-test loop.
- `mypy`, `pylint` and `black` gates pass again: `serve`'s return type
  no longer hides the server's `runtime_generation`, a long `config`
  line is split, and the semaphore acquire in `serve` carries its
  scoped `consider-using-with` disable.

### Changed

- **Breaking:** `score_hybrid` now raises `ValueError` for a non-finite
  input or one outside its domain (Jaccard and `jaccard_weight` outside
  0–1, Levenshtein outside 0–100) instead of returning an out-of-range
  score. Clamp or validate the inputs before calling it; callers that
  relied on the old lenient result now get an exception.
- **Breaking:** the `Found N candidates via LSH.` line in `resembl-find`
  now goes to stderr rather than stdout, so pipes that read stdout get
  only match rows (or the JSON document). Scripts that parsed that line
  from stdout must read stderr instead.
- `resembl.server.serve` accepts `db_url=None` for stateless mode, and
  the `-h` / `--help` short form is now available on the `config`,
  `name`, `tag` and `collection` subcommand groups as well as the top
  level. `resembl-find` accepts `--version`, `--quiet` / `-q` and
  `--verbose` / `-v`.
- `Collection.get_all`, `Snippet.get_all`,
  `Snippet.get_by_collection` and `SnippetVersion.get_by_checksum`
  gained an optional `limit: int | None = None` parameter. Existing
  calls are unchanged.
- The PostgreSQL and MySQL service containers in the test and coverage
  workflows are now pinned by digest, so CI tests against the exact
  database image that was reviewed rather than whatever the tag points
  at on the day. Dependabot's `docker` ecosystem watches those images
  (and the service Dockerfile's) for new upstream releases.
- `packaging` is declared as an explicit dev dependency: the fuzz-extra
  marker test imports it directly and no longer relies on it arriving
  transitively via `black` or `duckdb-engine`.

### Fixed

- `snippet_name_add` and `collection_create` reject an empty or
  whitespace-only name (after stripping and NFC-normalizing). Previously
  an empty alias could be stored and a whitespace-only collection name
  normalized to an empty primary key.
- A fractional value (e.g. `2.9`) for an integer config field is now
  rejected with a warning and the default kept, instead of being
  truncated by `int()` to `2`. Integral floats such as `128.0` remain
  accepted.
- Concurrent `snippet_add` / `snippet_add_batch` / `collection_create`
  calls for the same checksum or name now converge on the existing row
  instead of raising `IntegrityError`.
- A relative `XDG_CACHE_HOME` / `XDG_CONFIG_HOME` is now ignored, per
  the freedesktop base-directory spec, instead of being resolved
  relative to the working directory.
- `resembl collection create` prints the `ValueError` message for an
  empty name and exits 1 instead of propagating a traceback.
- `snippet_list` with a negative `start` and `snippet_search_by_name`
  with a non-positive `limit` now return an empty result instead of
  leaking rows from the start of the table (SQLite reads a negative
  `OFFSET` as 0 and a negative `LIMIT` as unbounded).
- `update_config` and `remove_config_key` now raise `ValueError` for an
  unknown key or a value outside the range `validate_value` allows,
  instead of persisting a misconfiguration the CLI would refuse; a
  present but malformed config file now raises `ConfigError` (an
  `OSError`) instead of being silently overwritten with defaults.
- `snippet_add` dedupes aliases by normalized name, so an alias that
  differs only in case or Unicode composition no longer creates a
  duplicate entry.
- Piped and HTTP text is decoded as UTF-8 instead of the locale
  encoding, and tags and stdin are case-folded and NFC-normalized
  before storage and lookup.
- Degenerate numeric inputs are guarded in the MinHash, config and
  stats paths: negative CFG block sizes raise `ValueError` instead of
  aliasing histogram buckets, and non-finite config values are
  rejected instead of propagating NaN into scores.
- `cfg_similarity` and average-similarity sampling skip stale
  fingerprints instead of counting them as zero-similarity pairs.
- The server now surfaces a startup index-build failure instead of
  serving an empty result set, and startup manifest and custody/release
  failures are no longer silently ignored.
- API error envelopes and method handling are unified across the Python
  and Go servers: unhandled verbs answer the JSON `405` envelope
  instead of the stdlib's header-less HTML `501`.
- The result cache is isolated from caller mutation, the singleflight
  race is fixed, and server threads are bounded with leaked connections
  closed.
- `tzdata` is now installed on Windows only (`sys_platform == 'win32'`)
  instead of on every platform; Linux and macOS continue to read the
  system zoneinfo database. On Windows with Python 3.15 or later it is
  now also installed (previously only below 3.15), so `--tz` resolves
  zone names there.
- Blank environment variables (`RESEMBL_NOW`, `RESEMBL_SEED`,
  `DATABASE_URL`, `RESEMBL_CACHE_DIR`, `RESEMBL_CONFIG_DIR`) are
  treated as unset, and unknown configuration keys are logged as
  ignored instead of silently accepted.
- A SQLite URI injection through a crafted database URL is blocked.
- `db_backup` filenames are stamped in UTC instead of local time, and
  backup verification now checks integrity and content hash against
  the backup's own manifest.
- `resembl-find` bound-checks its config values and rejects a
  non-positive batch size instead of sending an out-of-range value to
  the server.

### Added

- `resembl backup DIR` writes a consistent, restorable copy of the default
  SQLite database (via the online backup API, with a manifest holding the
  snippet count and fingerprint version, pruned to the newest 7 by default),
  and `resembl verify-backup PATH` checks a backup opens, holds every table,
  and matches its manifest. A restore is copying the file back to
  `assembly.db` and running `verify`; RPO is the time since the last backup.
  See `docs/man.md`.
- `resembl serve` answers `POST /score`, which scores one listing against
  listings in the request with the find blend and an optional Jaccard floor,
  and `POST /band-keys`, which returns the LSH band keys of listings in the
  request. Neither reads the database. See `docs/http_api.md`.
- `/score` and `/band-keys` answer a `scheme` object, and `GET /scheme` answers
  the one a `/score` with the server's defaults uses: the fingerprint version,
  hash, permutation seed, `num_permutations`, `ngram_size`, `normalize` and,
  for band keys, `bands` and `rows`, plus an `id` derived from all of them and
  from a probe listing's real fingerprint. Store the `id` with band keys and
  recompute keys whose `id` differs from the server's.
- `resembl serve --stateless` opens no database and writes no port file. It
  answers `/score`, `/band-keys`, `/scheme`, `/health` (`"mode": "stateless"`,
  always `200`) and `/metrics`; `/find`, `/find-batch`, `/find-pinned` and
  `GET /runtime-generation` answer `501`.
- `GET /health` carries `"mode": "database"` on a server with a database.

### Fixed

- The sdist now includes `tests/test_data` and `docs` via `MANIFEST.in`, so
  the README example (`resembl import tests/test_data`) works from an sdist
  install; the wheel is unchanged. `service/Dockerfile` copies `go.sum` and
  `service/internal`, and carries OCI labels for source and license.

## [3.12.0] - 2026-11-04

### Added

- `resembl-service` takes `-concurrency` and `-timeout` flags and requires
  `-resource`. The flag reference is in `service/README.md`.
- `docs/http_api.md` documents `POST /find-pinned` and `GET /runtime-generation`,
  and `docs/man.md` documents `RESEMBL_RUNTIME_MANIFEST`.
- `make service-check` and a `Go service` workflow run gofmt, `go vet` and
  `go test -race` on `service/`.

### Changed

- `resembl-service` exits at startup without `-resource` instead of serving
  under the name `unconfigured`.
- `/v1/find-batch` on the pinned service answers `501` instead of `503`, since
  the pinned protocol has no batch form.

## [3.11.0] - 2026-11-04

### Added

- Add an experimental portable Go query service with an optional scoped service
  credential and pinned SQLite runtime checks; embedded Python interfaces remain available.

### Fixed

- Preserve control flow when a branch or return follows a label on the same line.

## [3.10.2] - 2026-11-02

### Changed

- Refresh dependency locks and use Python 3.15.2 and uv 0.13.6 for development.

## [3.10.1] - 2026-11-01

### Fixed

- Reject malformed packed fingerprint headers during scalar and batch similarity scoring.
- Query large LSH indexes on SQLite without exceeding its compound query limit.

## [3.10.0] - 2026-11-01

### Changed

- Name query and alias performance: normalize query once per lookup and skip NFC on ASCII aliases during lookup, search, and add.

## [3.9.0] - 2026-10-27

### Changed

- Document that, by default, DuckDB before 2.0 cannot read database files
  DuckDB 2.0 creates, and that an existing older-format file keeps its storage
  version.

## [3.8.0] - 2026-10-25

### Changed

- Default normal development, standalone use and release builds to Python 3.15.1.
  Retain Python 3.14 compatibility and the existing Python floor for consumers.
- Run optional Atheris fuzzing on Python 3.15.1 in a separate environment.
  The qualified wheel is Atheris 3.1.0+relumea.2 for CPython 3.15 normal GIL
  on Linux x86_64. It needs GLIBC 2.38 and GLIBCXX 3.4.32. Free-threading,
  PyPy, ARM, macOS, Windows, and Python 3.16 are not qualified: they resolve
  the published sdist from that release instead of that wheel, and
  Python 3.15 does not fall back to unported upstream Atheris. Python below
  3.15 keeps the upstream Atheris package.
- Test normal runtime behavior on Python 3.14 and 3.15, and smoke all fuzz targets
  on Python 3.15.1 with the maintained Atheris binding.

### Fixed

- Validate the MinHash magic before using an otherwise plausible count and length;
  malformed stored fingerprints consistently follow the existing recovery path.

## [3.7.0] - 2026-10-25

### Changed

- **Breaking:** Require Python 3.14 or newer; upgrade older environments before installing.
- Refresh all locked dependencies to their latest stable releases and use Python 3.14 exception syntax.
- Validate equal-length MinHash comparisons with Python 3.14 strict mapping.

## [3.6.1] - 2026-10-24

### Changed

- Shorten repeated LSH and ranking explanations in the README.

## [3.6.0] - 2026-10-21

### Changed

- Select Python 3.14.8 for contributor environments and the current CI lane.
  DuckDB 1.5.6 advertises, tests and publishes wheels through Python 3.14;
  Python 3.15 remains an unqualified source-build path. Retain the 3.13 lane.
- Refresh locked dependencies and the setuptools 84.2.0 build backend; use
  uv 0.13.3 and immutable release commits for CI actions.

### Fixed

- Print `config path` verbatim so long paths remain usable by scripts.

## [3.5.0] - 2026-10-20

### Changed

- Use the shared Relumea terminal palette for human output; preserve no-color and structured formats.

- `resembl schema` and `resembl-find schema` declare `type` on every global
  argument, and a one-character alias as `short`.

## [3.4.0] - 2026-10-18

### Changed

- Refresh contributor environment tooling to virtualenv 21.14.11. Runtime
  dependencies, supported Python versions and command behavior are unchanged.

## [3.3.1] - 2026-10-18

### Changed

- Refresh locked runtime and development dependencies, including SQLModel
  0.0.48 and its newly supported SQLAlchemy 2.1 line. Minimum supported
  dependency versions are unchanged; automated updates can now include
  SQLAlchemy 2.1.
- CI uses uv 0.13.1 and the current cache action; repository hygiene hooks
  use pre-commit-hooks 6.0.0.
- Database integration and coverage checks use PostgreSQL 18 and MySQL 26.7.

### Fixed

- Windows server discovery preserves the configured database URL spelling, so
  SQLAlchemy URL escaping cannot hide a running server from thin clients.
- CLI startup works in runtime-only installations without a separate Click
  package; error hooks use the exceptions supplied by Typer itself.
- The Black commit hook receives the project path when scanning the whole tree.
- macOS contributor setup selects current GNU Make so recipe pipeline failures
  stop the build; the old system Make ignores those shell flags.

## [3.3.0] - 2026-10-15

### Added

- `resembl schema` prints a clispec 0.3 document for this CLI. It does not
  read the config file and it does not open a database. `resembl-find schema`
  prints the same kind of document for the thin client.

### Changed

- `-o` / `--output` selects `auto`, `text`, or `json` and is placed before the
  subcommand. `auto` stays text when stdout is a pipe. `--format` still selects
  `table`, `json`, or `csv`.
- JSON listings from `list`, `search`, `collection list`, `collection show`,
  `version`, and `find-batch` are one document with `items` and `total`.
- With `-o json`, a failure finishes with one stderr object carrying `kind`,
  `message`, and `hint`. `resembl-find --json` does the same, and `-o text`
  keeps the human line.
- `export`, `export-yara`, `import`, `rm`, and `reindex` ask on a terminal.
  `--force` proceeds when there is no terminal.

## [3.2.1] - 2026-10-14

### Fixed

- Source builds and SBOM generation work when `/bin/sh` is Dash. The
  Makefile now tests whether the recipe shell supports `pipefail` instead
  of assuming support; shells that support it retain pipeline fail-fast.

## [3.2.0] - 2026-10-03

### Fixed

- `resembl --tz <ZONE>` works on Windows. Windows ships no IANA time zone
  database, and the `tzdata` package that supplies one was declared a
  development-only dependency, so every named zone was refused with "is not a
  known IANA time zone" even though the flag is documented for every supported
  platform. `tzdata` is now a runtime dependency; Linux and macOS are
  unaffected, since `zoneinfo` reads the system database first and consults
  the package only when the system cannot answer.

### Changed

- The declared `sqlalchemy` minimum is 2.0.54, the release the lockfile
  already installs. It stays below 2.1, which `sqlmodel` does not allow yet.
- Building from source needs uv 0.12.13 or newer instead of exactly 0.12.13.

## [3.1.4] - 2026-09-29

### Changed

- Dependencies refreshed to their latest releases, with the declared minimums
  raised to match (among them `sqlmodel` 0.0.47, `numpy` 2.5.3, `rich` 15 and
  `typer` 0.27.2), and the build backend pinned to `setuptools==84.0.0`.
  `sqlalchemy` stays on 2.0.x: every `sqlmodel` release so far requires
  `sqlalchemy<2.1`.

## [3.1.3] - 2026-09-29

### Fixed

- The icon and favicon eye rings end in rounded caps at the head outline. In
  3.1.2 their ends stuck out past the silhouette as small white spikes on a
  dark background.

## [3.1.2] - 2026-09-29

### Fixed

- The mascot, icon and favicon have transparent backgrounds, so the README no
  longer shows them as a white square on a dark theme. Only the white around
  the art was removed; the eyes, the icon's line work and the brand green
  (`#10911A`) are unchanged. The two PNGs are palette-optimized, the icon
  from 105 kB to 19 kB and the mascot from 196 kB to 39 kB.

## [3.1.1] - 2026-09-29

### Changed

- Documentation only. The README opener says what `resembl` does, the "How It
  Works" summary names the hybrid score (estimated Jaccard plus Levenshtein)
  that ranks the LSH candidates, and CONTRIBUTING lists four plain principles.
  README, CONTRIBUTING and the API reference, custom database and man page
  guides no longer use em dashes or filler.

## [3.1.0] - 2026-09-28

### Fixed

- Every command writes LF-terminated output on Windows too. The output streams
  were switched to UTF-8 but kept `newline=None`, which rewrites each `"\n"` to
  `os.linesep`, so the same report arrived CRLF-terminated there and
  LF-terminated everywhere else; a script reading it had to know the platform.
- `serve` releases the version probe it keeps per database when the engine
  behind it is disposed. The probe is a second connection, and it used to
  outlive the engine until collection, keeping the database file open: on
  Windows the file could then not be removed or replaced, and an embedded
  caller leaked one handle per server generation.
- Styled output reaches a redirected stream on Windows. rich renders a legacy
  Windows console through the Win32 API whenever its file is a standard stream,
  which a piped stdout is, so the escapes went to the console's screen buffer
  and a log, a file or a test's captured output carried no color at all, even
  with `FORCE_COLOR=1`. The Win32 path is now used only for a console.
- `serve` no longer waits on a reverse-DNS lookup of the address it binds
  before it advertises its port. `http.server` filled `server_name` with
  `socket.getfqdn(...)`, an unbounded resolver call that took 35 seconds on
  a host with a slow resolver, and a `find` client that reads the port file
  saw a server that had not started yet. Nothing reads `server_name`; the
  bound address is what it holds now.
- `export` no longer lets two snippets whose names differ only by case write
  to one file. The guard compared the file names with `os.path.normcase`,
  which only folds case on Windows, while macOS' default volume is
  case-insensitive too, so the second snippet's file landed on the first
  one. The names are folded on every platform now, so a directory exported
  on Linux carries the same file names it does on macOS and Windows.

## [3.0.0] - 2026-09-27

### Fixed

- A snippet name, alias or collection name containing a non-ASCII character
  is now findable. The `names` column is written by `json.dumps`, which
  stores `é` as `é`, so the lookup probe built from the raw
  character matched nothing: `resembl find --name`, `name remove` and
  `collection` operations on an accented name silently reported the name as
  absent. The probe is now built from the column's own encoding, and the
  fetched rows are verified against the decoded names, so `%` and `_` in a
  search pattern no longer match rows that do not contain them.
- Names are stored and compared in one normalization form (NFC). macOS
  hands out decomposed (NFD) spellings of a filename while Linux and Windows
  compose them, so the same `café.asm` reached a database as two aliases
  under `resembl add`/`import`, was exported under two filenames, and merged
  from a macOS database into a duplicate collection. Names written before
  this still resolve: a lookup probes both canonical spellings.
- `export-yara` escapes control characters in a snippet's name and code as
  `\xNN`. A snippet carrying a NUL byte (or ESC, BEL, ...) wrote a raw
  control byte into the rule file, where YARA's C-string literal truncated
  the pattern, so the exported rule matched something the snippet never
  contained. A tab is escaped too.

### Added

- `resembl serve` answers `GET /health` (readiness, one `SELECT 1` against
  the served database) and `GET /metrics` (Prometheus text format: requests
  by path and status, request latency histogram, result-cache hit rate, and
  the per-query failures a `200` `/find-batch` otherwise hides).  A warm
  server had no endpoint a supervisor could probe and no number an operator
  could read.
- Every log record the serve process makes now leads with a per-request
  correlation id, and a request slower than a second is recorded at WARNING
  even without `-v`, naming the id, the path, the status and the elapsed
  time.

- A release now carries a provenance attestation.  Pushing a `vX.Y.Z` tag
  runs a Sigstore-backed attestation over the sdist and the wheel, so
  `gh attestation verify` can tie a downloaded artifact to this repository
  and the commit that built it.  Only a tag run asks for the token the
  attestation is signed with.
- `make sbom` writes `build/sbom.cdx.json`, the CycloneDX 1.5 inventory of
  the runtime dependency graph, from the same `uv export` the `SBOM`
  workflow runs, so the inventory a release is assessed with can be
  produced and read before the tag is cut.
- The test suite runs on macOS and Windows, not only Linux.  Both are
  documented install platforms, and the portability surface they cover
  (path separators and reserved filenames in `export`, `spawn` process
  pools, `msvcrt` config locking, text-mode line endings, the `os.replace`
  port-file publication) was previously asserted in the docs and exercised
  by no CI job at all.
- The wheel and sdist now declare the operating systems they run on
  (Linux, macOS, Windows) and Python 3.14 in their package metadata, the
  platforms the docs describe installing on and the CI matrix runs, so an
  indexer reading the metadata reports what is actually tested instead of
  nothing at all.
- `resembl import` takes a single `.asm` / `.txt` file as readily as a
  directory, so pointing it at one file no longer answers "Directory not
  found".
- `resembl --tz <ZONE>` picks the zone printed timestamps are rendered in
  (`collection list`, `version <checksum>`), e.g. `--tz Europe/Warsaw`.
  Timestamps are stored in UTC and only the display converts, so the printed
  date no longer changes with the host's `TZ`; the default is still the local
  zone.  A fixed offset (`+02:00`) is rejected, since it names one instant of
  the year rather than a zone that follows daylight saving.  `json` and `csv`
  output is unchanged and still carries the stored UTC string.
- `make hygiene` checks the trailing whitespace and the missing final newline
  that the `pre-commit` hooks refuse to commit. No CI workflow ran those two
  hooks, so a green `make check` did not mean the commit would be accepted;
  `make check` now runs the target first.
- `resembl --version` prints the installed version and exits `0`; it is
  answered before the database is opened, so it works against a missing or
  unreachable database URL.
- `resembl find` reads its query from stdin when neither `--query` nor
  `--file` is given, so a snippet can be piped in.
- DuckDB is reachable by users through a new `duckdb` extra
  (`uv pip install "resembl[duckdb]"`).  The compiled driver used to be a
  development dependency only, so a `duckdb:///file.db` URL needed a manual
  install.
- `resembl config set` refuses a value outside the range its setting works
  in, and names the range it wanted.
- `docs/http_api.md` documents the `serve` endpoints: the request fields of
  `/find` and `/find-batch`, the `200` response shapes, and the
  `400`/`404`/`405`/`415`/`500` error envelope.
- Two fuzz harnesses cover the surfaces that parse untrusted input:
  `fuzzers/fuzz_minhash_blob.py` for the stored-fingerprint byte format, and
  `fuzzers/fuzz_find_request.py` for the `serve` request body and find
  parameters.

### Changed

- The threat model and the security policy were re-checked line by line
  against the tree.  Corrected citations that had drifted, and recorded the
  release path honestly: a `v*` tag is not statically analyzed and not
  dependency-reviewed when it is cut, since neither CodeQL nor dependency
  review has a tag trigger, so `docs/THREAT_MODEL.md` now names that as an
  open risk rather than as a control.
- `SECURITY.md` no longer reports GitHub private vulnerability reporting as
  the reporting channel.  The feature is not enabled on this repository, so
  the Security tab does not offer it; the document now says so, and says
  that the published 2.0.0 release predates the `serve` controls described
  in it.
- `docs/man.md` states the mode `serve` gives the cache directory and the
  port file, and that neither is re-checked once created.
- The portability CI job runs on macOS and Windows only.  The Linux job
  already runs the same suite, so a third leg bought no platform while
  lengthening every push and pull request.
- Dependabot watches the GitHub Actions versions the workflows pin.  Each
  action is pinned to a major tag on purpose, and nothing was proposing the
  bump when the next major landed.
- `make dist` clears `build/` and `resembl.egg-info/` before building.
  setuptools stages the wheel in `build/lib`, so a module deleted from the
  source tree survived in the artifact until someone cleaned the directory by
  hand; the sdist is also unpacked under `.scratch/` rather than `mktemp -d`'s
  tmpfs.
- Pylint's `consider-using-with` is no longer disabled for the whole project.
  A file handle or a child process a module opens without a context manager
  now fails the gate; the test modules and the scale benchmark that keep a
  temp file open across a whole test body scope the message to themselves,
  each with its reason.
- Every `uv run` in the `Makefile` and in the `pre-commit` hooks passes
  `--locked`, so no check re-resolves `uv.lock` and rewrites it under the
  contributor when `pyproject.toml` has drifted.  Plain `uv run` gated the
  code against a lockfile no CI run and no other contributor ever saw;
  `uv lock` (or `make install`) is now the way forward.  The commands
  `README.md` and `CONTRIBUTING.md` spell out carry `--locked` for the same
  reason, and a fuzzer run names the `fuzz` extra on the invocation, since
  `uv run` syncs the environment against the lockfile before it starts.  The
  same flag is on every `uv run` in the `Test Suite`, `Code Coverage` and
  `Pylint` workflows, which were the last commands that could still
  re-resolve the lockfile inside a run.
- The `SBOM` workflow runs `make sbom` instead of a second copy of its
  `uv export` line.  The copy had drifted: it lacked `--no-dev`, so the
  inventory attached to a release listed the development dependencies
  (`pytest`, `mypy`, `datasketch`, ...) alongside the runtime graph, while
  its own comment and `CONTRIBUTING.md` both described it as the runtime
  set.  The report also lands in `build/` rather than the repository root.
- The `Code Coverage` workflow runs `make coverage`, the target added for
  it, so the number a contributor reads locally and the one Codecov stores
  come from one invocation; the XML report is named explicitly for the
  upload instead of being left to the action's root-level search.
- `make dist-verify` keeps the sha256 sums of its first build under
  `.scratch/` rather than in the repository root, so a failed comparison no
  longer leaves a file behind in the tree for a contributor to find and
  delete.
- The Release Drafter workflow skips a pull request opened from a fork
  instead of failing on it.  Its token is read-only there whatever the
  workflow declares, so the write the job exists for could only error; a
  same-repository pull request is drafted and commented on as before.
- **Breaking:** Snippet code, names and tags are stored in Unicode
  Normalization Form C, and every checksum, fingerprint and query is taken
  over that same form.  The same string could previously arrive in two
  compositions (`café` as one code point, or `café` as a base letter plus
  a combining acute) and be stored as two snippets that no query could
  tell apart, or as two aliases on one snippet.  macOS is the usual
  source: it hands back NFD filenames.  A database whose snippets contain
  non-ASCII text must be re-imported, because their checksums are now
  taken over the normalized form; ASCII text is unaffected, since NFC is
  the identity on ASCII and the stored checksum of such a snippet does not
  change.  `normalize_unicode` is exported for callers that compare
  against the stored form themselves.
- The `Test Suite` and `Pylint` workflows run on pull requests to `main` and
  on pushes to `main`, not on every push to every branch.  The two events carry
  different refs and so are different concurrency groups, which meant every
  push to a feature branch ran the full suite twice, each run standing up its
  own PostgreSQL and MySQL containers.  Every other workflow here was already
  scoped to `main`.
- No workflow leaves the GitHub token in `.git/config` after checkout
  (`persist-credentials: false`); none of them pushes, so the credential was
  only readable by a later step.
- `Build` and `SBOM` artifacts are kept for 30 days rather than the 90-day
  default, so superseded builds of every push do not accumulate.
- `make lint` is green again.  `tests/test_asmatch.py` reached into
  `resembl.core._FIND_CANDIDATE_CHUNK` without the module-level
  `protected-access` disable the other private-internals test modules carry,
  so `pylint` exited 4 and `make check` stopped at the lint step.
- `docs/THREAT_MODEL.md` and `SECURITY.md` re-verified against the current
  tree: every file reference now resolves in `resembl/`, the environment
  overrides are documented where they are read (`resembl/paths.py`), and two
  gaps are named that were not, `find-batch --file` reading its whole input
  into memory, and `resembl import` sizing a worker pool from a directory
  listing with no file-count cap. `SECURITY.md` also states the
  `RESEMBL_DATABASE_URL` precedence over `DATABASE_URL` and that the config
  directory is separate from the cache directory.
- `find` and `serve` Jaccard-score their LSH candidates in bounded chunks, so
  a query landing in a crowded band no longer pulls every candidate's
  fingerprint, the whole vectorized array and the score list into memory at
  once; peak memory is now a function of the chunk size instead of the band
  population.  Rankings are unchanged.
- The sdist and wheel now carry a `NOTICE` alongside `LICENSE`. `resembl`'s
  MinHash and LSH banding code derives from MIT-licensed datasketch, whose
  terms require the copyright and permission notice to travel with every
  copy; nothing shipped it before, so a downstream consumer could not trace
  that grant back to its origin. Nothing about installation, the CLI or the
  `serve` responses changes.
- `RESEMBL_SEED` now governs one generator for the whole run instead of one
  generator per draw. A seeded run used to replay its first sampling offset
  for every draw, so every `stats` estimate in that run was computed from the
  same rows; the same seed now replays the same sequence of distinct draws.
  Unset, one seed is drawn from the OS, logged at INFO with the value to
  replay with, and reused for the rest of the process, where before each
  draw drew a fresh one and the run reported numbers nothing could reproduce.
- The find server bounds `top_n` at 1000 per request, like every other find
  parameter. It was the one unbounded field, so one unauthenticated `POST
  /find` with a low `threshold` and a large `top_n` returned the whole
  matching corpus in a single response. A larger value now answers `400`;
  `resembl find` falls back to its in-process path, which is unchanged.
- The find server refuses a request whose `Host` header does not name it, on a
  loopback bind. It answers `403` to anything but `127.0.0.1`, `localhost` and
  `::1` (with or without the port). A page that rebinds its own hostname onto
  127.0.0.1 reached `/find` same-origin, with no CORS preflight and a readable
  response, and the server had no other caller check; the `Host` header still
  carries the rebound name. A non-loopback bind is unrestricted, since it is
  reached by whatever name resolves to it.
- The cache directory `serve` creates is `0o700` and the port file it writes is
  `0o600`, instead of both following the process umask. Both `find` clients
  trust the advertisement to name the port they send the query to, so nothing
  in that directory needs to be readable by another account on a shared host.
  An existing cache directory keeps the permissions the user gave it.
- `resembl serve -v` now records every request at DEBUG (peer address, request
  line, outcome, with control characters stripped so a crafted path cannot
  forge a second record). At the default level the server still logs nothing.
- Full-corpus reads are ordered by the checksum primary key: `snippet list`
  (including a `--range` window), `name search`, `collection show`,
  `stats`, `export` and `merge` all read rows in one defined order, where
  before the row order was whatever plan the backend picked, so output and
  float sums could differ between two runs over the same database.
- **Breaking:** `resembl import` on a directory that holds no `.asm` / `.txt`
  file now exits `1` and says so, instead of exiting `0` and reporting a
  successful import of zero snippets.  A script that imported a directory that
  had been emptied now sees a failure; point it at a directory that holds
  snippets, or tolerate exit `1`.
- `resembl list` on an empty database, a `--range` past the last snippet,
  and a `resembl search` that matches no name each say what happened and
  what to run next, where the listing used to print nothing or a bare
  count.
- **Breaking:** `resembl collection create` on a name that already exists now
  reports the collection as already there and exits `0`, where it failed with
  the database's `IntegrityError` and its SQL text at exit `1`. The stored
  description is left alone, so re-running a create never rewrites a
  collection. A caller that treated exit `1` as "the create failed" now has to
  read the collection back to tell the two apart.
- **Breaking:** `resembl name add` on a name the snippet already carries is now
  a no-op that exits `0`, where it exited `1`, like `resembl tag add` already
  was. A script that re-ran the command after a failure used to see exit 1 for
  an end state it had already produced, and a script that branched on that exit
  code now has to.
- The sdist and wheel are now built by `make dist`, which pins the build clock
  to the commit's `SOURCE_DATE_EPOCH` and normalizes the sdist archive
  metadata. Two builds of one commit produce identical bytes; `make dist-verify`
  builds twice and fails if they differ, and CI runs it on every push, so an
  artifact that cannot be reproduced or installed no longer reaches a release
  on the strength of the test suite alone. Building from the sdist needs
  `setuptools==80.9.0`, the now-pinned build backend.
- **Breaking:** `resembl.database.db_url_get`, `resembl.database.db_url_mask`,
  `resembl.database.DEFAULT_DB_URL`, `resembl.cache.cache_dir_get`,
  `resembl.cache.DEFAULT_CACHE_DIR`, `resembl.config.config_dir_get`,
  `resembl.config.config_path_get` and `resembl.config.DEFAULT_CONFIG_DIR`
  moved to the new `resembl.paths` module, which owns every path resembl
  derives from the environment.  `resembl.server.server_port_path` and
  `resembl.find_client.server_port_path` collapse into one
  `resembl.paths.server_port_path(db_url, cache_dir)`.  The CLI, `serve` and
  the thin find client resolve these through the shared module instead of
  keeping copies, so a change to the override rules can no longer leave the
  client looking for a port file the server never wrote.  Recorded as
  [ADR 006](docs/adr/006-paths-module-owns-environment.md).
- **Breaking:** `resembl.database.DATABASE_URL` is gone.  It was read once at
  import and only from the unprefixed `DATABASE_URL`, so a process that set
  the variable after importing resembl kept querying the first URL it saw,
  and a caller could not reach the namespaced `RESEMBL_DATABASE_URL` at all.
  Use `resembl.paths.db_url_get()`, which reads the namespaced name first
  and the unprefixed one next, at call time;
  `resembl.database.create_db_engine(None)` already resolves through it.
- **Breaking:** `resembl.cache.lsh_index_remove` (and its `resembl.core`
  re-export) is renamed `resembl.cache.lsh_index_purge`, and its contract
  changes with the name: it returns the built index's threshold, or `None`
  when no index is built, where the old function returned `bool`; and it
  leaves the delete uncommitted, so the caller commits the bucket rows
  together with the row they belong to.  A caller that committed inside the
  old function now owns the transaction: read the threshold and commit, then
  call `resembl.cache.lsh_pickle_cache_remove(threshold)` to drop the legacy
  pickle cache, as `snippet_delete` does.
- **Breaking:** `resembl.scoring.token_is_label` is removed.  It had no caller
  left, in this package or out of it, and was never documented, so there is
  no replacement: the label filter it duplicated lives inside the lexing
  pipeline behind `code_tokenize_normalize_lexed`.  A consumer that
  classified a token itself has to keep its own copy of the check.
- **Breaking:** `resembl.models.timestamp_normalize` (also reachable as
  `resembl.core.timestamp_normalize`) takes `str | None` and returns
  `str | None`, where it took and returned `str`.  A NULL `created_at` is
  now passed through instead of raising, which is what lets `db_merge`
  accept a source row with no readable timestamp.  A caller that assigned
  the result to a `str` has to handle `None`; the only input that now
  returns `None` is one the old call raised `TypeError` on.
- **Breaking:** `resembl serve` now answers `400` to a request whose
  `threshold`, `ngram_size` or `num_permutations` is not the value the
  running server's index was built for.  Before, the request rebuilt the
  shared `lsh_bucket` table inside a handler thread while other requests read
  it, which could leave `lsh_meta` advertising a complete index over missing
  rows and silently return a fraction of the matches.  A `threshold` too high
  to leave 2 bands is refused the same way, instead of answering with zero
  matches.  Migration: send the fields the server is configured with, or
  leave them out so they default to the server's `config.toml`, or restart
  the server with the settings the client sends.  The three fields come from
  the same `config.toml` the CLI and `resembl-find` read, so a matching
  client needs no change.
- **Breaking:** a configuration value outside the range its setting works in
  is now reported on stderr and ignored, and the default is used.  Before it
  was used as written, so a hand-edited `lsh_threshold = 0.995` queried with
  that threshold and now queries with the `0.5` default; a `top_n = 0` that
  returned nothing now falls back to `5`.  The accepted ranges are in the
  README table.  Move an out-of-range value inside its range.
- `DATABASE_URL` is namespaced: `RESEMBL_DATABASE_URL` is read first and the
  unprefixed name next, so an existing deployment keeps working and an
  unrelated `DATABASE_URL` in the environment no longer picks the backend.
- **Breaking:** a rejected command line exits `2`, not `1`, matching what
  typer already returned for its own parse errors: a bad `--threshold` or
  `--format` value, a missing query, or a bare `resembl`
  with no subcommand.  A script that treated `1` as "you typed it wrong"
  has to read `2` now; `1` still means the command failed.
- **Breaking:** an unsupported `--format` value, and an unsupported `format`
  in the config file, are refused instead of falling through to an unknown
  renderer. A `format` a hand-edited `config.toml` carried used to be written
  through to the writer; a config naming a renderer that no longer exists now
  exits `2` at startup, so the value has to be one of the documented names.
- **Breaking:** log records go to stderr rather than stdout, so a warning
  raised mid-run (a config key ignored, a parallel import falling back) no
  longer interleaves into the JSON or CSV a script is parsing. A consumer that
  captured stdout and parsed it as one document has to read stderr for the
  warnings and keep stdout for the result.
- **Breaking:** a `--format csv` result set with no rows now writes nothing,
  instead of writing a JSON `[]` into the CSV stream. A reader that parsed the
  empty result as a one-line file has to treat a zero-byte file as the empty
  result.
- The `pg8000` and `pymysql` DBAPI drivers are runtime dependencies, so a
  plain install can use the `postgresql+pg8000://` and `mysql+pymysql://`
  URLs the CLI advertises.
- Package metadata declares the SPDX expression `GPL-3.0-only` and ships
  the license text through `license-files`; `GPLv3` was not a valid SPDX id,
  so indexers and scanners could not match the license.
- The terminal UI is drawn from a single brand-green palette rather than per
  element colors.
- **Breaking:** a refused find parameter on `resembl serve` now answers `400`
  with a `{"error": "..."}` body, on `POST /find` and `POST /find-batch`
  alike.  Before, `POST /find` answered `200` and put the error in the
  payload, so a client that read `error` out of a successful response has to
  check the status code instead.  The message also lost its `bad request: `
  prefix.  `resembl find` and `resembl-find` speak both shapes.
- `POST /find-batch` refuses more than 1000 queries with `400`; a client with
  a larger set splits it across requests (the CLI's `find-batch` already
  chunks its input file).
- An explicit `Content-Type` other than `application/json` is refused with
  `415` rather than parsed anyway.
- An unknown path answers the JSON error envelope with `404` instead of the
  stdlib's HTML 404 page, and a method other than `POST` answers `405`
  instead of the stdlib's HTML 501.
- The shared `setup-uv` composite action now exports the `python-version` it
  is given as `UV_PYTHON`, which is what its input documents and what the
  pylint matrix leg was setting by hand, so a workflow that asks for an
  interpreter gets it instead of only naming it in the cache key.  The test
  and coverage workflows dropped their `actions/setup-python` step, which
  downloaded a second CPython that uv never used, and the release-drafter
  and SBOM workflows gained the concurrency group the other five have.

### Fixed

- `resembl find --file` and `resembl find-batch --file` read the file as
  UTF-8, the encoding `resembl import` already reads with.  Both went through
  click's default instead, which is the platform's locale: on a Windows shell
  with a legacy code page a UTF-8 snippet decoded to mojibake (`café` read as
  `cafÃ©`), so the query no longer matched the snippet the same file imports
  as, and a query file that was not in the local code page was refused
  outright.

- Output is written as UTF-8 whatever the host's locale says, and a character
  the stream cannot represent is replaced rather than raising.  A snippet
  named `日本語` printed under a cp1252 stdout raised
  `UnicodeEncodeError` and lost the whole report: `list`, `find`, `search`,
  `compare` and `collection list` all tracebacked instead of rendering.
  Windows terminals, which already use their own Unicode writer, are
  untouched.

- `resembl search` normalizes its pattern to NFC, the form names are stored
  in.  A pattern carrying an NFD spelling of an accented name (`café` as a
  base letter plus a combining acute, the spelling macOS and a copy-paste
  hand over) matched no row even though the name was in the database.

- `POST /find` answers `400` for a blank `query`, and `POST /find-batch`
  carries the same message on that query's entry.  A blank query
  fingerprints to an empty token set, so the endpoint answered `200` with an
  empty `matches`, which a client reads as "this snippet has no duplicates"
  rather than as a request that searched for nothing.  `resembl find` and
  `resembl-find` already refused such a query.

- `resembl serve` clamps a configured `top_n` above 1000 to 1000 as its served
  default, and reports the clamp once at startup.  The config layer leaves
  `top_n` unbounded while the request path caps it, so a large configured
  value became a default the endpoint refused: every request that omitted
  `top_n`, which is what a plain third-party client sends, was answered `400`
  over a value it never sent.  An explicit `top_n` above the cap is still a
  `400`, and the in-process `resembl find` still returns the configured
  number of rows.

- `resembl export` converges on a re-run.  A second export into a directory an
  earlier one wrote left the files of snippets that had since been renamed or
  deleted in place, so the directory was not a faithful copy of the database
  and re-importing it brought retired snippets back.  The export now records
  the files it wrote in `DIRECTORY/.resembl-export.json` and a later run
  removes the ones the database no longer produces; only those entries are
  ever removed, so other files in the directory are untouched, and a missing
  or damaged manifest just disables the pruning.  The removed count is
  reported in the `json` / `csv` output as `num_removed` and in the table.

- `resembl verify` no longer crashes on an `lsh_meta` row naming parameters no
  index can be built from (a permutation count below 2, a threshold outside
  `[0.0, 1.0]`).  The stored values went straight into the banding search,
  which raised numpy's "need at least one array to concatenate" out of a
  health check; the row is now reported as an issue, so the command still
  exits 1 and still points at `reindex --force`.

- `resembl.lsh.band_buckets` refuses a banding that does not fit the
  fingerprint (`b * r > num_perm`).  Slicing past the end of the blob returned
  a short, or empty, slice, so every over-long band hashed to the same empty
  bucket key and an index built that way would answer every query with every
  snippet.  No index built by `banding_params` was ever affected.

- `serve` answers `400` for a fractional `top_n`, `ngram_size` or
  `num_permutations` instead of truncating it: `2.9` permutations used to
  become a valid 2 and `5.9` results became 5, so the response answered as if
  the client had sent a number it did not.  An integral float (`3.0`) and a
  decimal string (`"3"`) are still accepted.

- `POST /find` and `POST /find-batch` refuse a `top_n` below `1` with a `400`
  instead of answering `200` with an empty `matches` list.  The cap of 1000
  was the only bound on the field, so a request naming `0` or a negative
  value silently truncated the ranking to nothing, which a client reads as
  "this snippet has no duplicates".  `top_n` now carries the same `1` lower
  bound the configuration layer applies to the CLI.

- `HEAD` and `OPTIONS` are answered `405` with the same JSON error envelope as
  `GET`, `PUT`, `DELETE` and `PATCH`, rather than falling through to the
  stdlib base class and returning an HTML `501`.  A `HEAD` carries the status
  and headers a `GET` would produce and no body bytes.  A client that parses
  every response as JSON, or a liveness probe checking the port, no longer
  gets a body it cannot decode.

- Collection names are normalized in both directions.  `collection_create`
  stored the name in NFC while `collection add` and `collection delete`
  looked it up raw, so the NFD spelling macOS hands back for an accented
  name missed the row and reported "Collection not found"; `db merge`
  compared the incoming name against un-normalized local names and could
  abort on a primary-key collision.  All three now compare on the stored
  form.
- `cfg_extract` drops `#` comments, not only `;` ones.  NASM spells a line
  comment both ways and the tokenizer the rest of the module uses drops
  both, so a commented-out `#label:` line was counted as a label and split
  its block, changing every CFG-derived score.
- `find` and `find-batch` reject a `--top-n` below 1, and `serve` answers
  `400` for one, the way `config set top_n` already did.  A zero or
  negative override bypassed that check and truncated the ranking to
  nothing, which reads as a clean "no matches" beside a full candidate
  count.
- `resembl serve -v` works.  `-v` was only a global option, so the
  documented spelling was rejected with "No such option"; the per-request
  DEBUG log is the only trail a served query leaves, so serve now takes
  the flag itself.
- `--format csv` writes `find-batch`'s `matches` cell as JSON.  It was
  handed the nested list of match dicts, which `csv` stringified with
  `str()`, so the cell held a Python repr no JSON or CSV reader could
  parse back.  The CSV formula guard is applied to the strings inside it,
  so a name smuggled into a nested payload is still neutralized.
- `snippet_list` clamps a `LIMIT` of `end - start` to zero.  A window
  asked for with `end < start` reached SQLite as a negative `LIMIT`, which
  it reads as "unbounded" and answers with every row from the offset, and
  which PostgreSQL rejects outright.
- `resembl clean` no longer races an index rebuild of the same database.
  It dropped every `lsh_bucket` row without taking the per-database lock a
  rebuild holds, so a clean landing between the rebuild's own clear and its
  final `lsh_meta` stamp left it advertising a complete index over rows it
  had already deleted: every later find answered with a fraction of its
  matches and nothing rebuilt it.  The clean and its vacuum now run under
  that lock, as a rebuild and an index build already do.
- The sampled figures `resembl stats` reports (vocabulary, average
  similarity) are reproducible again when several threads sample at once.
  The process-wide generator was built, tested and published in one
  unsynchronized check-then-act, so two callers arriving together could
  each build one and the loser kept re-drawing the first values of a
  generator whose seed the other had already reported as the run's replay
  seed.  Construction, replacement and every draw now happen under one
  lock.
- `resembl export` no longer aborts on a filename that contains a byte no
  encoding can decode.  POSIX filenames are byte strings, so importing a
  directory whose entries carry one produced a name with a lone surrogate
  in it, and encoding that name to measure its length raised
  `UnicodeEncodeError` and killed the whole export.  Such a name now
  exports like any other name with an unportable character in it.

- `resembl serve` holds one copy of a query instead of the query itself, and
  answers a burst of identical queries with one find rather than one per
  request.  The in-process result cache kept the full request text as the
  cache key, so its 128-entry cap was not a memory bound: a hundred and
  twenty-eight large requests pinned about a gigabyte of key strings.  The
  key is now a SHA-256 digest of the query, the same content addressing
  snippet checksums use.  Concurrent requests for a key that is not cached
  yet each ran the same find simultaneously, every one of them holding a
  database connection and an LSH query for its full duration; the first
  request to miss a key now computes it and the rest read what it stored.
  A cached answer is still returned only while the database is unchanged.
- A process that drives the CLI repeatedly in one interpreter (a test
  harness, an embedding script) no longer leaks a database session and a
  checked-out connection per invocation.  The main callback registered
  `state.session.close` as an exit hook on every run, so each registration
  held a strong reference to its own session, the earlier ones were never
  released, and the engine's connection pool drained until it stalled.  One
  stable exit hook now covers the session currently in use, and a new
  invocation closes the previous one first.
- `--format csv` output no longer carries a stray carriage return on Windows.
  The `csv` module terminates records with `\r\n` and the writers target
  `sys.stdout`, a text stream that rewrites every `\n` to `os.linesep`, so
  each record ended `\r\r\n` there and every CSV reader parsed the extra `\r`
  as a field.  Records now end in a bare `\n` on every platform, matching the
  `json` renderer.
- `resembl collection show --format csv` writes LF on every platform too.  It
  builds its writer inline rather than through the shared CSV helper, so it
  kept the `csv` module's `\r\n` default and was the one CSV render that still
  differed across platforms.
- **Breaking:** `resembl clean` reports the LSH index it dropped instead of a
  cache it never touched.  `clean` drops the index rows and vacuums; the legacy
  pickle cache is removed by the next index write, not by `clean`.  A script
  that read the dropped cache path out of the report, or that ran `clean` to
  reclaim the cache directory's disk, has to run an index write instead.
- `resembl export` and `resembl export-yara` write LF on every platform.
  Text mode rewrote each `\n` to `os.linesep`, so the same database exported
  CRLF on Windows and LF elsewhere and the two trees diffed against each
  other; the generated rule file and the `.asm` files are now byte-identical
  wherever they are produced.
- `make dist-verify` works on macOS, which ships `shasum -a 256` instead of
  coreutils' `sha256sum`.  `make hygiene` no longer needs ripgrep, which is
  not a system tool there.
- `serve` answers every HTTP method with its JSON error envelope.  A method
  the handler did not implement (`HEAD`, `OPTIONS`, ...) fell through to
  `BaseHTTPRequestHandler`'s `501`, an HTML page, so a client parsing
  responses as JSON got a decode error instead of the status, on exactly the
  methods it probes first.  `HEAD` on `/find` now answers `405` with the
  headers and no body; every other verb answers `405` with `Allow: POST`.
- `serve` answers `404`, not `405`, for an unknown path on any method.
  `GET /nope` reported a method problem for a path that does not exist.
- `serve` ignores a query string on the request path, so `/find?trace=1` is
  the `/find` endpoint instead of a `404` for a documented request.
- `serve` rejects a non-boolean `normalize` with a `400`.  A client sending
  the string `"false"` asked for normalization off and got a `200` with the
  matches for the normalized corpus, because `bool("false")` is true.
- `resembl verify` exits 1 on a stale index in every output format.  The
  documented exit status was only applied to the table render, so
  `verify --format json` reported the same issues and still exited 0, and a
  script gating on it never saw the failure.
- **Breaking:** `resembl.core.snippet_list` (and its `resembl` re-export)
  takes `end: int | None = None` where it took `end: int = 0`, and a window
  is now selected by any `end` that is given rather than by `end > 0`.  The
  old `0` was an "unbounded" sentinel, so a caller that passed one
  explicitly to mean "every row" (`snippet_list(session, 0, 0)`,
  `snippet_list(session, 5, 0)`, or a `0` carried by a variable) is now
  answered with the empty half-open window `[start, end)`, and `end < start`
  computes a negative `LIMIT`.  Migration: drop the argument
  (`snippet_list(session)`) or pass `end=None` where the old `0` stood.
- `resembl list --range 0-0` no longer lists the whole database.  An
  explicit `0-0` window meant "no rows", and the sentinel `0` that answered
  it with the whole database is gone; `--range` without an `end` still lists
  everything.
- The token-type classification cache is published instead of mutated in
  place.  `serve` runs one handler thread per request and every request
  lexes, so the cache was written by several threads while others read it,
  with no lock on either side.  Writers now build a fresh dict and rebind the
  name, so a reader that loaded the old one keeps answering from a complete
  snapshot.  Nothing observable changes for a single-threaded caller.
- `snippet_delete` purges the checksum's `lsh_bucket` rows in the same
  transaction as the snippet row.  Committing the two separately left bucket
  rows for a snippet that no longer existed whenever the process died in
  between, and `lsh_meta` still marked the index complete, so no later find
  repaired it.
- `add`, `import`, and `merge` write a snippet's `lsh_bucket` rows in the same
  transaction as the snippet row itself.  Committing the rows separately left
  a window in which a killed process (or a database lock on the index sync)
  stranded committed snippets outside the index while `lsh_meta` still
  advertised a complete one, so every find silently missed them.  Re-running
  the import did not repair it either: the checksums were already present, so
  the retry took the alias path and indexed nothing, leaving a permanently
  under-indexed database until someone ran `reindex --force`.
- A snippet whose `created_at` is `NULL` no longer breaks `merge` or its
  timestamp rendering.
- The served result cache's version guard is read through one shared probe
  connection per database, so a rebuild under one connection is no longer
  invisible to a request holding another.
- Closing a `serve` generation now releases the result cache's version probe
  for its database.  The probe was only weakly referenced from the served
  engine, so its connection stayed open until the process collected both: a
  process starting and stopping servers repeatedly accumulated one open
  handle and connection pool per generation, and on Windows the last handle
  kept the database file from being removed or replaced.
- `resembl-find` reports a mistyped number in `config.toml` and falls back to
  the default instead of dying with a `ValueError` traceback before the query
  is sent.
- A `POST /find` or `POST /find-batch` body nested deeper than the JSON
  decoder's recursion limit is now answered with `400` and the standard
  error envelope.  It used to raise `RecursionError`, which escaped the
  body's parse guard and the handler's own error handling, so the
  connection died with no response at all.
- A `POST /find` or `POST /find-batch` request that omits `threshold` now
  searches at the threshold the server's index was built for, instead of
  answering `400` on any server configured with an `lsh_threshold` other
  than `0.5`.  An omitted (or `null`) field has always meant "use the
  server's configured default"; it resolved to the module default instead,
  so the endpoint blamed the client's omission for a mismatch it had
  created.  `resembl find` and `resembl-find` send the value from
  `config.toml` and are unaffected.
- `serve` no longer caches a find result whose payload retains more than
  256 KiB of checksum and name text.  The result cache was bounded by entry
  count, and one request chooses its own `top_n` and the name lists behind
  the matches, so a client cycling large finds pinned an unbounded multiple
  of that cap.  An oversized result is simply computed again next time; the
  answer is unchanged.

## [2.0.0] - 2026-09-15

### Changed

- **Breaking:** Python 3.11 and 3.12 are no longer supported; the minimum
  is now Python 3.13, matching what the locked dependencies (notably
  `numpy` 2.5) already require.
- Dependencies refreshed to their latest releases: `pylint` 4, `datasketch`
  2, `mypy` 2, plus the rest of the locked tree.
- **Breaking:** three names are gone from the `resembl.core` re-export block:
  `code_tokenize_lexed` and `string_normalize_lexed` (both dead; the live
  lexing pipeline behind them is `resembl.scoring.code_tokenize_lexed` and
  `resembl.scoring.string_normalize_lexed`), and `minhash_jaccard`, which is
  still public and is importable from `resembl.models` and documented in
  `docs/api_reference.md`. A caller that reached it through `resembl.core`
  has to import it from `resembl.models` (or `resembl.scoring`); the function
  and its signature are unchanged, only the name it was re-exported under.

## [1.2.0] - 2026-09-15

### Changed

- Performance: fingerprinting — the work behind `import`, `reindex`, `find`
  and `stats` — is roughly twice as fast.  The NASM lexer's rule order was
  corrected so a space no longer fails fourteen regexes before matching
  (~39% fewer regex attempts, 1.55x faster lexing); the cached MinHash
  template no longer regenerates its permutation table on every clone; and
  a snippet is lexed once per `add` instead of twice.
- Performance: SQLite bulk writes go straight to the DBAPI cursor instead
  of through SQLAlchemy's per-row parameter construction, so `import`,
  `reindex` and `merge` write faster (LSH index rows 1.73x, snippet rows
  1.9x).  Stored fingerprints are unchanged, so no reindex is required.

## [1.1.0] - 2026-09-13

### Fixed

- `--no-color` now also suppresses the ANSI codes typer paints into `--help`.
  typer forces color whenever `GITHUB_ACTIONS`, `FORCE_COLOR` or `PY_COLORS` is
  set, even into a pipe, so the flag previously left the help panel colored.
- MySQL/MariaDB: the `app_meta` statements quote their `key` column.  `key` is
  reserved in MySQL, so every insert, select and delete on that table was a
  syntax error there; SQLite, PostgreSQL and DuckDB accept the unquoted name.

## [1.0.0] - 2026-09-12

First stable release.  The 0.x line was developed without a changelog; this
entry covers the changes a 0.x consumer needs to know about, not the full
0.1.0..1.0.0 history (which is in git).

### Changed

- **Breaking:** the private `resembl.scoring._minhash_from_tokens` helper is
  now the public `resembl.scoring.minhash_from_tokens`, alongside the other
  public banding parameters and the `num_permutations` cap.  Code importing
  the underscore-prefixed name must switch to the public one.
- **Breaking:** legacy pickle cache files are no longer read.  Unpickling a
  file is arbitrary code execution and the cache directory is not a trust
  boundary, so stale cache files are ignored and removed on the next write;
  the LSH index rebuilds from the database instead.
- The MinHash implementation is vendored (bit-compatible with `datasketch`,
  in `resembl.minhash`) and the `scipy` dependency is gone.
- The pygments lexer and rapidfuzz are imported lazily, off the startup path.
- Config, data, and cache locations honor the XDG base-directory spec.

### Added

- `resembl-find`, a standalone client for a running `resembl serve`, shipped
  as its own console script (`resembl.find_client`).
- DuckDB support alongside SQLite, PostgreSQL, and MySQL.
- YARA export, written atomically.

### Fixed

- LSH writes reject oversized keys and foreign blobs.
- CSV output and server error responses are hardened against malformed input.
- `serve` treats explicit null find parameters as absent and retires its port
  file on close.
- Non-finite numeric values are rejected in config and server input.
- Config updates are serialized with a cross-process lock.
- Elapsed-time measurement uses `time.monotonic`.

## [0.1.0] - 2026-08-20

Initial release: content-addressed snippet store, database-backed LSH index,
and the `resembl find` matching pipeline.

[Unreleased]: https://github.com/maci0/resembl/compare/v9.0.2...HEAD
[9.0.2]: https://github.com/maci0/resembl/compare/v9.0.1...v9.0.2
[9.0.1]: https://github.com/maci0/resembl/compare/v9.0.0...v9.0.1
[9.0.0]: https://github.com/maci0/resembl/compare/v8.1.0...v9.0.0
[8.1.0]: https://github.com/maci0/resembl/compare/v8.0.1...v8.1.0
[8.0.1]: https://github.com/maci0/resembl/compare/v8.0.0...v8.0.1
[8.0.0]: https://github.com/maci0/resembl/compare/v7.0.1...v8.0.0
[7.0.1]: https://github.com/maci0/resembl/compare/v7.0.0...v7.0.1
[7.0.0]: https://github.com/maci0/resembl/compare/v6.0.0...v7.0.0
[6.0.0]: https://github.com/maci0/resembl/compare/v5.4.2...v6.0.0
[5.4.2]: https://github.com/maci0/resembl/compare/v5.4.1...v5.4.2
[5.4.1]: https://github.com/maci0/resembl/compare/v5.4.0...v5.4.1
[5.4.0]: https://github.com/maci0/resembl/compare/v5.3.0...v5.4.0
[5.3.0]: https://github.com/maci0/resembl/compare/v5.2.0...v5.3.0
[5.2.0]: https://github.com/maci0/resembl/compare/v5.1.0...v5.2.0
[5.1.0]: https://github.com/maci0/resembl/compare/v5.0.0...v5.1.0
[5.0.0]: https://github.com/maci0/resembl/compare/v4.0.0...v5.0.0
[4.0.0]: https://github.com/maci0/resembl/compare/v3.12.0...v4.0.0
[3.12.0]: https://github.com/maci0/resembl/compare/v3.11.0...v3.12.0
[3.11.0]: https://github.com/maci0/resembl/compare/v3.10.2...v3.11.0
[3.10.1]: https://github.com/maci0/resembl/compare/v3.10.0...v3.10.1
[3.10.0]: https://github.com/maci0/resembl/compare/v3.9.0...v3.10.0
[3.9.0]: https://github.com/maci0/resembl/compare/v3.8.0...v3.9.0
[3.8.0]: https://github.com/maci0/resembl/compare/v3.7.0...v3.8.0
[3.7.0]: https://github.com/maci0/resembl/compare/v3.6.1...v3.7.0
[3.6.1]: https://github.com/maci0/resembl/compare/v3.6.0...v3.6.1
[3.6.0]: https://github.com/maci0/resembl/compare/v3.5.0...v3.6.0
[3.5.0]: https://github.com/maci0/resembl/compare/v3.4.0...v3.5.0
[3.4.0]: https://github.com/maci0/resembl/compare/v3.3.1...v3.4.0
[3.3.1]: https://github.com/maci0/resembl/compare/v3.3.0...v3.3.1
[3.3.0]: https://github.com/maci0/resembl/compare/v3.2.1...v3.3.0
[3.2.1]: https://github.com/maci0/resembl/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/maci0/resembl/compare/v3.1.4...v3.2.0
[3.1.4]: https://github.com/maci0/resembl/compare/v3.1.3...v3.1.4
[3.1.3]: https://github.com/maci0/resembl/compare/v3.1.2...v3.1.3
[3.1.2]: https://github.com/maci0/resembl/compare/v3.1.1...v3.1.2
[3.1.1]: https://github.com/maci0/resembl/compare/v3.1.0...v3.1.1
[3.1.0]: https://github.com/maci0/resembl/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/maci0/resembl/compare/v2.0.0...v3.0.0
[2.0.0]: https://github.com/maci0/resembl/compare/v1.2.0...v2.0.0
[1.2.0]: https://github.com/maci0/resembl/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/maci0/resembl/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/maci0/resembl/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/maci0/resembl/releases/tag/v0.1.0

[3.10.2]: https://github.com/maci0/resembl/releases/tag/v3.10.2
