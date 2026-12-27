"""Read-only statistics over a resembl store.

Everything here answers a question about the database as it stands
(``resembl stats``, the similarity estimate behind it) and none of it writes:
the sampled-row helpers, the seeded draw behind them, and the two ``db_verb``
reports built on those.  They live apart from :mod:`resembl.core` so a
question about the store does not sit in the middle of the snippet and
collection write paths, which is where the calls to them come from.
"""

from __future__ import annotations

import logging
import os
import random
import threading

from sqlmodel import Session, col, func, select

from .models import Snippet
from .scoring import (
    code_tokenize,
    minhash_ensure_packed,
    minhash_num_perm,
)

logger = logging.getLogger(__name__)

#: Environment variable holding the seed for every sampled value in a run
#: (see :func:`sample_rng`).  Unset, one seed is drawn from the OS for the
#: whole process and reported, so a run can still be replayed by setting
#: this variable; set, the whole run draws the same samples, which is what
#: makes a recorded result replayable.
SEED_ENV_VAR = "RESEMBL_SEED"

#: The one generator every sample in a run draws from, and the seed it was
#: built from.  One generator per process, not one per draw: a per-draw
#: generator replayed the first value over and over, so every sample in a
#: seeded run covered the same rows (correlated estimates, and a vocabulary
#: count that ignored all but one window of the checksum key space), and an
#: unseeded run drew a fresh OS seed per draw, so a number it reported could
#: not be reproduced at all.
_SAMPLE_RNG: random.Random | None = None
_SAMPLE_SEED: int | None = None

#: Serializes construction of, replacement of, and draws from
#: :data:`_SAMPLE_RNG`.  The lazy singleton was built, tested and published in
#: one unsynchronized check-then-act, so two threads sampling at once could
#: each build a generator and whichever published last silently discarded the
#: other's draws (or kept drawing from a generator whose seed the other thread
#: had already reported as the run's replay seed).  ``random.Random`` is not a
#: thread-safe generator either — ``randbytes`` feeds ``getrandbits``, a
#: multi-step Mersenne-Twister state update that two threads can interleave
#: inside — so the draw itself is taken under the same lock.  Reentrant, so
#: :func:`_sample_key` can hold it across ``sample_rng()``.  No I/O runs
#: under it.
_SAMPLE_LOCK = threading.RLock()


def sample_seed_get() -> int | None:
    """Return the seed behind this process's samples, ``None`` before the first one."""
    return _SAMPLE_SEED


def sample_rng() -> random.Random:
    """Return the process-wide generator every sampled value is drawn from.

    Seeded from :data:`SEED_ENV_VAR` when it is set, so two runs with the
    same seed draw the same sequence of samples.  Unset, one seed is drawn
    from the OS, logged at INFO with the value to replay with, and reused
    for the rest of the process.  The draws are sampling offsets over the
    checksum key space, not secrets, so a logged seed carries no security
    weight.  Reading the variable per call (rather than caching the seed at
    import) keeps the seam usable by a test or an embedding process that
    changes it between calls; a changed value restarts the stream.
    """
    global _SAMPLE_RNG, _SAMPLE_SEED  # pylint: disable=global-statement

    env_seed = os.environ.get(SEED_ENV_VAR)
    if env_seed is not None and not env_seed.strip():
        env_seed = None
    with _SAMPLE_LOCK:
        if env_seed is None:
            if _SAMPLE_RNG is None:
                import secrets

                _SAMPLE_SEED = secrets.randbits(64)
                _SAMPLE_RNG = random.Random(_SAMPLE_SEED)
                logger.info(
                    "The sample is random. %s=%d repeats it.",
                    SEED_ENV_VAR,
                    _SAMPLE_SEED,
                    # ``stats`` prints the seed itself when it matters.
                    extra={"in_result": True},
                )
            return _SAMPLE_RNG

        # Decimal only: base-0 parsing rejects plain decimal spellings with
        # a leading zero ("0123" raised, though it is a valid decimal seed)
        # and silently accepts hex/octal spellings, while the documented
        # contract is a plain integer (see docs/man.md).  ``int`` itself
        # takes surrounding whitespace and underscores, so " 42 " / "4_2"
        # keep parsing as before.
        try:
            seed = int(env_seed.strip(), 10)
        except ValueError as e:
            raise ValueError(f"{SEED_ENV_VAR}={env_seed!r} is not an integer") from e
        if _SAMPLE_RNG is None or seed != _SAMPLE_SEED:
            _SAMPLE_SEED = seed
            _SAMPLE_RNG = random.Random(seed)
        return _SAMPLE_RNG


