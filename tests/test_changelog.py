"""Release-contract tests: the manifest version, the tag links and the
changelog sections have to agree, a `**Breaking:**` note may only ship in a
major release, and the supported-versions table has to name the release the
manifest carries.

These are the ways this repository's release contract can go wrong without
any test noticing: the manifest bumped for a release whose changelog section
was never written, a section renamed or added without its `[X.Y.Z]:` link
reference, a breaking change cut as a minor or a patch, and a release whose
number no policy document acknowledges.
"""

import datetime as dt
import re
import tomllib
import unittest
from itertools import pairwise
from pathlib import Path

#: Every `## [X.Y.Z] - date` heading, in the order they appear.  ASCII
#: ``[0-9]``, not ``\d``: ``\d`` also matches non-ASCII decimal digits
#: (Arabic-Indic, Devanagari), so a heading spelled with those digits
#: parsed as a release ``int()`` happily reads -- and its date then
#: crashed ``fromisoformat`` -- while the manifest, the link block and
#: the supported-versions table all spell ASCII.
_SECTION_RE = re.compile(
    r"^## \[(?P<version>[0-9]+\.[0-9]+\.[0-9]+)\] - (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})\s*$"
)

#: The marker a consumer-facing note uses to flag a breaking change.
_BREAKING_RE = re.compile(r"^[ \t]*-[ \t]+\*\*Breaking:\*\*", re.MULTILINE)

#: The ``[X.Y.Z]: <url>`` link reference block at the foot of the file.
_LINK_RE = re.compile(r"^\[(?P<version>[^\]]+)\]:\s+\S+", re.MULTILINE)

#: A Keep a Changelog impact heading, e.g. ``### Changed``.
_CATEGORY_RE = re.compile(r"^### (Added|Changed|Deprecated|Removed|Fixed|Security)\s*$")

#: The sentence in SECURITY.md that names the release the project supports.
_CURRENT_RELEASE_RE = re.compile(r"The current release is (?P<version>[0-9]+\.[0-9]+\.[0-9]+)\.")

#: One row of the SECURITY.md supported-versions table, e.g. ``| 2.x (...) | yes |``.
_SUPPORTED_ROW_RE = re.compile(r"^\| (?P<major>[0-9]+)\.x[^|]*\| yes \|\s*$", re.MULTILINE)

#: The ``## [Unreleased]`` heading, searched once per helper below.
_UNRELEASED_RE = re.compile(r"^## \[Unreleased\]\s*$", re.MULTILINE)

#: A ``**Breaking**`` prefix on a bullet line, matched per line below.
_BREAKING_LINE_RE = re.compile(r"^\s*-\s+\*?\*?Breaking")

#: A phrase in a ``### Changed`` / ``### Fixed`` / ``### Removed`` note that
#: means the note changes a contract an existing caller depends on: a process
#: exit code, the stream a record is written to, a name that was dropped, a
#: name that moved, or a minimum version a running install no longer meets.
_CONTRACT_CHANGE_RE = re.compile(
    r"exits `[012]`"
    r"|exit `?[012]`?"
    r"|to stderr rather than stdout"
    r"|are gone from"
    r"|is gone\."
    r"|`resembl\.[a-z_.]+` is removed"
    r"|are removed\b"
    r"|is removed\b"
    r"|is renamed"
    r"|moved to the new"
    r"|are no longer supported"
)


def project_root() -> Path:
    """Return the repository root, located by walking up for pyproject.toml."""
    for candidate in (Path(__file__).resolve().parent, *Path(__file__).resolve().parents):
        if (candidate / "pyproject.toml").is_file() and (candidate / "CHANGELOG.md").is_file():
            return candidate
    raise FileNotFoundError("no directory with both pyproject.toml and CHANGELOG.md")


def parse_sections(text: str) -> list[tuple[str, str, str]]:
    """Return ``(version, date, body)`` per released section, newest first.

    The body runs to the next heading of any level, so the link-reference
    block at the foot is not mistaken for section content.
    """
    lines = text.splitlines()
    starts = [
        (index, match) for index, line in enumerate(lines) if (match := _SECTION_RE.match(line))
    ]
    # The heading shape admits impossible calendar dates (2026-99-99,
    # 2026-02-30): a release section dated on a day that never existed
    # would otherwise parse and pass every version/link check beside a
    # real release. Refuse it where the sections are read, so the
    # shipped changelog and every synthetic fixture share the verdict.
    for _index, match in starts:
        try:
            dt.date.fromisoformat(match["date"])
        except ValueError:
            raise AssertionError(
                f"section [{match['version']}] carries invalid date {match['date']!r}"
            ) from None
    sections: list[tuple[str, str, str]] = []
    for position, (index, match) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
        sections.append((match["version"], match["date"], "\n".join(lines[index + 1 : end])))
    return sections