def sample_randbytes(n: int) -> bytes:
    """Return *n* bytes from the process-wide generator, drawn atomically.

    ``random.Random`` is not thread-safe: ``randbytes`` feeds ``getrandbits``,
    a multi-step Mersenne-Twister state update that two threads can interleave
    inside, so the draw itself is taken under :data:`_SAMPLE_LOCK`.  This is
    the one entry point every draw — sampling keys and request ids alike —
    goes through.  The generator :func:`sample_rng` returns is the shared
    instance, not a private copy: a caller drawing from it directly must
    hold :data:`_SAMPLE_LOCK` across its draws, exactly as here, and must
    never reseed it — a reseed silently restarts the process-wide seeded
    stream, so two runs (or two estimates in one run) can no longer be
    told apart by replaying the reported seed.
    """
    with _SAMPLE_LOCK:
        return sample_rng().randbytes(n)


def _sample_key() -> str:
    """Return the 32-byte hex key a row sample starts from.

    The next draw from :func:`sample_rng`, so one seed reproduces the whole
    run's sequence of samples.  Held under :data:`_SAMPLE_LOCK` so the draw
    is atomic: two threads sampling concurrently would otherwise interleave
    inside the generator's state update, and a seeded run would stop being
    reproducible.
    """
    return sample_randbytes(32).hex()


def _random_snippet_rows(
    session: Session,
    limit: int,
    columns: tuple = (Snippet,),
) -> list:
    """Return up to *limit* uniformly random snippet rows via the checksum PK.

    ``ORDER BY random() LIMIT n`` evaluates the random function for every
    row and keeps the top-N — linear in the table size (measured ~21 ms at
    200k rows, ~100 s at a billion).  Checksums are content hashes, uniform
    over the 64-hex key space, so a contiguous run starting at a random key
    is a uniform sample, and the PK index makes it O(limit) regardless of
    table size (~0.6 ms measured).  Keys near the end of the key space wrap
    around via a second indexed query.  A table of *n* rows has only *n*
    such runs, each drawn with the probability of the key gap before its
    first row, so two draws return the same run with probability about
    ``2/n``.  The starting key comes from
    :func:`_sample_key`, so the sample is reproducible from a seed.

    Callers that need only a subset of columns pass *columns* (e.g.
    ``(Snippet.checksum, Snippet.minhash)``) so the dominant ``code``
    column never enters the ORM for a sample that discards it.
    """
    key = _sample_key()
    rows = list(
        session.exec(
            select(*columns).where(Snippet.checksum >= key).order_by(Snippet.checksum).limit(limit)
        ).all()
    )
    if len(rows) < limit:
        rows += list(
            session.exec(
                select(*columns)
                .where(Snippet.checksum < key)
                .order_by(Snippet.checksum)
                .limit(limit - len(rows))
            ).all()
        )
    return rows