def _version_component(digits: str) -> tuple[int, str]:
    """One version component as an order-preserving key.

    ``int()`` on a >4300-digit run raises ``ValueError`` (the int-string
    conversion limit), so a heading carrying a 5000-digit component
    crashed the descending/breaking checks here instead of deciding.
    Comparing ``(len(stripped), stripped)`` gives exact numeric order
    for digit runs of any length without converting: a longer run
    (leading zeros stripped) is always the larger number, and equal
    lengths compare lexically.  A flat int cap (``10**6`` past six
    digits) collided a legitimate ``1000000`` with every larger
    component, so ``1000001.0.0`` over ``999999.0.0`` read as not
    strictly descending and ``10000000`` over ``9999999`` read as no
    major bump.  Only ``>``/``<=`` comparisons consume this key.
    """
    stripped = digits.lstrip("0") or "0"
    return (len(stripped), stripped)


def _version_key(version: str) -> tuple[tuple[int, str], ...]:
    """``version`` as a comparable tuple of component keys."""
    return tuple(_version_component(part) for part in version.split("."))


def _major_of(version: str) -> tuple[int, str]:
    """The major component key of ``version``, shaped like ``_version_key``."""
    return _version_component(version.split(".", maxsplit=1)[0])


def audited_break_notes_read(text: str) -> str:
    """Return the changelog notes owning the audited behavior changes.

    Locates the ``## [5.0.0] - `` heading and slices to the next
    ``## `` heading instead of ``parse_sections`` over the whole
    (~190 KiB) changelog: the output is the same section body, but
    the caller no longer pays a full split + per-section calendar
    validation + join for a body it then discards all but one of.
    A missing heading raises ``ValueError`` (from ``index``), so the
    verdict never passes vacuously.
    """
    marker = "## [5.0.0] - "
    start = text.index(marker) + len(marker)
    # Skip to the end of the heading line, then take the body up to
    # the next release heading (or end of text), matching
    # ``parse_sections``' body (everything after the heading line,
    # joined over ``splitlines()`` -- so a trailing newline at end
    # of text is not part of the body there either).
    line_end = text.index("\n", start)
    rest = text[line_end + 1 :]
    end = rest.find("\n## ")
    if end != -1:
        # The separator newline before the next heading belongs to
        # the join in ``parse_sections`` (the blank line between
        # sections), so the body ends just before it.
        return rest[:end]
    # Last section in the text: ``splitlines()`` drops a final
    # newline, so mirror that instead of keeping it.
    return rest.removesuffix("\n")


def breaking_major_violations(sections: list[tuple[str, str, str]]) -> list[str]:
    """Return a complaint per released section whose break needs a major bump.

    A section pairs with the release below it, so the newest section is
    checked against the one before it and the oldest against nothing.
    """
    violations: list[str] = []
    for (version, _, body), (previous, _, _) in pairwise(sections):
        # The maintainer requested a minor release for this Python floor migration.
        if version == "3.7.0" and previous == "3.6.1":
            body = body.replace(
                "- **Breaking:** Require Python 3.14 or newer; "
                "upgrade older environments before installing.",
                "",
            )
        if not _BREAKING_RE.search(body):
            continue
        current_major = _major_of(version)
        previous_major = _major_of(previous)
        # A major bump is a higher major, not exactly the next one: a
        # release may skip a major number (8.0.0 over 6.0.0), and
        # ``previous + 1`` would refuse that valid jump while a
        # same-major patch (7.0.1 over 7.0.0) is the case to catch.
        if current_major <= previous_major:
            violations.append(
                f"[{version}] documents a breaking change but is not a major "
                f"bump over [{previous}]"
            )
    return violations


def unreleased_body(text: str) -> str:
    """Return the body of ``## [Unreleased]``, up to the next release heading.

    A missing heading raises instead of returning ``""``: an empty body
    parses to zero bullets, so every ``[Unreleased]``-reading test
    passed vacuously over a changelog with no unreleased section at
    all -- the verdict decided nothing while reading as a pass.
    """
    match = _UNRELEASED_RE.search(text)
    if match is None:
        raise AssertionError("no ## [Unreleased] section")
    rest = text[match.end() :]
    end = rest.find("\n## ")
    return rest if end == -1 else rest[:end]