def _similarity_estimate(
    session: Session, sample_size: int = 100, *, count: int | None = None
) -> tuple[float | None, int]:
    """Estimate average Jaccard similarity and name the usable sample size.

    Returns ``(None, n)`` when fewer than two usable fingerprints remain:
    an average over zero or one pair decides nothing, where the historical
    1.0 read as perfect similarity for an empty sample.  ``n`` is the
    count actually compared (after corrupt/stale blobs are skipped), so a
    reader knows whether the figure covered the whole corpus or a sample.

    *count* optionally carries a caller-measured snippet count (``db_stats``
    already counts for its own report), sparing this helper its second
    full-table ``COUNT`` on the same session.
    """
    if isinstance(sample_size, bool) or not isinstance(sample_size, int) or sample_size < 1:
        raise ValueError(f"sample_size must be at least 1, got {sample_size!r}")
    if count is None:
        count = session.exec(select(func.count(col(Snippet.checksum)))).one()
    if count < 2:
        return None, count

    if count > sample_size:
        # Random sample directly in SQL — no need to load the whole table.
        # Only (checksum, minhash) are needed; fetching full rows would pull
        # the dominant ``code`` column through the ORM for nothing.
        sample_rows = list(
            _random_snippet_rows(session, sample_size, (Snippet.checksum, Snippet.minhash))
        )
    else:
        # Small database (count <= sample_size): only (checksum, minhash)
        # are needed for the similarity estimate.  ``Snippet.get_all``
        # would pull the ``code`` column (dominant size) through the ORM
        # for every row just to discard it; fetch the two columns instead.
        sample_rows = list(
            session.exec(select(Snippet.checksum, Snippet.minhash).order_by(Snippet.checksum)).all()
        )

    # Normalize and validate each sampled fingerprint, skipping corrupt ones
    # (disk rot) — one bad blob must not crash `stats` on a large database.
    # Stale-perm blobs are skipped the same way, matching the index build
    # and find paths: a mixed-perm database (config flip between writes)
    # must not crash the similarity estimate too.
    blobs: list[tuple[str, bytes]] = []
    for checksum, minhash in sample_rows:
        try:
            blobs.append((checksum, minhash_ensure_packed(minhash)))
        except ValueError:
            logger.warning(
                "Skipping snippet %s in the similarity sample: corrupt fingerprint.",
                checksum,
            )

    if not blobs:
        return None, 0

    # Keep only blobs at the sample's majority permutation count; a
    # well-formed blob at a different count is stale for this sample.
    # ``minhash_ensure_packed`` has already validated every header above,
    # and the compact format's length is exactly ``8 + 4 * num_perm``, so
    # length alone reports the count — the same rejection without
    # re-parsing each header (the find path's ``_candidate_blobs_scorable``
    # makes the same cut, against the query's count).  Majority, not
    # first-lane: with order by checksum a single stale row sorted
    # first used to set the width and drop every genuine lane beside
    # it, shipping ``(None, 1)`` over a corpus full of usable pairs.
    # Ties keep the earliest blob's width, so a sample with no majority
    # reads exactly as the first-lane cut read.
    width_counts: dict[int, int] = {}
    for _checksum, blob in blobs:
        width_counts[len(blob)] = width_counts.get(len(blob), 0) + 1
    widest_len = max(width_counts.items(), key=lambda item: item[1])[0]
    # ``minhash_num_perm`` still validates the kept width's header, so a
    # blob whose length matches the majority width but whose header
    # claims another count is refused here exactly as the length cut
    # below refused it before (``minhash_ensure_packed`` validated each
    # blob's own header, so this only fires on a hand-built length).
    num_perm = (widest_len - 8) // 4
    expected_len = 8 + 4 * num_perm
    packed_blobs: list[bytes] = []
    for checksum, blob in blobs:
        if len(blob) != expected_len or minhash_num_perm(blob) != num_perm:
            logger.warning(
                "Skipping snippet %s in the similarity sample: "
                "fingerprint permutation count does not match %d.",
                checksum,
                num_perm,
            )
            continue
        packed_blobs.append(blob)

    num_snippets = len(packed_blobs)
    if num_snippets < 2:
        return None, num_snippets

    import numpy as np

    values = np.frombuffer(b"".join([blob[8:] for blob in packed_blobs]), dtype=">u4").reshape(
        num_snippets, num_perm
    )
    # Accumulate the integer equality counts, not the per-pair floats: a
    # float64 sum over ``count / num_perm`` values reassociates pairwise
    # (numpy's blocked reduction), so the result depended on numpy's
    # reduction blocking and differed across builds for non-power-of-two
    # permutation counts.  One Python-int total and one correctly rounded
    # division at the end gives the exact rational mean on every build.
    total_count = 0
    for i in range(num_snippets - 1):
        row_counts = (values[i + 1 :] == values[i]).sum(axis=1, dtype=np.int64)
        total_count += int(row_counts.sum())
    num_pairs = num_snippets * (num_snippets - 1) // 2
    return total_count / (num_perm * num_pairs), num_snippets