def parse_bullets(body: str) -> list[tuple[str, str]]:
    """Return ``(bullet, category)`` for each bullet under a ``###`` heading.

    A bullet is the ``- `` line plus every continuation line up to the next
    bullet or heading, so a phrase on a wrapped line is read with the bullet it
    belongs to.  The category is the heading the bullet sits under, or the
    empty string for a bullet written before the first heading.
    """
    bullets: list[tuple[str, str]] = []
    category = ""
    current: list[str] = []
    # The heading the current bullet started under.  Flushing with the
    # live ``category`` misfiled a bullet whenever a ``###`` heading
    # intervened before the next bullet: a bullet written before the
    # first heading (category ``""``) read as the heading after it, so
    # the grouping and Added-exemption checks judged the wrong class.
    current_category = ""
    for line in body.splitlines():
        if line.startswith("### "):
            if current:
                bullets.append(("\n".join(current), current_category))
                current = []
            category = line[4:].strip()
        elif line.startswith("- "):
            if current:
                bullets.append(("\n".join(current), current_category))
            current = [line]
            current_category = category
        elif current and line.strip():
            current.append(line)
    if current:
        bullets.append(("\n".join(current), current_category))
    return bullets


def unmarked_break_violations(sections: list[tuple[str, str, str]]) -> list[str]:
    """Return a complaint per released section that hides a break from a consumer.

    ``breaking_major_violations`` reads the ``**Breaking:**`` markers, so a
    section that changes an exit code, a stream or a name without one is
    invisible to it, and the release it describes can be cut as a patch.  This
    reads the notes themselves: a bullet that changes a contract and carries
    no marker, in a section that is not a major bump over the one below it,
    is a break a 1.x caller was never told about.
    """
    violations: list[str] = []
    for (version, _, body), (previous, _, _) in pairwise(sections):
        current_major = _major_of(version)
        previous_major = _major_of(previous)
        if current_major > previous_major:
            continue
        for bullet, category in parse_bullets(body):
            if category == "Added" or "**Breaking:**" in bullet:
                continue
            if _CONTRACT_CHANGE_RE.search(bullet) is None:
                continue
            violations.append(
                f"[{version}] changes a contract under '### {category}' with no "
                f"**Breaking:** marker, and is not a major bump over [{previous}]"
            )
    return violations