def db_calculate_average_similarity(session: Session, sample_size: int = 100) -> float | None:
    """Estimate average Jaccard similarity from a random sample.

    Raises ``ValueError`` for a *sample_size* below 1: a zero size samples
    nothing and would report perfect similarity (1.0) for an empty sample,
    and a negative size is passed to SQL ``LIMIT`` as-is, where SQLite
    treats ``LIMIT -1`` as "no limit" and loads the whole table.  A
    non-integer size is refused too: a float truncates or errors at the
    SQL ``LIMIT`` and a NaN compares false against every count, taking
    the whole-corpus branch while asking for a sample.

    With fewer than two usable fingerprints there is no pair to average,
    so this returns ``None`` deciding nothing — never 1.0.  The old 1.0
    guard read as a measured perfect similarity over zero pairs to any
    direct caller, and this helper's return carries no compared-count
    beside it for the caller to discriminate with (``db_stats`` gets
    that count from :func:`_similarity_estimate` directly).  A genuine
    perfect sample still returns 1.0.
    """
    result, _sampled = _similarity_estimate(session, sample_size)
    return result


_VOCABULARY_SAMPLE_SIZE = 2000


def db_stats(session: Session) -> dict:
    """Return database statistics, naming what each estimate sampled.

    ``vocabulary_size`` and ``avg_jaccard_similarity`` are estimates over a
    bounded sample on a large database (see below), so the counts they
    actually covered ride along as ``vocabulary_sampled`` and
    ``similarity_sampled``: without them a reader cannot tell an exact
    whole-corpus figure from a 2,000-row sample, or a 100-row similarity
    sample from the full corpus, and two runs' figures compare as if they
    measured the same units.  An empty database (or a similarity sample
    with fewer than two usable rows) has no average at all: both averages
    are ``None`` deciding nothing, where 0/0.0 read as a measured zero
    (``avg_snippet_size`` 0 on an empty corpus was indistinguishable from
    a genuine corpus of empty snippets averaging 0.0 chars).
    """
    num_snippets = session.exec(select(func.count(col(Snippet.checksum)))).one()
    if num_snippets == 0:
        return {
            "num_snippets": 0,
            "avg_snippet_size": None,
            "vocabulary_size": 0,
            "vocabulary_sampled": 0,
            "avg_jaccard_similarity": None,
            "similarity_sampled": 0,
        }

    # Aggregate the average snippet size in SQL instead of loading every row.
    avg_size = session.exec(select(func.avg(func.length(Snippet.code)))).one()
    # ``avg`` is NULL only when no row contributes; on a non-empty corpus
    # that means every ``code`` is NULL, so there is no average to report
    # (``None``, not 0.0) -- a genuine all-empty corpus averages 0.0 and
    # must stay distinguishable from it.
    avg_snippet_size = None if avg_size is None else float(avg_size)

    # Vocabulary: tokenize a bounded random sample so the command stays
    # constant-time at scale (tokenizing every code took ~1 min at 500k).
    # For small databases the sample is the whole corpus (exact).
    # Only the ``code`` column is fetched; the rest of the row is discarded.
    # A select of one column yields its values, not rows of one.
    sample_codes = _random_snippet_rows(session, _VOCABULARY_SAMPLE_SIZE, (Snippet.code,))
    all_tokens: set[str] = set()
    for code in sample_codes:
        all_tokens.update(code_tokenize(code))

    similarity, similarity_sampled = _similarity_estimate(session, count=num_snippets)
    return {
        "num_snippets": num_snippets,
        "avg_snippet_size": avg_snippet_size,
        # Estimated from up to _VOCABULARY_SAMPLE_SIZE sampled snippets on
        # large databases; ``vocabulary_sampled`` names what it covered.
        "vocabulary_size": len(all_tokens),
        "vocabulary_sampled": len(sample_codes),
        "avg_jaccard_similarity": similarity,
        "similarity_sampled": similarity_sampled,
    }