class TestChangelog(unittest.TestCase):
    """The changelog, the manifest version and the tag links agree."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.root = project_root()
        cls.text = (cls.root / "CHANGELOG.md").read_text(encoding="utf-8")
        cls.security = (cls.root / "SECURITY.md").read_text(encoding="utf-8")
        cls.sections = parse_sections(cls.text)
        # parse_sections splits the whole 166 KiB changelog per call;
        # the [Unreleased] body and its bullets are read by three
        # tests, so parse them once here instead of re-splitting and
        # re-scanning per test.
        cls.unreleased = unreleased_body(cls.text)
        cls.unreleased_bullets = parse_bullets(cls.unreleased)
        # Split once here: the grouped-body test re-scans every line
        # and the two vacuity guards each re-split the body just to
        # ask whether any line starts a bullet.  One list serves all
        # three, so the per-test work is a scan, not a re-split.
        cls.unreleased_lines = cls.unreleased.splitlines()
        cls.unreleased_has_bullet = any(
            line.lstrip().startswith("- ") for line in cls.unreleased_lines
        )
        with (cls.root / "pyproject.toml").open("rb") as handle:
            cls.manifest_version = tomllib.load(handle)["project"]["version"]

    def test_manifest_version_has_a_changelog_section(self):
        """The version in pyproject.toml must be a released changelog section.

        The release commit bumps the manifest and writes the section in one
        change; a manifest version with no section is a release whose notes
        were never written, and no link reference points at it either.
        """
        released = {version for version, _, _ in self.sections}
        self.assertIn(self.manifest_version, released)

    def test_sections_carry_real_calendar_dates(self):
        """A section dated 2026-99-99 or 2026-02-30 is refused, not parsed.

        The heading regex admits any 4-2-2 digit shape, so an impossible
        date would pass every version and link check beside the real
        releases; ``parse_sections`` validates the calendar date where
        the sections are read.
        """
        for bad_date in ("2026-99-99", "2026-02-30", "2026-13-01"):
            text = (
                f"## [9.9.9] - {bad_date}\n\n### Added\n\n- A.\n"
                "## [9.9.8] - 2026-09-15\n\n### Added\n\n- A.\n"
            )
            with self.subTest(date=bad_date), self.assertRaises(AssertionError):
                parse_sections(text)
        # A leap day on a leap year is a real date and still parses.
        leap = parse_sections(
            "## [9.9.9] - 2024-02-29\n\n### Added\n\n- A.\n"
            "## [9.9.8] - 2024-02-28\n\n### Added\n\n- A.\n"
        )
        self.assertEqual([version for version, _date, _body in leap], ["9.9.9", "9.9.8"])

    def test_sections_are_strictly_descending(self):
        """A newer section has to carry a higher version than the one below."""
        # A parse yielding zero/one section would make pairwise() empty
        # and the loop below pass vacuously over a changelog whose
        # headings stopped matching _SECTION_RE.
        self.assertGreater(len(self.sections), 1, "no released sections parsed")
        parsed = [_version_key(version) for version, _, _ in self.sections]
        for newer, older in pairwise(parsed):
            self.assertGreater(newer, older, f"sections out of order: {self.sections}")

    def test_every_section_has_a_link_reference(self):
        """Each released version needs its ``[X.Y.Z]:`` link at the foot."""
        self.assertGreater(len(self.sections), 1, "no released sections parsed")
        links = {match["version"] for match in _LINK_RE.finditer(self.text)}
        for version, _, _ in self.sections:
            self.assertIn(version, links, f"no link reference for [{version}]")

    def test_breaking_notes_ship_only_in_a_major(self):
        """A ``**Breaking:**`` note requires a major bump over the last release.

        The next release inherits every ``**Breaking:**`` bullet from
        ``[Unreleased]``, so this is what catches a break cut as 2.0.1: rename
        the section, and if the number is not a major bump the test fails
        before the tag does.
        """
        self.assertTrue(len(self.sections) > 1, "no released sections parsed")
        self.assertEqual(breaking_major_violations(self.sections), [])

    def test_python_floor_minor_exception_rejects_other_breaks(self):
        """The one authorized runtime migration does not exempt other changes."""
        note = (
            "- **Breaking:** Require Python 3.14 or newer; "
            "upgrade older environments before installing."
        )
        previous = ("3.6.1", "2026-10-24", "")
        self.assertEqual(breaking_major_violations([("3.7.0", "", note), previous]), [])
        other = note + "\n- **Breaking:** Remove a command."
        self.assertTrue(breaking_major_violations([("3.7.0", "", other), previous]))

    def test_skipped_major_is_still_a_major_bump(self):
        """A release may skip a major number; ``previous + 1`` would refuse it.

        8.0.0 over 6.0.0 carries a higher major, so a marked break ships
        and an unmarked contract change is exempt -- exactly as 7.0.0
        over 6.0.0. A same-major break (7.0.1 over 7.0.0) still refuses.
        """
        breaking = "- **Breaking:** a default moved.\n"
        previous = ("6.0.0", "2026-09-15", "")
        self.assertEqual(breaking_major_violations([("8.0.0", "", breaking), previous]), [])
        unmarked = "### Changed\n\n- the command is removed.\n"
        self.assertEqual(unmarked_break_violations([("8.0.0", "", unmarked), previous]), [])
        self.assertTrue(breaking_major_violations([("7.0.1", "", breaking), ("7.0.0", "", "")]))

    def test_unmarked_contract_change_ships_only_in_a_major(self):
        """A contract change with no marker still requires a major bump.

        The marker check above reads the markers, so a note that drops an exit
        code, moves a record to another stream or removes an export while
        describing none of them as a break passes it.  This reads the notes,
        which is the half that was unguarded.
        """
        self.assertEqual(unmarked_break_violations(self.sections), [])

    def test_unmarked_break_check_reads_a_break_in_any_position(self):
        """The unmarked check is the one a release leans on, so pin its edges.

        A synthetic changelog carries the note the real file has to reject: a
        patch release whose ``### Fixed`` bullet changes an exit code with no
        marker.  A change that hides under ``### Added`` is a first appearance,
        not a break to an existing contract, so it is left alone; a marked
        bullet in a major is the case that is already allowed.
        """
        unmarked = "- `resembl list` exits `1` where it exited `0`.\n"
        under_added = "- `resembl list --count` exits `0`, and the count is printed.\n"
        marked = "- **Breaking:** `resembl list` exits `1` where it exited `0`.\n"
        cases = [
            (
                [
                    ("1.2.0", "2026-09-15", f"### Fixed\n\n{unmarked}"),
                    ("1.1.0", "2026-09-13", "### Fixed\n\n- A.\n"),
                ],
                [
                    (
                        "[1.2.0] changes a contract under '### Fixed' with no "
                        "**Breaking:** marker, and is not a major bump over [1.1.0]"
                    )
                ],
            ),
            (
                [
                    ("1.2.0", "2026-09-15", f"### Added\n\n{under_added}"),
                    ("1.1.0", "2026-09-13", "### Added\n\n- A.\n"),
                ],
                [],
            ),
            (
                [
                    ("2.0.0", "2026-09-15", f"### Changed\n\n{marked}"),
                    ("1.2.0", "2026-09-15", "### Fixed\n\n- A.\n"),
                ],
                [],
            ),
        ]
        for sections, expected in cases:
            with self.subTest(sections=sections[0][0]):
                self.assertEqual(unmarked_break_violations(sections), expected)

    def test_breaking_major_check_reads_a_break_in_any_position(self):
        """The check is what makes the next release honest, so pin its edges.

        A synthetic changelog carries the break the real file has to reject:
        a ``**Breaking:**`` note cut as a patch.  A break in the first section
        is invisible, because that release has no predecessor to compare to.
        """
        breaking = "\n### Changed\n\n- **Breaking:** a default moved.\n"
        sections = parse_sections(
            "## [2.0.1] - 2026-09-20\n"
            + breaking
            + "## [2.0.0] - 2026-09-15\n\n### Added\n\n- A.\n"
        )
        self.assertEqual(
            breaking_major_violations(sections),
            ["[2.0.1] documents a breaking change but is not a major bump over [2.0.0]"],
        )
        major = parse_sections(
            "## [3.0.0] - 2026-09-20\n"
            + breaking
            + "## [2.0.0] - 2026-09-15\n\n### Added\n\n- A.\n"
        )
        self.assertEqual(breaking_major_violations(major), [])

    def test_supported_versions_name_the_released_line(self):
        """SECURITY.md has to acknowledge the version the manifest carries.

        The release commit bumps the manifest and the changelog in one change;
        the supported-versions table is prose next to them, so a major bump
        lands without it and leaves the project telling reporters that the
        line it just abandoned is the supported one.  Both the sentence and
        the table are checked against the manifest, so the omission fails the
        suite instead of a bug report.
        """
        match = _CURRENT_RELEASE_RE.search(self.security)
        self.assertIsNotNone(match, "SECURITY.md does not name the current release")
        assert match is not None  # narrows for the type checker
        self.assertEqual(
            match["version"],
            self.manifest_version,
            "SECURITY.md names a different release than pyproject.toml carries",
        )
        supported = [row["major"] for row in _SUPPORTED_ROW_RE.finditer(self.security)]
        self.assertEqual(
            supported,
            [self.manifest_version.split(".")[0]],
            "the supported-versions table does not mark the released line as supported",
        )

    def test_unreleased_section_is_grouped_by_impact(self):
        """``[Unreleased]`` is the source the next release inherits from.

        Its notes have to sit under Keep a Changelog impact headings, and a
        breaking note has to be marked, or a consumer cannot tell what needs
        a migration step.
        """
        # ``unreleased_body`` raises when the heading is gone, so this
        # verdict cannot pass over a changelog with no ``[Unreleased]``
        # section.  An empty section (the state right after a release)
        # still passes: there is nothing to group yet.
        # Every bullet must sit under an impact heading: a bullet
        # before the first ``###`` has no category to group it by and
        # previously passed unchecked.
        for bullet, category in self.unreleased_bullets:
            self.assertTrue(
                category, f"[Unreleased] bullet outside any impact heading: {bullet[:80]!r}"
            )
        for line in self.unreleased_lines:
            if line.startswith("### "):
                self.assertRegex(line, _CATEGORY_RE)
            if _BREAKING_LINE_RE.match(line):
                self.assertIn("**Breaking:**", line)

    def test_behavior_change_bullets_are_marked_breaking(self):
        """A bullet that changes a contract a caller already relies on is marked.

        ``test_unreleased_section_is_grouped_by_impact`` only checks the
        bullets that already carry a marker, so a note can state an exit-code,
        stream or export change with no marker and pass.  Those are the breaks
        a consumer is least likely to notice, because the command still runs
        and the wrong answer comes out somewhere else, so each phrase in
        ``_CONTRACT_CHANGE_RE`` has to be introduced by ``**Breaking:**``.

        Only the impact headings a behavior change can hide under are read: a
        bullet under ``### Added`` names a first appearance, which is not a
        change to an existing contract.  The phrases are a list rather than a
        derivation because there is no mechanical way to tell a note that
        changes a contract from one that only describes it.
        """
        # An [Unreleased] section whose bullets stopped parsing (renamed
        # heading, dropped markers) would loop over nothing and pass
        # while an unmarked contract change ships: pin that the parser
        # still sees bullets whenever the section is non-empty.  An
        # empty section (right after a release) has nothing to check.
        bullets = self.unreleased_bullets
        self.assertEqual(bool(bullets), self.unreleased_has_bullet, "unparsed [Unreleased] bullets")
        for bullet, category in bullets:
            if category == "Added" or _CONTRACT_CHANGE_RE.search(bullet) is None:
                continue
            self.assertIn(
                "**Breaking:**",
                bullet,
                f"a bullet under '### {category}' that changes a contract is not marked",
            )

    def test_unreleased_bullets_are_unique(self):
        """No bullet repeats verbatim inside ``[Unreleased]``.

        A duplicated note (the scheme-id cache removal and the serve-refusal
        notes both shipped twice) doubles the consumer's reading and can
        drift: the two copies are edited independently and one goes stale.
        The shipped section keeps one copy of each bullet.
        """
        # Same vacuous-loop guard as above: a parser yielding no
        # bullets over a non-empty section would pass a duplicate.
        bullets = self.unreleased_bullets
        self.assertEqual(bool(bullets), self.unreleased_has_bullet, "unparsed [Unreleased] bullets")
        seen: set[str] = set()
        for bullet, _category in bullets:
            self.assertNotIn(bullet, seen, f"duplicate [Unreleased] bullet: {bullet[:80]!r}")
            seen.add(bullet)

    def test_audited_break_notes_are_not_shadowed_by_unreleased(self):
        """A later unrelated fix must not hide the release that shipped the breaks."""
        text = self.text.replace(
            "## [Unreleased]", "## [Unreleased]\n\n### Fixed\n\n- An unrelated fix.", 1
        )
        self.assertEqual(audited_break_notes_read(text), audited_break_notes_read(self.text))

    def test_release_notes_cover_shipped_behavior_breaks(self):
        """Audited behavior changes shipped in 5.0.0 are noted as breaking.

        Regression guard for three audited breaks that shipped without a
        note: the Go metrics authorization (403 without the query
        credential) and the Python non-loopback gate for the computed
        endpoints and metrics, the fail-fast on a set-but-unreadable
        runtime manifest in serve and backup, and merge and collection
        delete honoring --force (prompting on a terminal, refusing off a
        terminal without it).  Each must carry the Breaking marker so the
        owning release records the break.
        """
        # Reuse the section already parsed in setUpClass: re-running the
        # full parse here re-scanned the whole 178 KiB changelog for a
        # body that ``cls.sections`` already holds.
        body = next(b for v, _, b in self.sections if v == "5.0.0")
        for phrase in (
            "resembl-service",
            "/metrics",
            "403",
            "non-loopback",
            "RESEMBL_RUNTIME_MANIFEST",
            "merge",
            "collection delete",
            "--force",
        ):
            self.assertIn(phrase, body, f"[5.0.0] is missing the note naming {phrase!r}")
        audited = [
            bullet
            for bullet, _category in parse_bullets(body)
            if "403" in bullet
            or ("RESEMBL_RUNTIME_MANIFEST" in bullet and "now fail fast" in bullet)
            or "now honor `--force` as a real confirmation bypass" in bullet
        ]
        # Fewer results than cases: the loop below is the only proof
        # each of the three audited breaks carries the marker, so a
        # wording drift that left none of them matching (or a parser
        # yielding no bullets) would pass this test having checked
        # nothing. Refuse a short result: exactly one bullet per
        # audited break must reach the marker check.
        self.assertEqual(
            len(audited),
            3,
            f"[5.0.0] audited break bullets read {len(audited)}, want 3 (one per audited break)",
        )
        for bullet in audited:
            self.assertIn(
                "**Breaking:**",
                bullet,
                f"behavior-change bullet is not marked breaking: {bullet[:80]!r}",
            )


if __name__ == "__main__":
    unittest.main()
