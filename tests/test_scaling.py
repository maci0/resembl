"""Tests for the scaling and performance work in resembl.

Covers:
- Compact raw MinHash storage (``minhash_pack``/``minhash_unpack``) and
  rejection of legacy pickle blobs (never deserialized).
- Consistency between ``code_create_minhash`` and
  ``code_create_minhash_batch`` (weighted shingling parity after ``reindex``).
- ``snippet_add_batch`` bulk import semantics (dedup, alias merge, empty
  skipping, chunked ``IN`` queries for very large batches).
- The database-backed LSH cache (legacy cache files ignored, not loaded).
- Candidate fetching with more than one chunk's worth of LSH candidates.
"""

# pylint: disable=protected-access  # tests exercise private internals
# pylint: disable=consider-using-with  # a test keeps a temp file, a temp
# directory or a child process open for the whole test body on purpose

import concurrent.futures
import itertools
import json
import os
import pickle
import random
import re
import struct
import tempfile
import threading
import unittest
from collections.abc import Callable
from typing import ClassVar, cast
from unittest.mock import patch

from sqlalchemy import func
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, SQLModel, create_engine, select, text

from resembl.cache import (
    lsh_cache_load,
    lsh_cache_save,
    lsh_index_build,
)
from resembl.core import (
    NUM_PERMUTATIONS,
    code_create_minhash,
    code_create_minhash_batch,
    db_merge,
    db_reindex,
    snippet_add,
    snippet_add_batch,
    snippet_delete,
    snippet_find_matches,
    snippet_get,
    snippet_lex,
    snippet_prepare,
)
from resembl.diagnostics import (
    SEED_ENV_VAR,
    _sample_key,
    db_calculate_average_similarity,
    db_stats,
    sample_rng,
)
from resembl.lsh import lsh_index_clear, lsh_meta_get
from resembl.models import (
    Snippet,
    minhash_ensure_packed,
    minhash_jaccard,
    minhash_num_perm,
    minhash_pack,
    minhash_unpack,
)
from tests import counting_selects, require_value
from tests.lock_probe import ReachedLock, wait_with_budget


class _InlineCountingExecutor(concurrent.futures.ProcessPoolExecutor):
    """Runs submits inline; records each job exactly once."""

    # pylint: disable=arguments-differ,super-init-not-called,unused-argument
    def __init__(self, *args, **kwargs):
        self.submitted: list[object] = []

    def submit(self, fn, *args, **kwargs):
        self.submitted.append(fn)
        future: concurrent.futures.Future = concurrent.futures.Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as exc:
            future.set_exception(exc)
        return future

    def shutdown(self, wait=True, **kwargs):
        return None

    # pylint: enable=arguments-differ,super-init-not-called,unused-argument


ENGINE = create_engine("sqlite:///:memory:")

_N_RUNS_RE = re.compile(r"(?m)^\s+n_runs = (\d+)\s*$")


def _sample_state_snapshot(diagnostics) -> tuple[object, object]:
    """Return the diagnostics ``(_SAMPLE_RNG, _SAMPLE_SEED)`` pair under its lock.

    Production reads and writes the pair only under ``_SAMPLE_LOCK``
    (:func:`resembl.diagnostics.sample_rng`), so a test that rewrites the
    pair to simulate a fresh process must take the same lock: unlocked
    assignments let a concurrent drawer observe a torn pair -- the new
    generator with the old seed, or no generator with a live seed -- and
    rebuild or keep drawing from a stream the test meant to discard.
    """
    with diagnostics._SAMPLE_LOCK:
        return (diagnostics._SAMPLE_RNG, diagnostics._SAMPLE_SEED)


def _sample_state_replace(diagnostics, rng: object, seed: object) -> None:
    """Replace the diagnostics ``(_SAMPLE_RNG, _SAMPLE_SEED)`` pair under its lock.

    Arguments are the replacement generator and seed, published together:
    no drawer can run between the two assignments, so it never sees one
    updated without the other (see :func:`_sample_state_snapshot`).
    """
    with diagnostics._SAMPLE_LOCK:
        diagnostics._SAMPLE_RNG = rng
        diagnostics._SAMPLE_SEED = seed


def _unpickle_canary() -> None:
    """Called only if a hostile pickle blob is ever deserialized."""
    raise AssertionError("hostile pickle blob was deserialized")


def _exact_mean_jaccard(blobs: list[bytes]) -> float:
    """Return the exact rational mean pairwise Jaccard of *blobs*.

    Equal-lane counts are summed as Python ints and divided once via
    :class:`fractions.Fraction`, mirroring ``db_calculate_average_similarity``.
    Summing the per-pair floats (``count / num_perm`` each) reassociates and
    can land a last bit away from the correctly rounded rational mean at
    non-power-of-two permutation counts (perm=100: float-sum mean differs
    in the final bit), so a float-sum oracle would reject the exact result
    the production code now guarantees.
    """
    from fractions import Fraction

    import numpy as np

    from resembl.scoring import minhash_num_perm

    n = len(blobs)
    if n < 2:
        raise ValueError("_exact_mean_jaccard needs at least 2 blobs")
    num_perm = minhash_num_perm(blobs[0])
    # Integer equality counts via numpy, mirroring the production
    # ``db_calculate_average_similarity`` oracle: ``frombuffer`` on the
    # joined payloads avoids one ``struct.unpack`` tuple per blob, and
    # the vectorized compare replaces the O(n^2 * num_perm) interpreted
    # double loop (measured ~17x at n=100, ~16x at n=30).  Counts are
    # summed as Python ints and divided once, so the result is still
    # the exact rational mean, not a reassociated float sum.
    values = np.frombuffer(b"".join(blob[8:] for blob in blobs), dtype=">u4").reshape(n, num_perm)
    total = 0
    for i in range(n - 1):
        # Sum the whole compare block directly: the per-row int64
        # counts array and its second sum only fed this same total.
        total += int((values[i + 1 :] == values[i]).sum())
    return float(Fraction(total, num_perm * (n * (n - 1) // 2)))


class BaseScalingTest(unittest.TestCase):
    """Shared in-memory DB + isolated cache dir for every test.

    The schema is created once for the module's shared engine; each test
    empties every table (child tables first, by reverse dependency order)
    instead of dropping and recreating it, and isolation is unchanged --
    every test still starts from empty tables. (A build-host timing once
    put create+drop at 12.9 ms vs 4.9 ms for this cleanup on a 50-row
    batch; it was recorded with no base, rounds or noise floor, so it
    decides nothing and is not kept as the reason for this shape.)
    A test that drops a table outright (see
    ``test_verify_survives_missing_bucket_table``) is restored by the
    ``create_all`` in ``tearDown``.
    """

    _TABLES_REVERSED: ClassVar[list[str]] = [
        table.name for table in reversed(SQLModel.metadata.sorted_tables)
    ]
    # Probe-gated restore: ``create_all`` on an existing schema costs
    # ~0.19 ms median here (metadata walk + per-table check) against
    # ~0.08 ms for one ``sqlite_master`` lookup, paid on every test's
    # tearDown for a restore that only one test needs. The probe names
    # exactly the missing tables, so ``create_all`` runs only when one
    # is actually gone -- the DELETEs below then never touch a missing
    # table, and a dropped table still comes back before them.
    _TABLE_NAMES: ClassVar[frozenset[str]] = frozenset(
        table.name for table in SQLModel.metadata.sorted_tables
    )

    @classmethod
    def _restore_missing_tables(cls) -> None:
        """Recreate any table a test dropped on the shared engine.

        One ``sqlite_master`` probe instead of an unconditional
        ``create_all`` walk: when nothing is missing (every test but
        the dropped-table one) this is a single indexed lookup and
        ``create_all`` is skipped entirely; when a table is missing,
        ``create_all`` restores it (a no-op for the tables still
        present) before the caller's DELETEs run.
        """
        with Session(ENGINE) as session:
            rows = OrmSession.execute(
                session, text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).all()
        present = {row[0] for row in rows}
        if not present >= cls._TABLE_NAMES:
            SQLModel.metadata.create_all(ENGINE)

    @classmethod
    def setUpClass(cls) -> None:
        SQLModel.metadata.create_all(ENGINE)

    def setUp(self):
        self.session = Session(ENGINE)
        self._cache_dir = tempfile.TemporaryDirectory()
        self._env_patch = patch.dict(os.environ, {"RESEMBL_CACHE_DIR": self._cache_dir.name})
        self._env_patch.start()

    def tearDown(self):
        self._env_patch.stop()
        self._cache_dir.cleanup()
        self.session.close()
        # Recreate first (probe-gated): a test that dropped a table
        # outright (test_verify_survives_missing_bucket_table) must not
        # make the DELETE below fail on the missing table.
        self._restore_missing_tables()
        with Session(ENGINE) as session:
            for name in self._TABLES_REVERSED:
                OrmSession.execute(session, text(f"DELETE FROM {name}"))
            session.commit()


class TestMinHashStorage(BaseScalingTest):
    """Compact raw-uint32 MinHash serialization."""

    def test_pack_unpack_roundtrip(self):
        m = code_create_minhash("push ebx; mov eax, dword [esp+0x10]; pop ebx; ret")
        raw = minhash_pack(m)
        # 4-byte magic + 4-byte permutation count + one uint32 per permutation
        self.assertEqual(len(raw), 8 + 4 * NUM_PERMUTATIONS)
        self.assertTrue(raw.startswith(b"RMLH"))
        restored = minhash_unpack(raw)
        # Identical lanes: count == num_perm, so the ratio is exactly 1.0
        # (dyadic), not merely within places=6 of it.
        self.assertEqual(m.jaccard(restored), 1.0)

    def test_pack_self_describing_permutation_count(self):
        m = code_create_minhash("nop")
        raw = minhash_pack(m)
        num_perm = struct.unpack(">I", raw[4:8])[0]
        self.assertEqual(num_perm, NUM_PERMUTATIONS)
        self.assertEqual(len(raw), 8 + 4 * num_perm)

    def test_minhash_new_reuses_materialized_template(self):
        """``minhash_new`` must not re-draw permutations per fingerprint.

        The template cache only pays off if the cached template's lazy
        permutation table is materialized: a clone that inherits
        ``_permutations = None`` re-draws it on first update, making
        the cache a no-op.  Patch the RNG out to prove a warm
        ``minhash_new`` neither constructs nor updates through it --
        a work count, not a timing, so the verdict needs no quiet
        machine.
        """
        from resembl.scoring import minhash_new

        minhash_new(NUM_PERMUTATIONS)  # warm the template cache
        with patch(
            "resembl.minhash.np.random.RandomState",
            side_effect=AssertionError("permutation table was regenerated"),
        ):
            m = minhash_new(NUM_PERMUTATIONS)
            m.update_batch([b"shingle-a", b"shingle-b"])
        self.assertEqual(len(m), NUM_PERMUTATIONS)

    def test_packed_jaccard_matches_object_jaccard(self):
        m1 = code_create_minhash("push ebx; mov eax, dword [esp+0x10]; pop ebx; ret")
        m2 = code_create_minhash("push ebx; mov ecx, dword [esp+0x10]; pop ebx; ret")
        m3 = code_create_minhash("cpuid; rdtsc; ret")
        # The packed scalar must keep the object form's float bits:
        # a tolerance comparison passes a reassociated count one ulp
        # away, which the exact-output contract forbids.
        for other in (m2, m3):
            expected = other.jaccard(m1)
            got = minhash_jaccard(minhash_pack(m1), minhash_pack(other))
            self.assertEqual(struct.pack(">d", got), struct.pack(">d", expected))
        # Legacy (non-packed) blobs are rejected, never deserialized.
        with self.assertRaises(ValueError):
            minhash_jaccard(pickle.dumps(m1), pickle.dumps(m2))

    def test_surrogate_input_does_not_crash(self):
        """Checksum/minhash must be total over any str (fuzzer-found crash).

        ``find --query`` receives argv decoded with surrogateescape, so a
        stray invalid byte can produce a lone surrogate.  Previously the
        UTF-8 encode raised UnicodeEncodeError; the encode now uses
        ``surrogatepass`` so these functions never crash on any input.
        """
        from resembl.core import code_create_minhash, snippet_prepare, string_checksum

        nasty = "push ebx\nmov eax, \udb6b\npop ebx\nret"
        self.assertIsInstance(string_checksum(nasty), str)
        m = code_create_minhash(nasty)
        self.assertEqual(m.jaccard(code_create_minhash(nasty)), 1.0)  # deterministic
        prepared = snippet_prepare("f", nasty)
        self.assertIsNotNone(prepared)

    def test_unpack_legacy_pickle_raises_value_error(self):
        """Legacy pickled fingerprints are rejected without deserialization.

        Old databases migrate through the version-stamp reindex path, which
        recomputes fingerprints from code — the blob itself is hostile input
        (a pickle is executable) and must only produce ``ValueError``.
        """
        m = code_create_minhash("mov eax, 1")
        legacy = pickle.dumps(m)
        with self.assertRaises(ValueError):
            minhash_unpack(legacy)
        with self.assertRaises(ValueError):
            minhash_ensure_packed(legacy)

    def test_num_perm_rejects_missing_magic(self):
        """A valid count and length cannot hide an unsupported blob format."""
        raw = b"xxxx" + struct.pack(">I", 2) + b"\x00" * 8
        with self.assertRaisesRegex(ValueError, "missing RMLH magic"):
            minhash_num_perm(raw)

    def test_unpack_corrupt_payload(self):
        raw = b"RMLH" + struct.pack(">I", 128) + b"\x00" * 100
        with self.assertRaises(ValueError):
            minhash_unpack(raw)

    def test_pack_rejects_counts_the_blob_format_cannot_hold(self):
        """Pack must not emit a blob its own reader rejects.

        ``MinHash`` accepts any count from 1 to 2**32 (datasketch parity),
        but the packed format only holds 2..MAX_NUM_PERM per
        ``minhash_num_perm``. Packing a 1-perm or over-cap fingerprint
        used to succeed and then fail on ``minhash_unpack`` as
        "implausible", so producer and consumer disagreed.
        """
        from resembl.minhash import MinHash
        from resembl.scoring import MAX_NUM_PERM

        for num_perm in (1, MAX_NUM_PERM + 1):
            with self.subTest(num_perm=num_perm):
                with self.assertRaises(ValueError):
                    minhash_pack(MinHash(num_perm=num_perm, seed=1))

    def test_snippet_add_stores_compact_format(self):
        snippet_add(self.session, "s", "MOV EAX, 1")
        row = require_value(self.session.exec(select(Snippet)).first())
        self.assertTrue(row.minhash.startswith(b"RMLH"))
        self.assertEqual(len(row.minhash), 8 + 4 * NUM_PERMUTATIONS)
        # Not merely non-None: the unpacked sketch must be the sketch
        # of the stored code.  A header over zeros (or another
        # snippet's lanes) unpacks without error and passes
        # assertIsNotNone, yet breaks every later find against it.
        from resembl.scoring import code_create_minhash

        stored = require_value(snippet_get(self.session, row.checksum)).get_minhash_obj()
        self.assertEqual(stored.jaccard(code_create_minhash("MOV EAX, 1")), 1.0)
        self.assertEqual(minhash_pack(stored), row.minhash)


class TestMinHashTemplateBound(BaseScalingTest):
    """The MinHash template cache stays bounded under cycling perm counts."""

    def test_template_cache_is_bounded(self):
        from resembl.scoring import _MINHASH_TEMPLATES, _MINHASH_TEMPLATES_MAX, minhash_new

        # A cache that never stores anything is also "bounded": pin that
        # a template is actually held, then that cycling past the cap
        # evicts instead of growing without limit.
        minhash_new(64)
        self.assertIn(64, _MINHASH_TEMPLATES)
        self.assertGreater(len(_MINHASH_TEMPLATES), 0)

        counts = [_MINHASH_TEMPLATES_MAX + 10, *range(64, 64 + _MINHASH_TEMPLATES_MAX + 10)]
        for num_perm in counts:
            minhash_new(num_perm)
        self.assertLessEqual(len(_MINHASH_TEMPLATES), _MINHASH_TEMPLATES_MAX)
        self.assertGreater(len(_MINHASH_TEMPLATES), 0)

    def test_evicted_template_is_rebuilt_identically(self):
        from resembl.scoring import (
            _MINHASH_TEMPLATES,
            _MINHASH_TEMPLATES_MAX,
            minhash_new,
        )

        minhash_new(4096)
        expected = minhash_new(64)
        for num_perm in range(65, 65 + _MINHASH_TEMPLATES_MAX):
            minhash_new(num_perm)
        self.assertNotIn(64, _MINHASH_TEMPLATES, "the oldest template must have been evicted")
        rebuilt = minhash_new(64)
        rebuilt.update(b"push ebx; ret")
        expected.update(b"push ebx; ret")
        # Eviction costs a rebuild, never a different fingerprint.
        self.assertEqual(rebuilt.hashvalues.tolist(), expected.hashvalues.tolist())


class TestTemplateCloneParity(BaseScalingTest):
    """Template-cloned ``minhash_new`` lanes equal a fresh ``MinHash``.

    ``minhash_new`` clones a cached template's permutation tables and
    all-max lanes instead of drawing fresh ones; the exact-output
    contract is that the clone is byte-identical to a directly
    constructed ``MinHash(num_perm, seed=MINHASH_SEED)``.  The scoped
    pins only proved the warm path does not re-draw:
    ``test_minhash_new_reuses_materialized_template`` asserts a length,
    and the eviction pin compares two clones against each other, so a
    shared/truncated/wrong-seed copy (or a clone folding through a
    shared array) ships green.  Compare every lane as integer bits
    against the fresh-draw reference on edge items (empty input,
    maximal bytes, a duplicate), through both scalar ``update`` and
    batched ``update_batch``, at odd/boundary widths (2 is the
    packed-format floor, 97 is non-dyadic, 4096 is the cap).
    """

    def test_template_clone_lanes_match_fresh_draw(self):
        """Clone digests/permutations equal fresh lanes; no aliasing."""
        from resembl.minhash import MinHash
        from resembl.scoring import MINHASH_SEED, minhash_new

        items = [b"", b"\xff" * 32, b"MOV EAX, 1", b"cpuid", b"MOV EAX, 1"]
        for num_perm in (2, 3, 97, NUM_PERMUTATIONS, 4096):
            with self.subTest(num_perm=num_perm):
                template_clone = minhash_new(num_perm)
                fresh = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
                # Non-vacuity: the tables must differ across lanes, or
                # an all-equal table would pass trivially.
                self.assertNotEqual(
                    template_clone.permutations[0].tolist(),
                    template_clone.permutations[1].tolist(),
                    f"num_perm={num_perm}: permutation lanes collapsed",
                )
                batched = minhash_new(num_perm)
                for item in items:
                    template_clone.update(item)
                    fresh.update(item)
                batched.update_batch(items)
                fresh_digest = fresh.digest().tolist()
                self.assertEqual(
                    template_clone.digest().tolist(),
                    fresh_digest,
                    f"num_perm={num_perm}: scalar fold diverged from fresh draw",
                )
                self.assertEqual(
                    batched.digest().tolist(),
                    fresh_digest,
                    f"num_perm={num_perm}: batch fold diverged from fresh draw",
                )
                self.assertEqual(
                    template_clone.permutations[0].tolist(),
                    fresh.permutations[0].tolist(),
                    f"num_perm={num_perm}: permutation-a diverged (template copy fault)",
                )
                self.assertEqual(
                    template_clone.permutations[1].tolist(),
                    fresh.permutations[1].tolist(),
                    f"num_perm={num_perm}: permutation-b diverged (template copy fault)",
                )
                # The template must stay at the all-max sentinel, and a
                # fresh clone must not alias its arrays.  Checked on a
                # fresh clone before any fold: ``update`` rebinds
                # ``hashvalues`` via ``np.minimum``, so an aliased clone
                # that has already folded no longer shares the array.
                pristine = minhash_new(num_perm)
                self.assertEqual(
                    pristine.digest().tolist(),
                    [2**32 - 1] * num_perm,
                    f"num_perm={num_perm}: template mutated through a clone",
                )
                fresh_clone = minhash_new(num_perm)
                fresh_clone.hashvalues[0] = 0
                perm_a, perm_b = fresh_clone.permutations
                pristine_a, pristine_b = pristine.permutations
                self.assertIsNot(perm_a, pristine_a)
                self.assertIsNot(perm_b, pristine_b)
                self.assertEqual(perm_a.tolist(), pristine_a.tolist())
                self.assertEqual(perm_b.tolist(), pristine_b.tolist())
                self.assertEqual(
                    minhash_new(num_perm).digest().tolist(),
                    [2**32 - 1] * num_perm,
                    f"num_perm={num_perm}: in-place write moved the template",
                )


class TestUpdateBatchPassBoundary(BaseScalingTest):
    """``update_batch`` lanes stay exact across its internal pass boundary.

    ``update_batch`` folds ``_BATCH_PASS`` elements per pass (a
    ``(elements, num_perm)`` numpy temporary).  The clone-parity pin
    above folds only five items, so it proves the within-pass lanes
    but never reaches the second pass: a pass loop that dropped the
    short tail (``itertools.batched`` without the final chunk), reset
    lanes between passes, or transposed a later pass would still
    match a fresh draw on five items.  This pin uses distinct items
    sized to cross one boundary -- ``_BATCH_PASS - 1``, a full pass,
    a full pass plus one -- and compares every lane as integer bits
    against folding the same items one by one through scalar
    ``update``.  Distinctness plus a digest check against
    ``_BATCH_PASS + 1`` items alone keeps the tail lane
    non-vacuous: dropping it must change the digest.

    Exact-output contract: ``update_batch`` documents "identical
    result to repeated ``update``", so equality is bit-for-bit on the
    integer lanes, never a reducing checksum or a tolerance.
    """

    def test_update_batch_matches_scalar_across_pass_boundary(self):
        """Batched fold equals scalar fold past ``_BATCH_PASS`` items."""
        from resembl.minhash import _BATCH_PASS, MinHash
        from resembl.scoring import MINHASH_SEED, minhash_new

        # Small perm width keeps the covered boundary cheap: the pass
        # count is over elements, not lanes, so perm=2 crosses the same
        # boundary this pin exists for.
        num_perm = 2
        rng = random.Random(20261211)
        base_items = [
            f"shingle-{i}-{rng.randrange(2**32):08x}".encode() for i in range(_BATCH_PASS)
        ]
        # Non-vacuity: every item distinct, so a dropped or duplicated
        # tail lane cannot hide behind a duplicate fold.
        self.assertEqual(len(set(base_items)), len(base_items))

        def scalar_digest(items: list[bytes]) -> list[int]:
            fresh = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
            for item in items:
                fresh.update(item)
            return fresh.digest().tolist()

        def batched_digest(items: list[bytes]) -> list[int]:
            clone = minhash_new(num_perm)
            clone.update_batch(items)
            return clone.digest().tolist()

        # Tail item searched to win at least one lane over the full
        # first pass, so a second pass that dropped it changes the
        # digest (a random tail item almost surely wins nothing over
        # 4096 minima and the pin would be vacuous).
        full_pass_digest = scalar_digest(base_items)
        tail_item = next(
            candidate
            for candidate in (
                f"tail-{i}-{rng.randrange(2**32):08x}".encode() for i in itertools.count()
            )
            if any(
                value < current
                for value, current in zip(scalar_digest([candidate]), full_pass_digest, strict=True)
            )
        )
        base_items.append(tail_item)

        for count in (_BATCH_PASS - 1, _BATCH_PASS, _BATCH_PASS + 1):
            with self.subTest(count=count):
                items = base_items[:count]
                self.assertEqual(
                    batched_digest(items),
                    scalar_digest(items),
                    f"count={count}: batched lanes diverged from scalar fold",
                )
        # The tail lane is load-bearing: an item past one full pass
        # must move the digest, or the boundary compares above prove
        # nothing about the second pass.
        self.assertNotEqual(
            batched_digest(base_items[:_BATCH_PASS]),
            batched_digest(base_items),
            "items past one full pass did not move any lane; boundary pin would be vacuous",
        )
        self.assertEqual(
            batched_digest(base_items),
            scalar_digest(base_items),
            "full-pass-plus-tail lanes diverged from scalar fold",
        )


class TestBatchConsistency(BaseScalingTest):
    """code_create_minhash_batch must agree with code_create_minhash."""

    def test_jaccard_batch_bit_identical_to_scalar(self):
        """The numpy (SIMD) batch Jaccard is bit-identical to the scalar one.

        The contract is exact (``api_reference.md``: "bit-identical to
        repeated ``minhash_jaccard`` calls"), so ``assertEqual`` on
        floats is too weak — ``-0.0 == 0.0`` and a reassociated sum
        can hide in ``assertAlmostEqual``.  Compare the float64 bits of
        every lane via ``struct.pack``, over random and edge hash
        values (0 / 2**32-1), duplicate lanes, a short final batch
        (fewer candidates than ``chunk_size``) and chunk sizes that
        split the candidate list unevenly.  A lane that reads past the
        end, appends a spare lane, or reassociates the count fails here.
        """
        from resembl.scoring import minhash_jaccard_batch

        # Cache one Struct per count and one ">d" packer for bits():
        # packed() runs per blob and bits() per lane over the same
        # counts, so recompiling the format (and re-parsing ">d")
        # per call was repeated work for identical bytes.
        _uint_structs: dict[int, struct.Struct] = {}
        _pack_double = struct.Struct(">d").pack

        def packed(values):
            count = len(values)
            lanes = _uint_structs.get(count)
            if lanes is None:
                lanes = _uint_structs[count] = struct.Struct(f">{count}I")
            return b"RMLH" + struct.pack(">I", count) + lanes.pack(*values)

        def bits(values):
            return [_pack_double(v) for v in values]

        rng = random.Random(20261211)
        for perm in (3, 100, NUM_PERMUTATIONS):
            with self.subTest(perm=perm):
                query = packed([rng.randrange(2**32) for _ in range(perm)])
                blobs = [
                    packed([rng.choice((0, 2**32 - 1, rng.randrange(2**32))) for _ in range(perm)])
                    for _ in range(11)
                ]
                blobs[0] = query  # exact match lane
                blobs[1] = blobs[2]  # duplicate lanes must agree
                expected = [minhash_jaccard(query, b) for b in blobs]
                for chunk_size in (1, 2, 4, perm, 50_000):
                    with self.subTest(chunk_size=chunk_size):
                        got = minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)
                        self.assertEqual(len(got), len(expected))
                        self.assertEqual(bits(got), bits(expected))
                # Mixed short batch: fewer rows than one chunk.
                self.assertEqual(
                    bits(minhash_jaccard_batch(query, blobs[:1])),
                    bits(expected[:1]),
                )

    def test_jaccard_batch_tied_lanes_match_scalar_bits(self):
        """Tied small-domain lanes keep scalar bits where float32 would not.

        ``test_jaccard_batch_bit_identical_to_scalar`` draws full-range
        uint32 lanes, so equality counts are almost always 0 (or the
        full self-match): a batch lane that divided in float32 — or
        reassociated the count — still lands on those endpoints
        bit-for-bit at non-dyadic perms and the fault ships green.
        This pin uses lanes over values 0..3 at an odd/tied width
        (99), forcing interior counts strictly between 0 and perm,
        and compares every lane as raw float64 bits against scalar
        ``minhash_jaccard`` (never through a reducing checksum).
        Non-vacuity: at least one interior count where the float32
        quotient's bits differ from the scalar bits, a duplicate
        lane, the exact self-match lane and a zero-match lane, so
        a collapsed or cheaper lane form cannot pass.  Chunk sizes
        1, 4 (short final batch over 7 candidates) and the default
        pin the short-tail lanes too.
        """
        import numpy as np

        from resembl.scoring import minhash_jaccard_batch

        # One ">d" packer shared by bits(): bits() runs per lane, so
        # re-parsing ">d" through the module function per lane was
        # repeated work for identical bytes.
        _pack_double = struct.Struct(">d").pack

        def packed(values):
            count = len(values)
            return b"RMLH" + struct.pack(">I", count) + struct.Struct(f">{count}I").pack(*values)

        def bits(values):
            return [_pack_double(v) for v in values]

        perm = 99
        rng = random.Random(20261211)
        query_values = [rng.randrange(4) for _ in range(perm)]
        query = packed(query_values)
        blobs = [packed([rng.randrange(4) for _ in range(perm)]) for _ in range(5)]
        blobs[0] = query  # exact match lane: count == perm
        blobs[1] = blobs[2]  # duplicate lanes must agree bit-for-bit
        # Zero-match lane: every lane shifted off the query value.
        blobs.append(packed([(value % 4 + 1) % 4 for value in query_values]))
        expected = [minhash_jaccard(query, b) for b in blobs]
        fmt = f">{perm}I"
        unpack = struct.Struct(fmt).unpack
        counts = [
            sum(1 for a, b in zip(query_values, unpack(blob[8:]), strict=True) if a == b)
            for blob in blobs
        ]
        self.assertEqual(counts[0], perm, "self-match lane missing; pin would be vacuous")
        self.assertEqual(counts[-1], 0, "zero-match lane missing; pin would be vacuous")
        interior = [c for c in counts if 0 < c < perm]
        self.assertTrue(interior, f"no interior count lane: {counts}")
        self.assertGreater(
            len(set(interior)), 1, f"interior lanes collapsed to one count: {counts}"
        )
        # Scalar bits are the correctly rounded rational count/perm.
        for count, value in zip(counts, expected, strict=True):
            self.assertEqual(
                bits([value]),
                bits([count / perm]),
                f"lane count={count}: scalar reference is not count/perm",
            )
        # Non-vacuity: a float32 lane must differ on at least one
        # interior lane, or the bit compare below cannot catch a
        # cheaper lane form (at perm=99, count=1 already differs).
        float32_lanes = [float(np.float32(count) / np.float32(perm)) for count in counts]
        self.assertNotEqual(
            bits(float32_lanes),
            bits(expected),
            "float32 lanes already match scalar bits; bit check would be vacuous",
        )
        for chunk_size in (1, 4, 50_000):
            with self.subTest(chunk_size=chunk_size):
                got = minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)
                self.assertEqual(len(got), len(expected))
                self.assertEqual(
                    bits(got),
                    bits(expected),
                    f"chunk_size={chunk_size}: tied batch lanes diverged from scalar bits",
                )

    def test_jaccard_batch_refuses_malformed_lanes_like_scalar(self):
        """Batch refusals match scalar ``(type, message)`` verbatim, any chunk.

        The numpy lanes validate length/header before the strided
        reshape and hand a non-packed (legacy/pickle) lane -- or a
        non-packed query -- to the scalar path for the whole list.
        A sole-lane malformed blob, one in a later chunk
        (``chunk_size=2``), and a malformed query must all raise the
        scalar ``ValueError`` verbatim: a bare reshape error, a
        scored prefix from an earlier chunk, or a silently scored
        spare lane would ship a wrong/cryptic verdict while the
        well-formed bit pins above stay green.  Genuine lanes beside
        each refusal stay bit-exact (0.25 needs no ``-0.0`` reading).
        """
        from resembl.scoring import minhash_jaccard_batch

        def packed(values):
            count = len(values)
            return b"RMLH" + struct.pack(">I", count) + struct.Struct(f">{count}I").pack(*values)

        def refusal_message(run):
            try:
                run()
            except ValueError as exc:
                return (type(exc).__name__, str(exc))
            self.fail("malformed lane was scored instead of refused")
            raise AssertionError("unreachable")  # pylint: disable=unreachable

        query = packed([10, 20, 30, 40])
        genuine = packed([10, 99, 99, 99])
        malformed = (
            genuine + b"XX",  # long: valid header, trailing bytes
            genuine[:-4],  # short: truncated payload
            packed([10, 20, 30]),  # wrong permutation count
            b"not-packed",  # legacy/non-packed: scalar fallback
        )
        for bad in malformed:
            with self.subTest(bad=bad[:12]):
                want = refusal_message(lambda bad=bad: minhash_jaccard(query, bad))
                self.assertEqual(
                    refusal_message(lambda bad=bad: minhash_jaccard_batch(query, [bad])),
                    want,
                )
                # Later chunk: chunk 1 scores genuine lanes, chunk 2
                # holds the malformed lane; no partial prefix ships.
                self.assertEqual(
                    refusal_message(
                        lambda bad=bad: minhash_jaccard_batch(
                            query, [genuine, genuine, bad, genuine], chunk_size=2
                        )
                    ),
                    want,
                )
                # Malformed query: swapped counts read as (bad vs query)
                # in the scalar message, so compare against that call.
                want_query = refusal_message(lambda bad=bad: minhash_jaccard(bad, genuine))
                self.assertEqual(
                    refusal_message(lambda bad=bad: minhash_jaccard_batch(bad, [genuine])),
                    want_query,
                )
                self.assertEqual(minhash_jaccard_batch(query, [genuine]), [0.25])
        self.assertEqual(minhash_jaccard_batch(query, []), [])
        # Chunk-size refusal is part of the batch contract: a bool
        # reads as 1 and a float would leak a bare TypeError from
        # range unless refused with this ValueError before any lane runs.
        for bad_size in (0, -1, True, 2.5):
            with self.subTest(chunk_size=bad_size):
                with self.assertRaisesRegex(ValueError, "chunk_size must be at least 1"):
                    # ty: ignore[invalid-argument-type]: non-int probe (True/2.5 above)
                    minhash_jaccard_batch(query, [genuine], chunk_size=bad_size)

    def test_batch_matches_single_consistency(self):
        codes = [
            "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
            "cpuid; mov ecx, 0x1a; rdtsc",
            "nop",
            "",
            "MOV EAX, 1",
        ]
        singles = [code_create_minhash(c) for c in codes]
        batch = code_create_minhash_batch(codes)
        for m1, m2 in zip(singles, batch, strict=True):
            # Batch parity is lane-identical, so the jaccard is exactly
            # 1.0 (count == num_perm), not merely close to it.
            self.assertEqual(m1.jaccard(m2), 1.0)

    def test_batch_digests_match_scalar_lanes_positionally(self):
        """Batch lanes equal scalar digests, lane for lane, in order.

        A self-Jaccard of 1.0 (above) reduces the lanes before the
        comparison: a batch that permuted its lanes, duplicated one
        snippet's fingerprint onto another, or dropped the short
        tail still reports 1.0 against itself paired positionally
        only if the pairing is re-derived from the same permuted
        list.  Compare every digest lane as integers against the
        scalar ``code_create_minhash`` lane at the same position,
        including the empty-code sentinel lane, and require the
        batch digests distinct (except that sentinel) so a collapsed
        batch cannot pass.
        """
        codes = [
            "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
            "cpuid; mov ecx, 0x1a; rdtsc",
            "nop",
            "",
            "MOV EAX, 1",
            "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
        ]
        singles = [code_create_minhash(c) for c in codes]
        batch = code_create_minhash_batch(codes)
        self.assertEqual(len(batch), len(singles))
        # One digest list per lane, reused for the loop, the distinct
        # count and the duplicate-lane pins below instead of re-deriving
        # ``digest().tolist()`` on every look: same lists, same verdict.
        batch_digests = [m.digest().tolist() for m in batch]
        for lane, want in enumerate(singles):
            self.assertEqual(
                batch_digests[lane],
                want.digest().tolist(),
                f"lane={lane}: batch digest diverged from scalar",
            )
        distinct = {tuple(digest) for digest in batch_digests}
        # Five distinct codes (one duplicate) plus the empty sentinel
        # lane: a batch that collapsed every lane to one fingerprint
        # would show a single digest here.
        self.assertEqual(len(distinct), 5)
        # The duplicate code must land on the duplicate lane, not the
        # first: positional identity, not set membership.
        self.assertEqual(batch_digests[5], batch_digests[0])
        self.assertNotEqual(batch_digests[5], batch_digests[1])

    def test_batch_digests_match_scalar_at_nondefault_params(self):
        """Batch lanes equal scalar digests at non-default (ngram, perm, normalize).

        The positional pin above drives ``code_create_minhash_batch`` at
        its defaults (``ngram_size=3``, ``num_perm=NUM_PERMUTATIONS``,
        ``normalize=True``).  A batch that hardcoded any of those --
        shingling at the default width while the caller asked for 2 or
        5, or normalizing when told not to -- would still pass at the
        defaults yet fingerprint differently from its scalar twin, and
        ``reindex`` (which drives the batch form) would silently change
        existing similarity scores.  Compare every digest lane as
        integers against ``code_create_minhash`` at the same kwargs,
        including the empty-code sentinel lane, and require a
        moved-parameter lane to actually differ from its default-param
        lane so the comparison cannot pass on inputs the parameter
        never touches.
        """
        codes = [
            "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
            "",
            "MOV EAX, 1\nRET",
            "cpuid; mov ecx, 0x1a; rdtsc; ret",
            "MOV EAX, 1\nRET",
        ]
        param_sets = (
            {"ngram_size": 2, "num_perm": 64},
            {"ngram_size": 5, "num_perm": 97, "normalize": False},
            {"num_perm": 17},
        )
        # Scalar lanes per param set, built once and reused by the
        # non-vacuity check below (it rebuilt the same 15 fingerprints).
        singles_by_params: list[list] = []
        for kwargs in param_sets:
            with self.subTest(kwargs=kwargs):
                singles = [code_create_minhash(code, **cast("dict", kwargs)) for code in codes]
                singles_by_params.append(singles)
                batch = code_create_minhash_batch(codes, **cast("dict", kwargs))
                self.assertEqual(len(batch), len(singles))
                for lane, (got, want) in enumerate(zip(batch, singles, strict=True)):
                    self.assertEqual(
                        got.digest().tolist(),
                        want.digest().tolist(),
                        f"lane={lane} kwargs={kwargs!r}: batch digest diverged from scalar",
                    )
                # Positional identity: the duplicate code lands on the
                # duplicate lane at these params too.
                self.assertEqual(
                    batch[4].digest().tolist(),
                    batch[2].digest().tolist(),
                    f"kwargs={kwargs!r}: duplicate code not on the duplicate lane",
                )
        # Non-vacuity: each moved parameter changes at least one lane
        # versus its default-param fingerprint, so a batch that ignored
        # it were compared against scalars built with it would fail.
        defaults = [code_create_minhash(code) for code in codes]
        for kwargs, moved in zip(param_sets, singles_by_params, strict=True):
            with self.subTest(kwargs=kwargs):
                differs = any(
                    (
                        got.digest().tolist() != want.digest().tolist()
                        if len(want) == len(got)
                        else True
                    )
                    for got, want in zip(moved, defaults, strict=True)
                )
                self.assertTrue(
                    differs,
                    f"kwargs={kwargs!r}: no lane differs from defaults; pin would be vacuous",
                )

    def test_batch_weighted_shingling(self):
        """Weighted insertion must apply in batch mode too (rare instrs)."""
        rare = "cpuid; mov ecx, 0x1a; rdtsc; ret"
        common = "push ebx; mov eax, 1; pop ebx; ret"
        m_rare = code_create_minhash_batch([rare])[0]
        m_common = code_create_minhash_batch([common])[0]
        # Distinct enough that they are far apart in fingerprint space.
        self.assertLess(m_rare.jaccard(m_common), 0.5)

    def test_weighted_shingling_actually_weights(self):
        """A rare-instruction shingle must change the fingerprint.

        Regression test: datasketch's update takes the per-position minimum,
        so hashing the *same* bytes multiple times is a no-op.  The weighted
        insertion hashes w distinct pseudo-elements per weight-w shingle; a
        shingle containing a rare instruction must therefore produce a
        different fingerprint than the same shingle unweighted.
        """
        from resembl.models import minhash_new

        rare_shingle = ("CPUID", "REG", "RDTSC")
        common_shingle = ("MOV", "REG", "IMM")

        def build(weighted: bool):
            m = minhash_new(NUM_PERMUTATIONS)
            inputs: list[bytes] = []
            for shingle in (rare_shingle, common_shingle):
                base = " ".join(shingle).encode("utf8")
                if weighted and shingle == rare_shingle:
                    inputs.extend(base + b"|" + str(k).encode("utf8") for k in range(3))
                else:
                    inputs.append(base)
            m.update_batch(inputs)
            return m

        weighted = build(weighted=True)
        unweighted = build(weighted=False)
        self.assertLess(weighted.jaccard(unweighted), 1.0)

    def test_reindex_preserves_fingerprints(self):
        code = "push esi; mov esi, dword [esp+0CH]; push edi; mov edi, dword [esp+0CH]"
        snippet_add(self.session, "fn", code)
        row = require_value(self.session.exec(select(Snippet)).first())
        before = row.get_minhash_obj()
        db_reindex(self.session)
        self.session.expire_all()
        after = require_value(self.session.exec(select(Snippet)).first()).get_minhash_obj()
        # Reindex recomputes from the same code deterministically, so the
        # lanes are identical and the jaccard is exactly 1.0.
        self.assertEqual(before.jaccard(after), 1.0)

    def test_parallel_reindex_matches_sequential(self):
        """db_reindex(jobs=N) must produce the same fingerprints as jobs=1.

        The parallel arm runs through an inline counting executor so
        the banded submit/apply protocol is proven to have run on
        every host: with a real process pool this compares the
        sequential fallback with itself wherever a pool cannot spawn
        (a sandbox without POSIX semaphores), passing a banded
        regression it never exercised.  The executor runs the real
        ``_reindex_prepare`` worker per submission and records every
        batch, so ``submitted`` proves each of the 3 batches ran
        exactly once through the banded path.
        """
        items = [
            snippet_prepare(f"fn_{i}", f"PUSH EBP\nMOV EBP, ESP\nMOV EAX, {i}\nPOP EBP\nRET", 3)
            for i in range(30)
        ]
        snippet_add_batch(self.session, [i for i in items if i])

        checksums = sorted(self.session.exec(select(Snippet.checksum)).all())
        self.assertEqual(len(checksums), 30)

        counting = _InlineCountingExecutor()
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _counting=counting, **k: _counting,
        ):
            db_reindex(self.session, jobs=2, batch_size=10)
        # 30 rows at batch_size=10 is 3 batches through the banded
        # path, each submitted exactly once.
        self.assertEqual(len(counting.submitted), 3, "banded path did not submit every batch once")
        self.session.expire_all()
        par_blobs = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())

        db_reindex(self.session, jobs=1, batch_size=10)
        self.session.expire_all()
        seq_blobs = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())

        self.assertEqual(set(par_blobs), set(seq_blobs))
        for checksum in checksums:
            self.assertEqual(par_blobs[checksum], seq_blobs[checksum])

    def _seed_stale_fingerprints(self) -> dict[str, bytes]:
        """Insert snippets with deliberately WRONG fingerprints.

        Simulates a legacy / stale-format database that reindex must heal.
        Returns checksum -> the expected healed blob.
        """
        codes = [f"PUSH EBP\nMOV EBP, ESP\nMOV EAX, {i}\nPOP EBP\nRET" for i in range(30)]
        prepared = [p for p in (snippet_prepare(f"fn_{i}", c, 3) for i, c in enumerate(codes)) if p]
        rows = [
            {
                "checksum": cs,
                "names": json.dumps([name]),
                "code": code,
                "minhash": minhash_pack(code_create_minhash(code + "\nNOP")),
                "tags": "[]",
                "collection": None,
            }
            for cs, name, code, _mh in prepared
        ]
        insert_sql = (
            "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
            "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
        )
        OrmSession.execute(self.session, text(insert_sql), rows)
        self.session.commit()
        return {cs: minhash_pack(code_create_minhash(code)) for cs, _name, code, _mh in prepared}

    def test_parallel_reindex_persists_every_batch(self):
        """db_reindex(jobs=N) must persist fingerprint updates for ALL batches.

        Regression: ``apply_batch`` used to call ``session.expunge_all()``,
        which detached batches that were already fetched but still queued
        in flight — their subsequent ``minhash`` writes became invisible to
        ``flush`` and every batch but the first kept its stale fingerprint
        while the run reported full success.  Re-running on an already
        current database cannot detect this (identical fingerprints are a
        no-op), so the test seeds stale blobs and requires all of them to
        be healed.
        """
        expected = self._seed_stale_fingerprints()

        # Prove the banded branch ran: on a machine where a real pool
        # cannot spawn, ``db_reindex`` silently redoes every batch
        # sequentially and this test would compare the sequential path
        # with itself, passing a regression in the parallel apply path
        # it exists to catch. An inline counting executor submits the
        # real ``_reindex_prepare`` work and records every batch.
        counting = _InlineCountingExecutor()
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _counting=counting, **k: _counting,
        ):
            result = db_reindex(self.session, ngram_size=3, batch_size=10, jobs=2)

        # 30 stale rows at batch_size=10 is 3 batches, each submitted once.
        self.assertEqual(len(counting.submitted), 3, "parallel path did not submit every batch")
        self.assertEqual(result["num_reindexed"], len(expected))

        self.session.expire_all()
        stored = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        for checksum, blob in expected.items():
            self.assertEqual(
                stored[checksum],
                blob,
                f"fingerprint for {checksum} was not persisted by the parallel reindex",
            )

    def test_parallel_reindex_survives_broken_pool(self):
        """An unusable process pool degrades to a correct sequential reindex.

        The pool can be unavailable at runtime (e.g. spawned from a stdin
        script).  ``db_reindex`` must log a warning and redo every batch
        sequentially instead of failing or leaving stale fingerprints.
        """
        expected = self._seed_stale_fingerprints()

        with (
            patch(
                "concurrent.futures.ProcessPoolExecutor",
                side_effect=OSError("process pool unavailable"),
            ),
            self.assertLogs("resembl.core", level="WARNING") as logs,
        ):
            result = db_reindex(self.session, jobs=2, batch_size=10)

        # Pin the retrying-sequentially verdict, not any log containing
        # "sequentially": an unrelated sequential note would pass a bare
        # membership gate while the pool-failure retry never ran.
        self.assertEqual(len(logs.output), 1, logs.output)
        self.assertIn("Parallel reindex failed", logs.output[0])
        self.assertIn("retrying sequentially", logs.output[0])
        self.assertEqual(result["num_reindexed"], len(expected))

        self.session.expire_all()
        stored = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        for checksum, blob in expected.items():
            self.assertEqual(stored[checksum], blob)

    def test_parallel_reindex_odd_count_not_multiple_of_batch(self):
        """Every row reindexed when count is no multiple of batch/jobs.

        31 rows at batch_size=10 leaves a 1-row final batch; a banded
        form that dropped the short batch (or applied batches out of
        order against the wrong rows) leaves stale blobs behind.  Seed
        stale fingerprints so a missed row cannot hide behind identical
        recomputation, and prove the pool actually ran candidates
        (a silent sequential fallback compares the code with itself):
        an in-process counting executor runs the real ``_reindex_prepare``
        worker for every submission, so the proof holds on a machine
        whose ``/dev/shm`` refuses named semaphores and no process can
        spawn (the sequential fallback would leave ``submitted`` empty).
        """
        expected_all = self._seed_stale_fingerprints()  # 30 stale rows
        extra = snippet_prepare("fn_extra", "PUSH EBP\nMOV EBP, ESP\nPOP EBP\nRET", 3)
        assert extra is not None
        cs, name, code, _mh = extra
        stale = minhash_pack(code_create_minhash(code + "\nNOP"))
        OrmSession.execute(
            self.session,
            text(
                "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
            ),
            {
                "checksum": cs,
                "names": json.dumps([name]),
                "code": code,
                "minhash": stale,
                "tags": "[]",
                "collection": None,
            },
        )
        self.session.commit()
        expected_all[cs] = minhash_pack(code_create_minhash(code))
        self.assertEqual(len(expected_all), 31)

        counting = _InlineCountingExecutor()
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _counting=counting, **k: _counting,
        ):
            result = db_reindex(self.session, ngram_size=3, batch_size=10, jobs=2)

        submitted = counting.submitted

        # 31 rows at batch_size=10 is 4 batches; each must be submitted
        # exactly once (every job of every batch runs exactly once).
        self.assertEqual(len(submitted), 4, "parallel path did not submit every batch once")
        self.assertEqual(result["num_reindexed"], 31)
        self.session.expire_all()
        stored = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        for checksum, blob in expected_all.items():
            self.assertEqual(
                stored[checksum],
                blob,
                f"fingerprint for {checksum} was not persisted by the parallel reindex",
            )

    def test_parallel_reindex_fewer_batches_than_jobs(self):
        """Banded output equals one-thread output when batches < jobs.

        ``db_reindex`` only parallelizes when ``num_snippets > batch_size``,
        so a 5-row corpus at ``batch_size=10, jobs=4`` has one batch for
        four workers: the banded form must still heal every seeded stale
        blob byte-for-byte, and a 3-row corpus at ``jobs=8`` must not
        drop or duplicate a row.  Stale blobs are seeded so an unwritten
        row (destination pre-filled with noise) shows.  Where a real
        process pool cannot spawn (a sandbox without POSIX semaphores),
        an in-process counting executor still exercises the banded
        submit/apply protocol and proves every batch is submitted
        exactly once — the assertion that catches a silent sequential
        fallback comparing the code with itself.
        """
        for num_rows, batch_size, jobs in ((5, 10, 4), (3, 2, 8), (31, 10, 4)):
            with self.subTest(num_rows=num_rows, batch_size=batch_size, jobs=jobs):
                # Fresh stale corpus per shape: re-seed by clearing rows.
                OrmSession.execute(self.session, text("DELETE FROM snippet"))
                self.session.commit()
                codes = [
                    f"PUSH EBP\nMOV EBP, ESP\nMOV EAX, {i}\nPOP EBP\nRET" for i in range(num_rows)
                ]
                prepared = [
                    p for p in (snippet_prepare(f"fn_{i}", c, 3) for i, c in enumerate(codes)) if p
                ]
                rows = [
                    {
                        "checksum": cs,
                        "names": json.dumps([name]),
                        "code": code,
                        "minhash": minhash_pack(code_create_minhash(code + "\nNOP")),
                        "tags": "[]",
                        "collection": None,
                    }
                    for cs, name, code, _mh in prepared
                ]
                OrmSession.execute(
                    self.session,
                    text(
                        "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                        "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
                    ),
                    rows,
                )
                self.session.commit()
                expected = {
                    cs: minhash_pack(code_create_minhash(code)) for cs, _, code, _ in prepared
                }

                inline = _InlineCountingExecutor()
                with patch(
                    "concurrent.futures.ProcessPoolExecutor",
                    lambda *a, _inline=inline, **k: _inline,
                ):
                    result = db_reindex(
                        self.session, ngram_size=3, batch_size=batch_size, jobs=jobs
                    )

                # Parallel only when num_snippets > batch_size; otherwise
                # the sequential path must still heal every row (and the
                # inline executor proves no batch was silently submitted
                # twice or dropped when the banded path did run). The
                # count is exact per shape -- ceil(num_rows/batch_size)
                # batches, each submitted once -- not >= 1: a banded
                # path that submitted one batch and healed the rest
                # sequentially would pass a >= 1 gate while the pool
                # path this test exists to cover did almost no work.
                self.assertEqual(result["num_reindexed"], num_rows)
                if num_rows > batch_size:
                    expected_batches = -(-num_rows // batch_size)
                    self.assertEqual(
                        len(inline.submitted),
                        expected_batches,
                        "banded path must submit every batch exactly once",
                    )
                else:
                    self.assertEqual(inline.submitted, [])
                self.session.expire_all()
                stored = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
                self.assertEqual(stored, expected)

    def test_parallel_reindex_applies_in_submission_order_despite_completion_order(self):
        """Bands apply in submission order, never worker-completion order.

        A reordering consumer (``as_completed``) still heals every stale
        blob -- each batch carries its own rows, so final bytes match --
        but ``progress`` then jumps by a later band's size first and
        lands short of ``total`` mid-run, and the side effects no longer
        follow the one-thread order a replay reproduces.  The counting
        executors above run compares nothing about that order: each
        future is already done at submit time, so completion order and
        submission order coincide inside them.  This executor instead
        defers ``fn`` until the test releases it in reverse submission
        order: every future is complete (out of order) when the apply
        loop drains the queue, so only a FIFO drain reports batches
        first-to-last.  ``batch_size=3`` over 35 stale rows makes 12
        batches (an 11-batch tail plus a 2-row short batch), so a
        completion-order apply permutes the progress steps non-trivially
        and a dropped short batch shows as a missing final step.
        """
        from concurrent.futures import Future
        from concurrent.futures import ProcessPoolExecutor as _RealExecutor

        expected_all = self._seed_stale_fingerprints()  # 30 stale rows
        # One compiled statement reused for every row: constructing the
        # SQL text inside the loop re-parsed the same literal per row.
        _insert_row = text(
            "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
            "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
        )
        for i in range(30, 35):
            extra = snippet_prepare(
                f"fn_{i}", f"PUSH EBP\nMOV EBP, ESP\nMOV EAX, {i}\nPOP EBP\nRET", 3
            )
            assert extra is not None
            cs, name, code, _mh = extra
            OrmSession.execute(
                self.session,
                _insert_row,
                {
                    "checksum": cs,
                    "names": json.dumps([name]),
                    "code": code,
                    "minhash": minhash_pack(code_create_minhash(code + "\nNOP")),
                    "tags": "[]",
                    "collection": None,
                },
            )
            expected_all[cs] = minhash_pack(code_create_minhash(code))
        self.session.commit()
        self.assertEqual(len(expected_all), 35)

        class _ReverseCompletionExecutor(_RealExecutor):
            """Defers each job; they complete newest-first on first wait.

            ``submit`` records the job and returns a pending future --
            the band is never run inline, so completion order is the
            test's to choose, not submission's.  The first ``result()``
            call (the apply loop waiting on the oldest band) completes
            every pending job in reverse submission order -- exactly
            the order a completion-order consumer would apply them in
            when workers finish newest-first.  ``shutdown`` completes
            any still-pending job the same way (the drain loop has
            already consumed the queue by then, so it is a no-op there).
            """

            # pylint: disable=arguments-differ,super-init-not-called,unused-argument
            def __init__(self, *args, **kwargs):
                self.jobs: list[tuple[Future, Callable, tuple, dict]] = []

            def submit(self, fn: Callable, *args, **kwargs):
                executor = self

                class _ReversedFuture(Future):
                    """Completes every queued band reversed, then waits."""

                    def result(self, timeout=None):
                        executor.complete_reversed()
                        return super().result(timeout)

                future = _ReversedFuture()
                self.jobs.append((future, fn, args, kwargs))
                return future

            def complete_reversed(self) -> None:
                for future, fn, args, kwargs in reversed(self.jobs):
                    if future.done():
                        continue
                    try:
                        future.set_result(fn(*args, **kwargs))
                    except BaseException as exc:
                        future.set_exception(exc)

            def shutdown(self, wait=True, **kwargs):
                self.complete_reversed()

            # pylint: enable=arguments-differ,super-init-not-called,unused-argument

        reversing = _ReverseCompletionExecutor()
        progress_calls: list[tuple[int, int]] = []

        def progress(done: int, total: int) -> None:
            progress_calls.append((done, total))

        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _reversing=reversing, **k: _reversing,
        ):
            result = db_reindex(
                self.session,
                ngram_size=3,
                batch_size=3,
                jobs=2,
                progress=progress,
            )

        # 35 rows at batch_size=3: 11 full batches plus a 2-row short
        # batch, each submitted exactly once, applied in submission
        # order -- so progress climbs in 3-row steps to the short final
        # batch, never by a later band's size first.
        self.assertEqual(len(reversing.jobs), 12, "banded path did not submit every batch once")
        self.assertEqual(result["num_reindexed"], 35)
        self.assertEqual(
            progress_calls,
            [(min(3 * step, 33), 35) for step in range(1, 12)] + [(35, 35)],
        )
        self.session.expire_all()
        stored = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        for checksum, blob in expected_all.items():
            self.assertEqual(
                stored[checksum],
                blob,
                f"fingerprint for {checksum} was not persisted by the parallel reindex",
            )


class TestWorkerCount(unittest.TestCase):
    """Worker-band counts stay within the CPUs this process may run on."""

    def test_available_cpu_count_fallback_chain(self):
        """Affinity-aware count falls through and never returns below 1.

        ``available_cpu_count`` is the cap every banded form sizes its
        pool from: ``os.process_cpu_count()`` (affinity-aware) first,
        then ``sched_getaffinity``, then ``os.cpu_count()``.  A pinned
        process must never be handed more bands than cores it may run
        on, and a 0/empty answer must never hand back a zero pool.
        """
        from resembl.core import adaptive_worker_count, available_cpu_count

        # A zero answer from the preferred source still floors at 1.
        with patch("resembl.core.os.process_cpu_count", return_value=0, create=True):
            self.assertEqual(available_cpu_count(), 1)

        # No process_cpu_count: the affinity mask is the next source,
        # ahead of the machine-wide cpu_count.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(available_cpu_count(), 3)

        # process_cpu_count() itself returns None when the count is
        # indeterminable (its documented 3.13+ answer): that must fall
        # through to the affinity mask, not floor to 1 band on a
        # many-core machine and not crash band sizing.
        with (
            patch("resembl.core.os.process_cpu_count", return_value=None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2, 3}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(available_cpu_count(), 4)

        # An indeterminable affinity mask (raises, or empty) must fall
        # through to cpu_count; a zero/None cpu_count still floors at 1
        # so no caller is handed a zero-sized pool.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch(
                "resembl.core.os.sched_getaffinity", side_effect=OSError("no affinity"), create=True
            ),
            patch("resembl.core.os.cpu_count", return_value=9),
        ):
            self.assertEqual(available_cpu_count(), 9)
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value=set(), create=True),
            patch("resembl.core.os.cpu_count", return_value=0),
        ):
            self.assertEqual(available_cpu_count(), 1)

        # The band count is capped by that count and floored at 1 even
        # for a zero-CPU caller.
        self.assertEqual(adaptive_worker_count(10_000, 3), 3)
        self.assertEqual(adaptive_worker_count(10_000, 0), 1)
        self.assertEqual(adaptive_worker_count(0, 8), 1)

    def test_adaptive_worker_count_threshold_and_unusable_inputs(self):
        """Bands earn a second worker only at the documented work size.

        ``adaptive_worker_count`` is the minimum-work threshold every
        pooled form (``db_reindex``, the import pool) sizes from: one
        worker per ~100 items, capped at the affinity CPU count. The
        cap asserts above cannot see a threshold fault: a divisor
        regressed to ``// 1000`` still caps 10_000 items at 3 CPUs,
        and a divisor of ``// 10`` still floors 0 items at 1 -- both
        pass while a 300-item job spawns a full pool it cannot repay
        (or stays single-process at 500 items). Pin the threshold
        itself: 99 items stay single-process, 100 earn the second
        band, each further 100 earns one more, and the CPU cap still
        binds above the threshold. A negative count on either side
        floors at 1 band rather than handing a pool a zero/negative
        size, and a non-integer or bool count -- unusable readings
        the docstring refuses -- decides single-process (1) as an
        ``int``, never a float band count a pool would reject with
        a bare type error instead of the documented fallback.
        """
        from resembl.core import adaptive_worker_count

        for num_items, cpu_count, want in (
            (99, 8, 1),
            (100, 8, 2),
            (199, 8, 2),
            (200, 8, 3),
            (250, 2, 2),
            (-1, 8, 1),
            (100, -1, 1),
        ):
            with self.subTest(num_items=num_items, cpu_count=cpu_count):
                got = adaptive_worker_count(num_items, cpu_count)
                self.assertEqual(got, want)
                self.assertIsInstance(got, int)
        # Wrong-type readings (float/bool on either side) decide a
        # single band as an int, per the docstring refusal -- a
        # float ``num_items // 100`` result would otherwise flow
        # into the pool size typing promises is an int.
        for num_items, cpu_count in ((250.9, 8), (250, 2.5), (True, 8), (250, True)):
            with self.subTest(num_items=num_items, cpu_count=cpu_count):
                # ty: ignore[invalid-argument-type]: wrong-type probes above
                got = adaptive_worker_count(num_items, cpu_count)  # type: ignore[arg-type]
                self.assertEqual(got, 1)
                self.assertIsInstance(got, int)


class TestExactMeanOracle(unittest.TestCase):
    """The vectorized mean oracle equals a scalar rational oracle.

    ``_exact_mean_jaccard`` now counts lanes with numpy
    (``frombuffer(...).reshape(n, num_perm)`` over joined payloads),
    mirroring the production ``db_calculate_average_similarity``.
    A reshape that transposed rows, or a payload slice that read
    from the wrong offset, would still produce a plausible mean
    while agreeing with the production code by sharing the same
    vectorized read. Pin the oracle itself against an independent
    interpreted-lane Fraction reference on non-dyadic perms with
    asymmetric lanes, so a shared-mode reshape fault shows.
    """

    def test_exact_mean_matches_scalar_rational_oracle(self) -> None:
        """Vectorized counts equal per-lane int counts, bit for bit."""
        import struct as _struct
        from fractions import Fraction

        from resembl.minhash import MinHash
        from resembl.scoring import minhash_pack

        for num_perm in (97, 100, 101, 128):
            with self.subTest(num_perm=num_perm):
                # Asymmetric lane patterns at edge values: a transposed
                # or offset reshape permutes counts across pairs.
                rows: list[list[int]] = [
                    [1] * num_perm,
                    [1] * (num_perm - 1) + [2],
                    [0] * num_perm,
                    list(range(num_perm)),
                ]
                blobs = []
                for row in rows:
                    mh = MinHash(num_perm=num_perm)
                    mh.hashvalues[:] = row
                    blobs.append(minhash_pack(mh))
                # Hoist the format (fixed for this num_perm) out of the
                # per-blob unpack: one ``Struct`` instead of recompiling
                # the same format per blob; same tuples.
                unpack = _struct.Struct(f">{num_perm}I").unpack
                lanes = [unpack(b[8:]) for b in blobs]
                n = len(blobs)
                total = sum(
                    sum(1 for a, b in zip(lanes[i], lanes[j], strict=True) if a == b)
                    for i in range(n)
                    for j in range(i + 1, n)
                )
                want = float(Fraction(total, num_perm * (n * (n - 1) // 2)))
                got = _exact_mean_jaccard(blobs)
                self.assertEqual(got, want)
                # Packed-float equality (sign of zero included): exact
                # contract, not a tolerance comparison.
                self.assertEqual(
                    _struct.pack(">d", got),
                    _struct.pack(">d", want),
                    f"oracle bits differ at num_perm={num_perm}",
                )


class TestHybridUpperBoundHoistedTerm(unittest.TestCase):
    """The hoisted-lev-term bound equals the scalar hybrid at lev=100.

    ``snippet_find_matches`` hoists ``100.0 * (1 - jaccard_weight)`` out of
    its scoring loop and passes it as ``_lev_term`` to
    ``_hybrid_upper_bound``. Regrouping its product as
    ``jaccard * (100.0 * weight)`` instead of the scalar
    ``jaccard * 100 * weight`` order would move bits.
    The bound only prunes, so a one-ulp regroup that raised it could admit
    an extra candidate and one that lowered it could drop a true match at
    the threshold. Pin every lane (grid plus deterministic random draws,
    signed zero included) bit-for-bit against the scalar reference.
    """

    def test_hoisted_term_matches_scalar_hybrid_bits(self) -> None:
        """Hoisted-term bound is bit-identical to ``score_hybrid(., 100, .)``."""
        from resembl.core import _hybrid_upper_bound
        from resembl.scoring import score_hybrid

        weights = (0.0, -0.0, 0.00011, 0.1, 0.4, 1 / 3, 0.9, 1.0, 5e-324)
        jaccards = (0.0, -0.0, 0.1, 1 / 3, 0.5, 0.9, 0.999999, 1.0)
        lanes: list[tuple[float, float]] = [
            (jaccard, weight) for weight in weights for jaccard in jaccards
        ]
        rng = random.Random(1)
        lanes.extend((rng.random(), rng.random()) for _ in range(2000))
        # One ``Struct`` for the whole lane loop instead of recompiling
        # ``">d"`` and re-packing through the module function per lane:
        # same bytes, same bit verdict.
        pack_double = struct.Struct(">d").pack
        for jaccard, weight in lanes:
            with self.subTest(jaccard=jaccard, weight=weight):
                hoisted = _hybrid_upper_bound(jaccard, weight, 100.0 * (1 - weight))
                scalar = score_hybrid(jaccard, 100.0, weight)
                self.assertEqual(
                    pack_double(hoisted),
                    pack_double(scalar),
                    f"hoisted bound bits differ at jaccard={jaccard!r} weight={weight!r}",
                )


class TestSnippetAddBatch(BaseScalingTest):
    """Bulk import semantics."""

    def _prepare(self, name, code):
        return snippet_prepare(name, code, 3)

    def test_adds_new_and_counts(self):
        items = [
            self._prepare("a", "MOV EAX, 1"),
            self._prepare("b", "MOV EBX, 2"),
            self._prepare("c", ""),  # skipped by prepare (empty)
        ]
        prepared = [i for i in items if i is not None]
        result = snippet_add_batch(self.session, prepared)
        self.assertEqual(result["added"], 2)
        self.assertEqual(result["aliased"], 0)
        self.assertEqual(result["skipped"], 0)
        # COUNT(*) in the database, not a full materialized scan.
        self.assertEqual(self.session.exec(select(func.count()).select_from(Snippet)).one(), 2)

    def test_intra_batch_dedupe_merges_names(self):
        code = "PUSH EBP; MOV EBP, ESP; POP EBP; RET"
        items = [
            self._prepare("first", code),
            self._prepare("second", code),
        ]
        result = snippet_add_batch(self.session, items)
        self.assertEqual(result["added"], 1)
        row = require_value(self.session.exec(select(Snippet)).first())
        self.assertIn("first", row.name_list)
        self.assertIn("second", row.name_list)

    def test_cross_batch_alias_merge(self):
        code = "MOV ECX, 3"
        snippet_add(self.session, "orig", code)
        items = [self._prepare("new_alias", code)]
        result = snippet_add_batch(self.session, items)
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["aliased"], 1)
        row = require_value(self.session.exec(select(Snippet)).first())
        self.assertIn("orig", row.name_list)
        self.assertIn("new_alias", row.name_list)

    def test_reimport_batches_existing_lookups(self):
        """Re-importing known content must not issue one SELECT per snippet.

        The alias path used to call ``session.get`` once per existing
        checksum (an N+1 that dominates incremental re-imports of mostly
        known content).  Existing rows are now fetched in one pass of
        chunked IN queries; assert the SELECT count stays bounded.
        """
        # Seed 120 snippets.
        seed = [
            snippet_prepare(f"s{i}", f"PUSH EBP\nMOV EAX, {i}\nPOP EBP\nRET", 3) for i in range(120)
        ]
        snippet_add_batch(self.session, [i for i in seed if i])

        # Re-import all 120 codes with fresh names (forces alias merges)
        # plus 10 brand-new snippets.
        extra = [
            snippet_prepare(f"t{i}", f"PUSH ECX\nMOV EBX, {i}\nPOP ECX\nRET", 3) for i in range(10)
        ]
        renamed = [
            snippet_prepare(f"s{i}_v2", f"PUSH EBP\nMOV EAX, {i}\nPOP EBP\nRET", 3)
            for i in range(120)
        ]
        with counting_selects(ENGINE) as counts:
            result = snippet_add_batch(self.session, [i for i in renamed + extra if i])

        self.assertEqual(result["added"], 10)
        self.assertEqual(result["aliased"], 120)
        # The 120 existing lookups happen in ~1 chunked IN query, not 120.
        # (+1: the single row-count that the stamp reconciliation needs to
        # decide whether this batch owns the whole fingerprint population.)
        # Exact pin, not a bound: any count in (actual, 6] passes a plain
        # upper bound while proving less work ran than the chunked path
        # does (a dropped chunk, a skipped stamp select), and any count
        # below the pin fails as surely as a dead listener at 0, so one
        # equality proves the counter fired AND the batch did the full
        # chunked work. Measured 4 on this tree (1 chunked IN + stamp /
        # index selects); a legitimate extra select moves this pin on
        # purpose, with its reason, instead of sliding inside a bound.
        self.assertEqual(
            counts["select"],
            4,
            "SELECT count drifted from the chunked path (4); "
            "a bound would pass fewer-selects work and a dead listener alike",
        )

    def test_large_batch_chunked_in(self):
        """> 500 unique checksums exercises chunked IN queries.

        The dedup read must stay chunked: 600 fresh rows take one
        chunked ``IN`` select (plus the stamp/index selects), not one
        SELECT per row. A row-count-only assertion passes even if the
        chunked fetch regresses to per-row lookups, so count SELECTs
        the way :meth:`test_reimport_batches_existing_lookups` does --
        bounded above, and bounded below so a dead listener (never
        firing) fails instead of satisfying the upper bound vacuously.
        """
        items = [self._prepare(f"fn_{i}", f"MOV EAX, {i}; ADD EBX, {i % 7}") for i in range(600)]
        with counting_selects(ENGINE) as counts:
            result = snippet_add_batch(self.session, [i for i in items if i])

        self.assertEqual(result["added"], 600)
        self.assertEqual(self.session.exec(select(func.count()).select_from(Snippet)).one(), 600)
        # Exact pin (measured 4: 1 chunked IN over the >500 chunk boundary
        # plus stamp/index selects), not a bound: a count above 4 up to a
        # bound passes partial chunk regressions, and a count below it
        # passes a dead listener or a skipped dedup read. Equality is the
        # only verdict that proves both the counter fired and the full
        # chunked work ran; an N+1 regression (600) fails it by far.
        self.assertEqual(
            counts["select"],
            4,
            "600-row SELECT count drifted from the chunked path (4); "
            "600 means per-row N+1, 0 means the counter never fired",
        )

    def test_batch_invalidates_cache(self):
        from pathlib import Path

        from resembl.cache import lsh_cache_path_get

        items = [self._prepare("a", "MOV EAX, 1")]
        snippet_add_batch(self.session, items)
        # Saving a cache then re-adding must invalidate it.
        snippet_add(self.session, "b", "MOV EBX, 2")
        self.assertFalse(Path(lsh_cache_path_get(0.5)).exists())


class TestCacheFormat(BaseScalingTest):
    """Database-backed index + legacy cache-file rejection."""

    def test_sqlite_index_roundtrip(self):
        """Build + save + load round-trips through the DB-backed index."""
        self.assertIsNotNone(lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS))
        lsh_cache_save(self.session, 0.5)
        loaded = lsh_cache_load(self.session, 0.5)
        assert loaded is not None
        # Empty database → query returns no candidates.
        self.assertEqual(loaded.query(code_create_minhash("nop")), [])

    def test_legacy_pickle_cache_not_loaded(self):
        """A legacy pickle cache file is ignored, never unpickled.

        Unpickling a cache file is arbitrary code execution; anyone who can
        plant a file under the cache dir must not gain code execution when
        ``find`` runs.  The loader consults only the database-backed index,
        so a planted file yields ``None`` (the caller rebuilds) and the
        stale file is removed by the next save.
        """
        import pickle as _pickle
        from pathlib import Path

        class _Canary:
            def __reduce__(self):  # detonates only if the blob is unpickled
                return _unpickle_canary, ()

        cache_path = Path(os.environ["RESEMBL_CACHE_DIR"]) / "lsh_0.50.pkl"
        with open(cache_path, "wb") as f:
            _pickle.dump(_Canary(), f)
        marker = Path(os.environ["RESEMBL_CACHE_DIR"]) / "db_checksum.txt"
        with open(marker, "w", encoding="utf-8") as f:
            f.write("legacy-checksum")

        # Not loaded — no execution, no object returned.
        self.assertIsNone(lsh_cache_load(self.session, 0.5))

    def test_corrupted_new_format_ignored(self):
        """A corrupted cache file is ignored instead of raising."""
        from pathlib import Path

        cache_path = Path(os.environ["RESEMBL_CACHE_DIR"]) / "lsh_0.50.pkl"
        with open(cache_path, "wb") as f:
            f.write(b"RESEMBL-CACHE-V2" + b"not-zlib-data")
        marker = Path(os.environ["RESEMBL_CACHE_DIR"]) / "db_checksum.txt"
        with open(marker, "w", encoding="utf-8") as f:
            f.write("legacy-checksum")
        self.assertIsNone(lsh_cache_load(self.session, 0.5))

    def test_threshold_change_rebuilds(self):
        """A different threshold than the built index triggers a rebuild."""
        self.assertIsNotNone(lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS))
        lsh_cache_save(self.session, 0.5)
        # Different params → no valid index → load returns None.
        self.assertIsNone(lsh_cache_load(self.session, 0.8, NUM_PERMUTATIONS))


class TestFindScaling(BaseScalingTest):
    """Find with many LSH candidates (chunked IN fetch)."""

    def test_many_candidates_fetched(self):
        # 600 snippets that normalize identically (unique raw text, identical
        # MinHash) land in the same LSH bucket -> 600 candidates.
        items = [
            require_value(
                snippet_prepare(
                    f"fn_{i}",
                    f"; comment {i}\npush ebx\nmov eax, dword [esp+0x{i:X}]\npop ebx\nret",
                    3,
                )
            )
            for i in range(600)
        ]
        snippet_add_batch(self.session, items)

        num_candidates, matches = snippet_find_matches(
            self.session,
            "; query\npush ebx\nmov eax, dword [esp+0x1A]\npop ebx\nret",
            top_n=5,
        )
        self.assertEqual(num_candidates, 600)
        self.assertEqual(len(matches), 5)
        for _, score in matches:
            self.assertGreater(score, 90.0)

    def test_find_survives_corrupt_candidate(self):
        """A corrupt stored blob among the candidates is skipped, never deserialized."""
        items = [snippet_prepare(f"c{i}", f"MOV EAX, {i}; ADD EBX, {i}; RET", 3) for i in range(4)]
        snippet_add_batch(self.session, [i for i in items if i])
        snippet_find_matches(self.session, "MOV EAX, 1; ADD EBX, 1; RET", top_n=1)
        # Corrupt one stored fingerprint AFTER the build so its bucket rows
        # still route it into the candidate set.  The last row keeps the
        # reindex-probe blob (first row) healthy, so no auto-reindex heals it
        # before scoring.
        # Last row by rowid (insertion order): the identity map has not
        # yet loaded these rows, so this is also last in the probe's
        # unordered limit(1) read -- the corrupt blob must not be sampled
        # by the fingerprint probe (it keeps the first row healthy).
        # ``rowid DESC LIMIT 1`` instead of ``select(...).all()[-1]``:
        # the unbounded fetch materialized every row (code + minhash
        # bodies) to keep one.
        victim = require_value(
            self.session.exec(select(Snippet).order_by(text("rowid DESC")).limit(1)).first()
        )
        checksum = victim.checksum
        victim.minhash = b"garbage"
        self.session.add(victim)
        self.session.commit()

        num, matches = snippet_find_matches(self.session, "MOV EAX, 1; ADD EBX, 1; RET", top_n=4)
        # Exactly the three healthy candidates survive; the corrupt row
        # is excluded, not scored as a partial or zero match.
        self.assertEqual(num, 4)
        self.assertEqual(len(matches), 3)
        self.assertNotIn(checksum, [s.checksum for s, _score in matches])

    def test_exact_score_tie_keeps_earliest_candidate(self):
        """An exact hybrid-score tie must resolve like a stable sort.

        Six snippets whose normalized token streams are identical (label
        text survives normalization) produce byte-identical fingerprints
        and, against the equally-shaped query, identical Jaccard values and
        Levenshtein ratios, so all six hybrid scores tie exactly.  With
        top_n >= candidate count nothing is ever evicted, so that ranking
        reveals the candidate processing order; every truncated top_n must
        then agree with its prefix.  (The pre-fix heap evicted the
        earliest tied candidate instead of the latest, so top_n=1 returned
        the *last* candidate.)
        """
        labels = ["aaa", "bbb", "ccc", "ddd", "eee", "fff"]
        items = [snippet_prepare(lbl, f"{lbl}:\n    ret", 3) for lbl in labels]
        snippet_add_batch(self.session, [i for i in items if i])
        query = "ggg:\n    ret"

        # len(labels) is fixed for this block; one verbatim copy feeds
        # the find, the length pin, and the top_n range alike.
        n_labels = len(labels)
        _, full = snippet_find_matches(self.session, query, top_n=n_labels)
        self.assertEqual(len(full), n_labels)
        expected_order = [s.checksum for s, _ in full]

        for top_n in range(1, n_labels + 1):
            _, matches = snippet_find_matches(self.session, query, top_n=top_n)
            self.assertEqual(
                [s.checksum for s, _ in matches],
                expected_order[:top_n],
                f"top_n={top_n} must be the stable prefix of the full ranking",
            )


class TestIncrementalIndexSync(BaseScalingTest):
    """Add/delete must keep the DB-backed index complete (no full rebuild)."""

    def _add_batch(self, n: int, prefix: str):
        items = [
            snippet_prepare(f"{prefix}_{i}", f"MOV EAX, {i}; ADD EBX, {i % 7}", 3) for i in range(n)
        ]
        return snippet_add_batch(self.session, [i for i in items if i])

    def test_export_handles_name_collisions_and_empty_names(self):
        """Export must not overwrite files for duplicate names, and must not
        crash when a snippet has no names (batch add with empty name)."""
        import tempfile as _tempfile

        from resembl.core import snippet_export

        # Two snippets sharing a primary name + one with an empty name list.
        items = [
            snippet_prepare("dup", "PUSH EBP\nPOP EBP", 3),
            snippet_prepare("dup", "PUSH EBX\nPOP EBX", 3),
            snippet_prepare("", "XOR EAX, EAX", 3),  # empty name -> "[]" names
        ]
        snippet_add_batch(self.session, [i for i in items if i])

        with _tempfile.TemporaryDirectory() as tmp:
            result = snippet_export(self.session, tmp)
            self.assertEqual(result["num_exported"], 3)
            files = sorted(f for f in os.listdir(tmp) if f.endswith(".asm"))
            self.assertEqual(len(files), 3)  # no overwrite
            # The collision got a checksum-suffixed name.
            self.assertTrue(any("dup-" in f for f in files))
            self.assertTrue(any(f.startswith("snippet_") for f in files))
            # Pin which code landed in which file: filename shapes alone
            # pass if the two colliding snippets' contents are swapped
            # (or both written from the first duplicate).
            contents = {f: open(os.path.join(tmp, f), encoding="utf-8").read() for f in files}
            self.assertEqual(
                sorted(contents.values()),
                ["PUSH EBP\nPOP EBP", "PUSH EBX\nPOP EBX", "XOR EAX, EAX"],
            )
            dup_contents = sorted(c for f, c in contents.items() if f.startswith("dup"))
            self.assertEqual(dup_contents, ["PUSH EBP\nPOP EBP", "PUSH EBX\nPOP EBX"])
            snippet_contents = [c for f, c in contents.items() if f.startswith("snippet_")]
            self.assertEqual(snippet_contents, ["XOR EAX, EAX"])

    def test_add_after_build_is_findable(self):
        self._add_batch(50, "pre")
        # Build the index (cold find).
        snippet_find_matches(self.session, "MOV EAX, 1", top_n=1)
        # Add a new snippet — the index must include it without a rebuild.
        snippet_add(self.session, "post", "XOR EAX, EAX; RET")
        _, matches = snippet_find_matches(self.session, "XOR EAX, EAX; RET", top_n=1)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0][0].name_list, ["post"])

    def test_delete_after_build_is_gone(self):
        self._add_batch(50, "pre")
        snippet_find_matches(self.session, "MOV EAX, 1", top_n=1)
        # pick any snippet by its checksum
        row = require_value(self.session.exec(select(Snippet)).first())
        checksum = row.checksum
        snippet_delete(self.session, checksum)
        # Query with its code — it must not come back.
        _, matches = snippet_find_matches(self.session, row.code, top_n=10)
        self.assertNotIn(checksum, [m[0].checksum for m in matches])

    def test_batch_add_after_build_is_findable(self):
        """A batch of NEW snippets after a build must be findable without a rebuild."""
        self._add_batch(50, "pre")
        snippet_find_matches(self.session, "MOV EAX, 1", top_n=1)
        # Distinct code (not name-only variants of the pre_* rows), so this
        # batch inserts new rows and exercises the incremental
        # ``lsh_index_add_batch`` sync instead of alias merging.  Each
        # snippet's length is unique because immediates and registers
        # normalize away — only structure distinguishes fingerprints.
        items = [
            snippet_prepare(f"post_{i}", "\n".join(["NOP"] * (i + 1)) + "\nRET", 3)
            for i in range(50)
        ]
        result = snippet_add_batch(self.session, [i for i in items if i])
        self.assertEqual(result["added"], 50)
        _, matches = snippet_find_matches(self.session, "\n".join(["NOP"] * 43) + "\nRET", top_n=1)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0][0].name_list, ["post_42"])

    def test_add_during_index_build_is_indexed(self):
        """A snippet added while a rebuild scans must land in that index.

        The rebuild clears ``lsh_meta`` and streams existing rows, then
        stamps the index complete.  An add committing mid-scan saw no built
        index to join (``lsh_index_add`` returned ``None``), so the stamp
        published a complete index missing the new snippet forever: later
        finds take the index fast path and never rebuild.  The add must
        wait for the rebuild lock and then join the finished index.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = create_engine(f"sqlite:///{tmpdir}/race.db")
            try:
                SQLModel.metadata.create_all(engine)
                with Session(engine) as session:
                    for i in range(3):
                        snippet_add(session, f"s{i}", f"mov eax, {i}\nret\n")

                paused = threading.Event()
                resume = threading.Event()
                build_errors: list[BaseException] = []

                def progress(done: int, total: int) -> None:  # pylint: disable=unused-argument
                    if not paused.is_set():
                        paused.set()
                        wait_with_budget(resume, 60, "index build was never resumed")

                def build() -> None:
                    try:
                        with Session(engine) as session:
                            built = lsh_index_build(
                                session, 0.5, NUM_PERMUTATIONS, progress=progress
                            )
                            if built is None:
                                raise AssertionError("index build returned None")
                    except BaseException as exc:  # surfaced in the main thread
                        build_errors.append(exc)

                builder = threading.Thread(target=build)
                builder.start()
                try:
                    wait_with_budget(paused, 60, "index build never reached its scan")
                except BaseException:
                    # Never orphan the parked builder: releasing it here
                    # lets it finish (or fail into build_errors) before
                    # the failure propagates and the temp DB is removed.
                    resume.set()
                    builder.join(timeout=60)
                    raise

                added = threading.Event()
                add_errors: list[BaseException] = []

                def add_late() -> None:
                    # Unguarded, an exception here (e.g. SQLite locked past
                    # its busy timeout while the rebuild holds the fence)
                    # dies in this thread: ``added`` stays unset, so the
                    # mid-scan assertion below passes for the wrong reason
                    # and the failure surfaces later as a missing-row
                    # mismatch with the real error only on stderr.  Capture
                    # it like the builder's, and set ``added`` either way so
                    # the join below cannot hang on a dead adder.
                    try:
                        with Session(engine) as session:
                            snippet_add(session, "late", "mov ecx, 99\nret\n")
                    except BaseException as exc:  # surfaced in the main thread
                        add_errors.append(exc)
                    finally:
                        added.set()

                # Probe the rebuild lock this build holds, so the mid-scan
                # verdict proves the adder reached the fence it must wait
                # on. ``adder.join(timeout=2)`` + ``assertFalse(added)``
                # passed vacuously when the adder never arrived (starved,
                # stuck pre-lock, or a busy-timeout longer than the join):
                # expiry was read as "blocked on the lock" with no arrival
                # proof, then resume let it commit and the final checks
                # still passed. Requiring arrival first makes the planted
                # fault (add skips the fence) fail here, not pass on time.
                import resembl.lsh

                with Session(engine) as session:
                    db_bind = session.get_bind()
                    db_key: object = db_bind
                    if db_bind.dialect.name == "sqlite":
                        db_key = ("sqlite", None)
                        for _seq, db_name, db_file in (
                            session.connection().exec_driver_sql("PRAGMA database_list").all()
                        ):
                            if db_name == "main" and db_file:
                                db_key = os.path.realpath(db_file)
                                break
                probe = ReachedLock(resembl.lsh._BUILD_LOCKS[db_key])
                with patch.dict(resembl.lsh._BUILD_LOCKS, {db_key: probe}):
                    adder = threading.Thread(target=add_late)
                    adder.start()
                    try:
                        probe.require_reached(timeout=60)
                        self.assertFalse(
                            added.is_set(),
                            "add committed while the rebuild was mid-scan",
                        )
                    finally:
                        # Release the parked builder on every path: an
                        # assertion failure above must not orphan it on
                        # ``resume`` (60s wait, then a write into the
                        # already-deleted temp DB) or leave the adder
                        # queued behind the build lock. Joining here
                        # re-raises nothing; the original failure stands.
                        resume.set()
                        builder.join(timeout=60)
                        adder.join(timeout=60)
                self.assertFalse(builder.is_alive(), "index build did not finish")
                self.assertFalse(adder.is_alive(), "concurrent add did not finish")
                self.assertEqual(build_errors, [])
                self.assertEqual(add_errors, [])

                with Session(engine) as session:
                    self.assertIsNotNone(lsh_meta_get(session))
                    # Only checksum+names come back: a full-row scan would
                    # pull every row's code column through the ORM to find
                    # the one "late" row.
                    late_checksums = [
                        cs
                        for cs, names in session.exec(select(Snippet.checksum, Snippet.names)).all()
                        if "late" in json.loads(names)
                    ]
                    self.assertEqual(len(late_checksums), 1)
                    bucket_rows = OrmSession.execute(
                        session,
                        text("SELECT COUNT(*) FROM lsh_bucket WHERE checksum = :c"),
                        {"c": late_checksums[0]},
                    ).scalar()
                    self.assertGreater(require_value(bucket_rows), 0)
            finally:
                engine.dispose()

    def test_threshold_mismatch_rebuilds(self):
        """Changing the threshold invalidates the built index (rebuild)."""
        self._add_batch(20, "pre")
        snippet_find_matches(self.session, "MOV EAX, 1", top_n=1)
        self.assertEqual(lsh_meta_get(self.session), (0.5, NUM_PERMUTATIONS))
        # Find with a different threshold rebuilds the index at the new
        # threshold and still returns a match.
        _n, matches = snippet_find_matches(self.session, "MOV EAX, 1", top_n=1, threshold=0.8)
        self.assertEqual(lsh_meta_get(self.session), (0.8, NUM_PERMUTATIONS))
        self.assertEqual(len(matches), 1)

    def test_reindex_clears_built_index_upfront(self):
        """Reindex must drop any built index before rewriting fingerprints.

        A crash mid-reindex can then never leave a stale index behind; the
        next find simply rebuilds from whatever fingerprints are stored.
        """
        from resembl.lsh import lsh_meta_get

        self._add_batch(30, "r")
        lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        self.assertIsNotNone(lsh_meta_get(self.session))
        db_reindex(self.session, jobs=1, batch_size=10)
        self.assertIsNone(lsh_meta_get(self.session))
        # And a find afterwards still works (rebuilds lazily): the stored
        # snippets share one normalized token stream, so every one of them
        # is admitted as a candidate again.
        num_candidates, matches = snippet_find_matches(self.session, "MOV EAX, 5", top_n=3)
        self.assertEqual(num_candidates, 30)
        # All 30 share one normalized stream, so the lazily rebuilt index
        # admits every one and top_n bounds the list -- exactly 3, not a
        # bare >= 1 a half-rebuilt index (1-2 candidates scored) passes.
        self.assertEqual(len(matches), 3)

    def test_reindex_reports_progress(self):
        """db_reindex invokes the progress callback with (done, total)."""
        self._add_batch(30, "q")
        calls: list[tuple[int, int]] = []
        db_reindex(
            self.session,
            jobs=1,
            batch_size=10,
            progress=lambda done, total: calls.append((done, total)),
        )
        self.assertTrue(calls)
        self.assertEqual(calls[-1], (30, 30))
        # Every call names the same total and advances: a progress that
        # repeats, regresses, or flips total mid-run still satisfies the
        # bounds above but breaks the CLI bar callers drive from it.
        self.assertTrue(all(total == 30 for _, total in calls), calls)
        self.assertTrue(all(a < b for (a, _), (b, _) in itertools.pairwise(calls)), calls)


class TestResemblLSH(BaseScalingTest):
    """Direct ResemblLSH API coverage (chunking, MinHash args, errors)."""

    def test_constructor_rejects_bad_params(self):
        from resembl.lsh import ResemblLSH

        with self.assertRaises(ValueError):
            ResemblLSH(self.session, 1.5, 128)
        with self.assertRaises(ValueError):
            ResemblLSH(self.session, 0.5, 1)

    def test_constructor_rejects_threshold_leaving_one_band(self):
        """A threshold whose banding yields b=1 is refused, not silently built.

        An index with a single band admits every candidate (no false-positive
        filter at all); the guard is what the CLI's ``too high`` rejection
        surfaces.  0.985 bands to exactly (1, 110) at 128 permutations.
        """
        from resembl.lsh import ResemblLSH

        with self.assertRaises(ValueError):
            ResemblLSH(self.session, 0.985, 128)

    def test_banding_params_are_cached(self):
        """The banding search must run once per (threshold, perms).

        ``optimal_param`` is a numerical integration; recomputing it on
        every ResemblLSH construction once dominated query time (a
        build-host figure of ~13 ms / ~88% was recorded with no base
        or noise floor, so it decides nothing). The gate below is a
        call count, not a timing: the second construction recomputes
        nothing.
        """
        from unittest.mock import patch

        from resembl.lsh import ResemblLSH, banding_params
        from resembl.minhash import optimal_param as _real_optimal_param

        banding_params.cache_clear()  # deterministic: cache may be warm from other tests
        # The lazy import resolves the name from resembl.minhash at call time,
        # so patch there.
        with patch("resembl.minhash.optimal_param", side_effect=_real_optimal_param) as mock:
            r1 = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
            r2 = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
            self.assertEqual((r1.b, r1.r), (r2.b, r2.r))
            self.assertEqual(mock.call_count, 1)  # second construction is a cache hit
        # Different parameters compute a different banding.
        b3, r3 = banding_params(0.8, NUM_PERMUTATIONS)
        self.assertNotEqual((b3, r3), (r1.b, r1.r))

    def test_insert_query_with_minhash_object(self):
        from resembl.lsh import ResemblLSH

        lsh = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
        m = code_create_minhash("MOV EAX, 1; RET")
        lsh.insert("k1", m)  # MinHash object, not packed bytes
        self.assertEqual(lsh.query(m), ["k1"])

    def test_query_returns_candidates_in_checksum_order(self):
        """Candidates come back sorted, so a replay ranks ties identically.

        The set of candidates is collected as a ``set`` of checksums, whose
        iteration order follows string hashing and therefore changes with
        ``PYTHONHASHSEED``.  Every equal-score match downstream is ordered by
        candidate position, so an unsorted candidate list made the same
        database return a different top-n from one run to the next.
        """
        from resembl.lsh import ResemblLSH

        lsh = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
        m = code_create_minhash("MOV EAX, 1; RET")
        packed = minhash_pack(m)
        for key in ("k3", "k1", "k2", "k0"):
            lsh.insert(key, packed)
        self.session.commit()
        self.assertEqual(lsh.query(m), ["k0", "k1", "k2", "k3"])

    def test_insert_batch_crosses_chunk_boundary(self):
        """>400 snippets produce >10k rows, exercising multi-chunk inserts."""
        from resembl.lsh import ResemblLSH

        lsh = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
        items = [
            (f"k{i}", minhash_pack(code_create_minhash(f"MOV EAX, {i}; RET"))) for i in range(450)
        ]
        inserted = lsh.insert_batch(items)
        self.assertEqual(inserted, 450 * 25)
        m = code_create_minhash("MOV EAX, 42; RET")
        self.assertIn("k42", lsh.query(m))

    def test_query_handles_more_than_sqlite_compound_select_limit(self):
        """A valid large index must remain queryable on SQLite."""
        from resembl.lsh import ResemblLSH
        from resembl.scoring import minhash_new

        lsh = ResemblLSH(self.session, 0.1, 4096)
        self.assertGreater(lsh.b, 500)
        fingerprint = minhash_new(4096)
        lsh.insert("match", fingerprint)
        packed = minhash_pack(fingerprint)
        # Zero the first 800 bands: enough differing bands to exceed the
        # compound-select limit, few enough that the rest still match.
        # The byte offset must stay inside the packed blob: at a larger
        # banding ``r`` the slice ``packed[changed:]`` would silently
        # truncate the query to a short blob instead of naming the
        # offset overflow here.
        self.assertLess(800, lsh.b)
        changed = 8 + 800 * lsh.r * 4
        self.assertLessEqual(changed, len(packed))
        query = packed[:8] + bytes(changed - 8) + packed[changed:]
        self.assertEqual(len(query), len(packed))
        self.assertEqual(lsh.query(query), ["match"])

    def test_remove(self):
        from resembl.lsh import ResemblLSH

        lsh = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
        m = code_create_minhash("MOV EAX, 1; RET")
        lsh.insert("k1", minhash_pack(m))
        lsh.insert("k2", minhash_pack(code_create_minhash("XOR EBX, EBX")))
        self.assertIn("k1", lsh.query(m))
        lsh.remove("k1")
        self.session.commit()
        self.assertNotIn("k1", lsh.query(m))
        self.assertEqual(len(lsh.query(m)), 0)

    def test_insert_skips_foreign_format_blob(self):
        """An incremental insert of an incompatible blob warns, never raises.

        ``add``/``import``/``merge`` sync the built index *after* their
        snippet rows are committed.  A fingerprint written at a different
        permutation count than the index (a config flip between writes, or
        a merge source at another count) must be skipped with a warning —
        the same tolerance as a full index build — instead of crashing the
        write path that already succeeded.
        """
        from resembl.lsh import ResemblLSH
        from resembl.scoring import minhash_new

        lsh_index_build(self.session, 0.5, 64)  # index banded at 64 permutations
        lsh = ResemblLSH(self.session, 0.5, 64)
        foreign = minhash_pack(minhash_new(128))
        good = minhash_pack(code_create_minhash("MOV EAX, 1; RET", num_perm=64))
        with self.assertLogs("resembl.lsh", level="WARNING"):
            lsh.insert("foreign", foreign)  # must not raise
        # Nothing was indexed for the skipped key; a usable blob still is.
        from resembl.models import LSHBucket

        stored = set(self.session.exec(select(LSHBucket.checksum).distinct()).all())
        self.assertEqual(stored, set())
        lsh.insert("good", good)
        self.assertIn("good", lsh.query(good))

    def test_insert_batch_skips_foreign_format_items(self):
        """Batch inserts skip unusable items and count only usable rows."""
        from resembl.lsh import ResemblLSH, banding_params
        from resembl.models import LSHBucket
        from resembl.scoring import minhash_new

        lsh = ResemblLSH(self.session, 0.5, 64)
        b, _r = banding_params(0.5, 64)
        good = minhash_pack(code_create_minhash("MOV EAX, 1; RET", num_perm=64))
        foreign = minhash_pack(minhash_new(128))  # different permutation count
        corrupt = b"RMLH" + b"\x00" * 4  # implausible perm count in the header
        # A MinHash object whose count the packed format cannot hold is
        # unusable too: it must skip like the other unbandable items.
        from resembl.minhash import MinHash

        with self.assertLogs("resembl.lsh", level="WARNING"):
            inserted = lsh.insert_batch(
                [("good", good), ("f", foreign), ("c", corrupt), ("d", MinHash(num_perm=1, seed=1))]
            )
        self.assertEqual(inserted, b)  # exactly one item's worth of bands
        stored = set(self.session.exec(select(LSHBucket.checksum).distinct()).all())
        self.assertEqual(stored, {"good"})

    def test_constructor_rejects_bucket_key_overflow(self):
        """Bandings wider than the bucket column are refused up front.

        threshold 0.95 at 4096 permutations bands to (47, 87): hex keys of
        696 characters against the 640-character ``lsh_bucket.bucket``
        column.  SQLite would silently store out-of-spec keys and
        PostgreSQL/MySQL would fail mid-build; rejecting at construction
        makes every backend fail identically before any row is written.
        """
        from resembl.lsh import ResemblLSH, banding_params
        from resembl.models import LSH_BUCKET_KEY_MAX

        b, r = banding_params(0.95, 4096)
        # Exact (47, 87), not >=2: the premise is that this banding passes
        # every other gate and fails only on key width; a different b/r
        # could be refused for r<2 or b<2 instead and still pass >=2.
        self.assertEqual((b, r), (47, 87))
        self.assertGreater(8 * r, LSH_BUCKET_KEY_MAX)
        with self.assertRaisesRegex(ValueError, "bucket key|column limit"):
            ResemblLSH(self.session, 0.95, 4096)
        # The default configuration stays comfortably inside the bound.
        lsh = ResemblLSH(self.session, 0.5, NUM_PERMUTATIONS)
        self.assertLessEqual(8 * lsh.r, LSH_BUCKET_KEY_MAX)


class TestIndexBuild(BaseScalingTest):
    """The optimized cold-build path (projected reads, chunked commits)."""

    def _add(self, n: int, prefix: str):
        prepared = [
            snippet_prepare(f"{prefix}_{i}", f"MOV EAX, {i}; ADD EBX, {i}; RET", 3)
            for i in range(n)
        ]
        items = [item for item in prepared if item is not None]
        snippet_add_batch(self.session, items)

    def test_iter_minhash_batches_projects_only_needed_columns(self):
        """The projected iterator yields (checksum, packed) pairs in keyset order."""
        self._add(5, "p")
        pairs = [
            pair
            for batch in Snippet.iter_minhash_batches(self.session, batch_size=2)
            for pair in batch
        ]
        self.assertEqual(len(pairs), 5)
        for checksum, minhash in pairs:
            self.assertIsInstance(checksum, str)
            self.assertTrue(minhash.startswith(b"RMLH"))
        self.assertEqual([c for c, _ in pairs], sorted(c for c, _ in pairs))

    def test_build_writes_all_bands_and_restores_checksum_index(self):
        """Every band is indexed and the checksum index is recreated."""
        self._add(30, "g")
        lsh = lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        self.assertIsNotNone(lsh)
        rows = OrmSession.execute(self.session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0]
        self.assertEqual(rows, 30 * 25)  # b=25 bands @ threshold 0.5
        index = OrmSession.execute(
            self.session,
            text(
                "SELECT name FROM sqlite_master "
                "WHERE type='index' AND name='ix_lsh_bucket_checksum'"
            ),
        ).one_or_none()
        self.assertIsNotNone(index)
        # A second build over the same data is idempotent (same row count).
        lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        rows = OrmSession.execute(self.session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0]
        self.assertEqual(rows, 30 * 25)

    def test_build_skips_corrupt_fingerprint(self):
        """A corrupt blob must not brick the build or the query path."""
        from resembl.models import Snippet as SnippetModel

        self._add(20, "good")
        # Corrupt one snippet's stored fingerprint (e.g. disk rot).
        corrupt = require_value(self.session.exec(select(SnippetModel)).first())
        assert corrupt is not None
        corrupt.minhash = b"corrupt-blob"
        self.session.add(corrupt)
        self.session.commit()

        # The build skips it; the other 19 index fine and find still works.
        lsh = lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        self.assertIsNotNone(lsh)
        rows = OrmSession.execute(self.session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0]
        self.assertEqual(rows, 19 * 25)
        # The find's legacy-blob probe samples the corrupt row first, so it
        # triggers the healing reindex; afterwards every snippet (including
        # the healed one) is admitted again, and the query's exact code
        # ranks first.
        num_candidates, matches = snippet_find_matches(
            self.session, "MOV EAX, 5; ADD EBX, 5; RET", top_n=3
        )
        self.assertEqual(num_candidates, 20)
        self.assertEqual(matches[0][0].name_list, ["good_5"])

        # A reindex heals it (fingerprints are recomputed from the code).
        db_reindex(self.session, jobs=1)
        healed = require_value(self.session.get(SnippetModel, corrupt.checksum))
        self.assertTrue(healed.minhash.startswith(b"RMLH"))
        # The rebuilt index covers all 20 again.
        lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        rows = OrmSession.execute(self.session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0]
        self.assertEqual(rows, 20 * 25)

    def test_sample_key_is_reproducible_from_the_seed(self):
        """A seeded run samples the same rows, so `stats` can be reproduced.

        The vocabulary and average-similarity figures are estimated from a
        random sample, and the similarity mean is a float sum over it, so an
        unseeded offset made every number move between two runs over the same
        database.  ``RESEMBL_SEED`` pins the whole sequence of offsets, and
        two runs with the same seed draw the same ones in the same order.
        A run is a fresh process, so each simulated run here starts from a
        cleared generator (the module state a new process would not have).
        """
        from resembl import diagnostics

        def run(seed: str) -> tuple[dict, list[str]]:
            saved = _sample_state_snapshot(diagnostics)
            _sample_state_replace(diagnostics, None, None)
            try:
                with patch.dict(os.environ, {SEED_ENV_VAR: seed}):
                    return db_stats(self.session), [_sample_key() for _ in range(3)]
            finally:
                _sample_state_replace(diagnostics, *saved)

        self._add(30, "seeded")
        first, first_keys = run("1234")
        second, second_keys = run("1234")
        other, other_keys = run("4321")
        self.assertIsInstance(other, dict)
        self.assertEqual(first, second)
        self.assertEqual(first_keys, second_keys)
        self.assertNotEqual(first_keys, other_keys)
        # One generator for the whole run, not one per draw: consecutive
        # samples within a run must differ, or every estimate in a seeded
        # run is computed from the same rows.
        self.assertEqual(len(set(first_keys)), 3)

    def test_seed_parser_accepts_leading_zero_decimal(self):
        """A decimal seed with a leading zero is a valid integer seed."""
        from resembl import diagnostics

        saved = _sample_state_snapshot(diagnostics)
        _sample_state_replace(diagnostics, None, None)
        try:
            with patch.dict(os.environ, {SEED_ENV_VAR: "0123"}):
                sample_rng()
                self.assertEqual(_sample_state_snapshot(diagnostics)[1], 123)
            _sample_state_replace(diagnostics, None, None)
            with patch.dict(os.environ, {SEED_ENV_VAR: "0x10"}):
                with self.assertRaises(ValueError):
                    sample_rng()
        finally:
            _sample_state_replace(diagnostics, *saved)

    def test_unseeded_run_reports_the_seed_it_drew(self):
        """An unseeded run logs the seed to replay it with.

        Nothing in the process pins the sample offsets when the variable is
        unset, so a number the run reported could not be reproduced; the
        drawn seed is logged precisely so a failing run can be replayed.
        """
        from resembl import diagnostics

        saved = _sample_state_snapshot(diagnostics)
        _sample_state_replace(diagnostics, None, None)
        try:
            with patch.dict(os.environ):
                os.environ.pop(SEED_ENV_VAR, None)
                with self.assertLogs("resembl.diagnostics", level="INFO") as logs:
                    first = _sample_key()
                second = _sample_key()
            seed = _sample_state_snapshot(diagnostics)[1]
        finally:
            _sample_state_replace(diagnostics, *saved)
        self.assertIsInstance(seed, int)
        self.assertIn(f"{SEED_ENV_VAR}={seed}", "\n".join(logs.output))
        self.assertNotEqual(first, second)

    def test_concurrent_sampling_shares_one_reproducible_generator(self):
        """Sampling from several threads draws the one seeded stream.

        The process-wide generator is built on first use.  Built without a
        lock, two threads arriving together each construct one, and the
        threads that kept the loser draw from a stream that never advances:
        a seeded run then stops being reproducible and two of its estimates
        are computed from the same offsets.  The draws must therefore be the
        one seeded sequence, whoever asks for them and in whatever order.
        """
        from resembl import diagnostics

        threads, per_thread = 8, 10
        saved = _sample_state_snapshot(diagnostics)
        try:
            with patch.dict(os.environ, {SEED_ENV_VAR: "1234"}):
                _sample_state_replace(diagnostics, None, None)
                expected = [_sample_key() for _ in range(threads * per_thread)]

                _sample_state_replace(diagnostics, None, None)
                drawn: list[str] = []
                lock = threading.Lock()
                draw_errors: list[BaseException] = []
                start = threading.Barrier(threads)

                def draw() -> None:
                    try:
                        # Barrier.wait raises BrokenBarrierError on timeout
                        # (fail-closed); it is not an Event, so
                        # wait_with_budget must not wrap it.
                        start.wait(timeout=30)
                        local = [_sample_key() for _ in range(per_thread)]
                    except BaseException as exc:  # surfaced in the main thread
                        # Unguarded, a draw failure (barrier timeout, or the
                        # gated build below timing out under the sampling
                        # lock) dies in this thread: the join still returns,
                        # peers build their own generators, and the
                        # built/drawn asserts misname the cause. Capture it
                        # like every other thread site in this file.
                        with lock:
                            draw_errors.append(exc)
                        return
                    with lock:
                        drawn.extend(local)

                # The generator is built only once every thread has reached
                # the sampling lock, so an unsynchronized first use would let
                # each of them build its own.
                real_random = random.Random
                built: list[int] = []
                build_lock = threading.Lock()
                probe = ReachedLock(diagnostics._SAMPLE_LOCK, threads=threads)

                def gated_random(seed: int) -> random.Random:
                    with build_lock:
                        built.append(seed)
                    probe.require_all_reached(timeout=30)
                    return real_random(seed)

                with (
                    patch.object(diagnostics.random, "Random", gated_random),
                    patch.object(diagnostics, "_SAMPLE_LOCK", probe),
                ):
                    workers = [threading.Thread(target=draw) for _ in range(threads)]
                    for worker in workers:
                        worker.start()
                    # Join all before asserting: an assert here would
                    # raise out of the patch context while peers still
                    # draw from the generator the finally block restores.
                    for worker in workers:
                        worker.join(timeout=30)
                    for worker in workers:
                        self.assertFalse(worker.is_alive())
                    # Inside the patch context, before the finally restores
                    # the saved generator: a captured draw error is the
                    # verdict, ahead of the stream-shape asserts below.
                    self.assertEqual(draw_errors, [])
        finally:
            _sample_state_replace(diagnostics, *saved)
        # Exactly one generator for the whole run, whichever thread asked
        # first.
        self.assertEqual(built, [1234])
        # Same seed, same draws: no thread lost its place in the stream, and
        # none of them drew from a generator of its own.
        self.assertEqual(sorted(drawn), sorted(expected))
        self.assertEqual(len(set(drawn)), threads * per_thread)

    def test_reads_return_rows_in_checksum_order(self):
        """Every full-corpus read orders by the primary key.

        Rendered listings, paged windows, name searches and the float sum
        behind ``stats`` all consume these rows, and a row order the backend
        picks per plan is a difference between two runs over the same data.
        """
        from resembl.core import snippet_list, snippet_search_by_name
        from resembl.models import Snippet as SnippetModel

        self._add(30, "ordered")
        expected = sorted(self.session.exec(select(SnippetModel.checksum)).all())

        self.assertEqual([s.checksum for s in SnippetModel.get_all(self.session)], expected)
        self.assertEqual(
            [s.checksum for s in SnippetModel.stream_all(self.session, batch_size=7)], expected
        )
        self.assertEqual([s.checksum for s in snippet_list(self.session)], expected)
        self.assertEqual(
            [s.checksum for s in snippet_list(self.session, start=5, end=12)],
            expected[5:12],
        )
        self.assertEqual(
            [s.checksum for s in snippet_search_by_name(self.session, "ordered_1", limit=50)],
            sorted(s.checksum for s in snippet_search_by_name(self.session, "ordered_1")),
        )
        self.assertEqual(
            [s.checksum for s in SnippetModel.get_by_collection(self.session, "nope")], []
        )

    def test_stats_survives_corrupt_fingerprint(self):
        """A corrupt blob in the similarity sample must not crash `stats`.

        Assert the value, not just its type: returning ``1.0`` (the
        ``<2 blobs`` fallback) or ``0.0`` for a 29-blob sample passed the
        old ``isinstance`` checks.  Distinct mnemonics per snippet (the
        shared ``_add`` shapes normalize to identical fingerprints, mean
        1.0, which the fallback also returns) make the expected mean
        strictly between 0 and 1, computed pairwise over the 29 good
        blobs like the sibling test below.
        """
        from resembl.models import Snippet as SnippetModel
        from resembl.models import minhash_ensure_packed

        mnemonics = ["mov", "add", "xor", "push", "pop", "inc", "dec", "test", "cmp", "jmp"]
        n_mnemonics = len(mnemonics)
        prepared = [
            snippet_prepare(f"st_{i}", f"{mnemonics[i % n_mnemonics]} eax, {i}\nret", 3)
            for i in range(30)
        ]
        snippet_add_batch(self.session, [x for x in prepared if x is not None])
        corrupt = self.session.exec(select(SnippetModel)).first()
        assert corrupt is not None
        corrupt.minhash = b"corrupt-blob"
        self.session.add(corrupt)
        self.session.commit()

        blobs = [
            minhash_ensure_packed(mh)
            for cs, mh in self.session.exec(
                select(SnippetModel.checksum, SnippetModel.minhash)
            ).all()
            if cs != corrupt.checksum
        ]
        n = len(blobs)
        self.assertEqual(n, 29)
        expected = _exact_mean_jaccard(blobs)
        self.assertNotIn(expected, (0.0, 1.0))

        similarity = db_calculate_average_similarity(self.session)
        self.assertEqual(similarity, expected)
        stats = db_stats(self.session)
        self.assertEqual(stats["num_snippets"], 30)
        self.assertEqual(stats["avg_jaccard_similarity"], expected)

    def test_average_similarity_matches_pairwise_jaccard(self):
        """The vectorized all-pairs estimate must equal the per-pair metric.

        ``db_calculate_average_similarity`` compares its sample all-pairs with
        one numpy pass instead of ~n^2/2 interpreted ``minhash_jaccard``
        calls; the per-pair values (equal-count / num_perm) must stay
        identical, so the returned mean matches the direct loop exactly.
        """
        self._add(12, "avg")
        blobs = [
            minhash_ensure_packed(mh) for mh in self.session.exec(select(Snippet.minhash)).all()
        ]
        self.assertEqual(len(blobs), 12)
        expected = _exact_mean_jaccard(blobs)
        # count (12) <= sample_size -> the exact whole-corpus sample is used.
        result = db_calculate_average_similarity(self.session, sample_size=1000)
        # Bit-identical, not merely within 12 places (a float reassociation
        # would pass AlmostEqual yet break the exact-output contract the
        # per-pair values keep).  The oracle is the exact rational mean,
        # not a float sum of per-pair values, which can differ last-bit
        # at non-power-of-two permutation counts.  ``assertEqual`` on
        # floats cannot tell ``-0.0`` from ``0.0``, so compare the
        # float64 bits, sign of zero included.
        self.assertEqual(result, expected)
        self.assertEqual(struct.pack(">d", result), struct.pack(">d", expected))

    def test_average_similarity_exact_at_non_power_of_two_perms(self):
        """Vectorized mean is the exact rational mean at perm=100.

        At the default 128 perms every pair count/128 is a dyadic
        fraction, so a pairwise float sum cannot drift.  At perm=100 the
        per-pair values are not dyadic and numpy's blocked float sum
        reassociated them build-dependently (last-bit differences from
        the exact mean).  The estimate must equal the correctly rounded
        rational mean over all pairs, independent of reduction order.
        """
        from fractions import Fraction

        # Synthetic perm-100 blobs (seeded): this corpus is one where the
        # old pairwise float sum lands a last bit away from the exact
        # mean, so the assertion below fails on that implementation.
        rng = random.Random(1234)
        blobs = [
            b"RMLH"
            + struct.pack(">I", 100)
            + struct.pack(">100I", *[rng.randrange(50) for _ in range(100)])
            for _ in range(20)
        ]
        for idx, blob in enumerate(blobs):
            self.session.add(
                Snippet(
                    checksum=f"{idx:064d}",
                    names=json.dumps([f"s{idx}"]),
                    code=f"MOV EAX, {idx}",
                    minhash=blob,
                    tags="[]",
                    collection=None,
                )
            )
        self.session.commit()
        n = len(blobs)
        # Unpack each payload once: ``>100I`` is fixed for every blob
        # here (perm is 100 by construction above), so materializing
        # the lanes spends one unpack per blob instead of two per pair
        # (190 pairs at n=20). Same tuples, same count, same Fraction.
        unpack = struct.Struct(">100I").unpack
        lanes = [unpack(blob[8:]) for blob in blobs]
        total = sum(
            sum(1 for a, b in zip(lanes[i], lanes[j], strict=True) if a == b)
            for i in range(n)
            for j in range(i + 1, n)
        )
        expected = float(Fraction(total, 100 * (n * (n - 1) // 2)))
        self.assertEqual(db_calculate_average_similarity(self.session, sample_size=1000), expected)

    def test_average_similarity_sampled_wrap_run_is_bit_exact(self):
        """Sampled mean (wrap run, short batch) stays bit-exact.

        With ``sample_size`` below the row count the estimate takes the
        sampled branch: one contiguous checksum run starting at a random
        key, wrapped at the end of the key space.  Force that start key
        just below the last row so the run is ``[last, 0, 1, ...]`` with
        fewer rows than the limit requests from the tail query, and assert
        the float64 bits equal the exact rational mean over exactly that
        wrapped set (non-power-of-two perm=100, so a reassociated float
        sum would land a last bit away).  The whole-corpus mean over all
        rows is asserted different, so ignoring the wrap (or sampling
        from the start) fails here rather than passing on a coincidentally
        equal figure.  Bits are compared via ``struct.pack`` so ``-0.0``
        would differ from ``+0.0``.
        """
        import resembl.diagnostics as diagnostics

        rng = random.Random(20261211)
        blobs = [
            b"RMLH"
            + struct.pack(">I", 100)
            + struct.pack(">100I", *[rng.randrange(50) for _ in range(100)])
            for _ in range(20)
        ]
        checksums = [f"{i * 8:064x}" for i in range(20)]
        for idx, (checksum, blob) in enumerate(zip(checksums, blobs, strict=True)):
            self.session.add(
                Snippet(
                    checksum=checksum,
                    names=json.dumps([f"s{idx}"]),
                    code=f"MOV EAX, {idx}",
                    minhash=blob,
                    tags="[]",
                    collection=None,
                )
            )
        self.session.commit()
        # Start key just below the last checksum: the sampled run is the
        # last row plus the first six, in that wrapping order.
        sampled = [blobs[-1], *blobs[:6]]
        expected = _exact_mean_jaccard(sampled)
        whole = _exact_mean_jaccard(blobs)
        self.assertNotEqual(
            struct.pack(">d", expected),
            struct.pack(">d", whole),
            "fixture must separate the wrapped sample from the whole corpus",
        )
        with patch.object(diagnostics, "_sample_key", return_value=f"{19 * 8 - 1:064x}"):
            got = db_calculate_average_similarity(self.session, sample_size=7)
        self.assertEqual(
            struct.pack(">d", got),
            struct.pack(">d", expected),
            f"sampled mean {got!r} != exact wrapped-run mean {expected!r}",
        )

    def test_custom_num_permutations_honored(self):
        """A non-default perm count builds at that count, with no rebuild loop.

        The config's num_permutations used to be inert (the build always used
        the 128 constant) while the CLI's meta check compared against the
        config — so a non-default setting rebuilt the index on every find.
        """
        self._add(20, "perm")
        n, m = snippet_find_matches(
            self.session,
            "MOV EAX, 5; ADD EBX, 5; RET",
            top_n=3,
            num_permutations=64,
        )
        # The query's exact code is a guaranteed candidate and the unique
        # Levenshtein-100 winner (its fingerprint is byte-identical to the
        # stored perm_5 blob).
        self.assertEqual(n, 20)
        self.assertEqual(m[0][0].name_list, ["perm_5"])
        self.assertEqual(require_value(lsh_meta_get(self.session))[1], 64)
        # Stored blobs were reindexed at 64 (the migration reindexes on a
        # perm-count change), so the second find does not rebuild.
        n2, _m2 = snippet_find_matches(
            self.session,
            "MOV EAX, 5; ADD EBX, 5; RET",
            top_n=3,
            num_permutations=64,
        )
        self.assertEqual(require_value(lsh_meta_get(self.session))[1], 64)
        self.assertEqual(n2, n)

    def test_ngram_change_reindexes_instead_of_silent_zero(self):
        """A config n-gram change reindexes once; matches are not silently lost.

        Stored fingerprints encode their n-gram, so a query at a different
        size shares no buckets with the index — previously it returned 0
        candidates with no rebuild (measured: 40 at ngram 3, 0 at ngram 5).
        """
        from resembl.lsh import fingerprint_ngram_get

        self._add(20, "ng")
        n3, _m3 = snippet_find_matches(
            self.session,
            "MOV EAX, 5; ADD EBX, 5; RET",
            top_n=3,
            ngram_size=3,
        )
        self.assertGreater(n3, 0)

        n5, _m5 = snippet_find_matches(
            self.session,
            "MOV EAX, 5; ADD EBX, 5; RET",
            top_n=3,
            ngram_size=5,
        )
        # The change triggered a reindex at ngram 5; matches are not lost.
        self.assertGreater(n5, 0)
        self.assertEqual(fingerprint_ngram_get(self.session), 5)

        # A third find at ngram 5 does not reindex again.
        n5b, _ = snippet_find_matches(
            self.session,
            "MOV EAX, 5; ADD EBX, 5; RET",
            top_n=3,
            ngram_size=5,
        )
        self.assertEqual(n5b, n5)

    def test_jaccard_weight_honored(self):
        """The config jaccard_weight reaches scoring (it was inert)."""
        from resembl.core import snippet_add

        snippet_add(self.session, "a", "MOV EAX, 1\nRET")
        b = require_value(snippet_add(self.session, "b", "MOV EBX, 2\nRET"))
        query = "MOV EAX, 1\nRET"

        _n0, m0 = snippet_find_matches(self.session, query, top_n=2, jaccard_weight=0.0)
        _n1, m1 = snippet_find_matches(self.session, query, top_n=2, jaccard_weight=1.0)

        def score_of(matches, checksum):
            for s, sc in matches:
                if s.checksum == checksum:
                    return sc
            return None

        # "b" shares the query's token stream (jaccard 1.0) but differs in
        # text: at w=0 its score is its Levenshtein (<100); at w=1 it is 100.
        b0 = score_of(m0, b.checksum)
        b1 = score_of(m1, b.checksum)
        self.assertIsNotNone(b0)
        self.assertIsNotNone(b1)
        self.assertLess(b0, b1)

    def test_build_reports_progress(self):
        """The build invokes the progress callback with (done, total)."""
        self._add(50, "p")
        calls: list[tuple[int, int]] = []
        lsh_index_build(
            self.session,
            0.5,
            NUM_PERMUTATIONS,
            progress=lambda done, total: calls.append((done, total)),
        )
        self.assertTrue(calls)
        self.assertEqual(calls[-1], (50, 50))
        self.assertTrue(all(done <= total for done, total in calls))
        self.assertTrue(all(a <= b for (a, _), (b, _) in itertools.pairwise(calls)))

    def test_build_retries_on_locked_database(self):
        """A concurrent-writer lock mid-build is retried, not crashed on.

        Two CLI processes cold-finding the same database race on SQLite's
        single-writer lock; the loser must retry (identical databases build
        identical indexes) instead of surfacing a raw ``database is locked``
        traceback.
        """
        import sqlite3
        from unittest.mock import patch

        import sqlalchemy.exc

        from resembl import cache

        self._add(20, "lock")
        raised = {"n": 0}
        real_insert = cache.insert_rows

        def flaky_insert(session, sql, rows):
            if raised["n"] == 0:  # fail only the very first insert call
                raised["n"] += 1
                raise sqlalchemy.exc.OperationalError(
                    "stmt", {}, sqlite3.OperationalError("database is locked")
                )
            real_insert(session, sql, rows)

        with (
            patch("resembl.cache.insert_rows", side_effect=flaky_insert),
            patch("resembl.clock.time.sleep"),
            patch("resembl.cache._BUILD_RETRIES", 3),
            patch("resembl.cache._BUILD_RETRY_BACKOFF", 0),
        ):
            lsh = lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)

        self.assertIsNotNone(lsh)
        self.assertEqual(raised["n"], 1)  # one lock failure, recovered
        rows = OrmSession.execute(self.session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0]
        self.assertEqual(rows, 20 * 25)

    def test_reindex_clear_retries_on_locked(self):
        """The migration-time index clear retries on a concurrent-writer lock."""
        import sqlite3
        from unittest.mock import patch

        import sqlalchemy.exc

        self._add(20, "reidx")
        raised = {"n": 0}
        real_clear = lsh_index_clear

        def flaky_clear(session):
            if raised["n"] == 0:  # fail only the very first clear call
                raised["n"] += 1
                raise sqlalchemy.exc.OperationalError(
                    "stmt", {}, sqlite3.OperationalError("database is locked")
                )
            real_clear(session)

        with (
            patch("resembl.core.lsh_index_clear", side_effect=flaky_clear),
            patch("resembl.clock.time.sleep"),
            patch("resembl.core._REINDEX_CLEAR_RETRIES", 3),
            patch("resembl.core._REINDEX_CLEAR_RETRY_BACKOFF", 0),
        ):
            result = db_reindex(self.session, jobs=1)

        self.assertEqual(raised["n"], 1)  # one lock failure, recovered
        self.assertEqual(result["num_reindexed"], 20)

    def test_reindex_clear_gives_up_after_repeated_locks(self):
        """Exhausting the clear retries degrades to a zero report, never raises.

        The report must carry an ``error`` key so callers (the CLI) can
        distinguish "nothing to do" from "failed" — a success-shaped zero
        report made ``resembl reindex`` exit 0 after doing nothing.
        """
        import sqlite3
        from unittest.mock import patch

        import sqlalchemy.exc

        self._add(20, "reidx")

        def always_locked(session):
            raise sqlalchemy.exc.OperationalError(
                "stmt", {}, sqlite3.OperationalError("database is locked")
            )

        with (
            patch("resembl.core.lsh_index_clear", side_effect=always_locked),
            patch("resembl.clock.time.sleep"),
            patch("resembl.core._REINDEX_CLEAR_RETRIES", 2),
            patch("resembl.core._REINDEX_CLEAR_RETRY_BACKOFF", 0),
            self.assertLogs("resembl.core", level="ERROR"),
        ):
            result = db_reindex(self.session, jobs=1)

        self.assertEqual(result["num_reindexed"], 0)
        self.assertIn("error", result)
        self.assertIn("clear the index", result["error"])


class TestFingerprintVersion(BaseScalingTest):
    """Fingerprint-format version stamping and one-time auto-reindex."""

    def _add(self, n: int = 10) -> None:
        items = [
            snippet_prepare(f"f{i}", f"push ebx\nmov eax, {i}\npop ebx\nret", 3) for i in range(n)
        ]
        snippet_add_batch(self.session, [x for x in items if x])

    def test_find_auto_reindexes_when_unstamped(self):
        """A DB with blobs but no stamp is migrated on the first find."""
        from resembl.lsh import fingerprint_version_clear, fingerprint_version_get
        from resembl.models import FINGERPRINT_VERSION

        self._add()
        # A fresh write stamps the version (its rows ARE the population);
        # simulate a legacy database whose blobs predate stamping.
        fingerprint_version_clear(self.session)
        self.assertIsNone(fingerprint_version_get(self.session))
        num, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3
        )
        # The query is f5's exact code, so the migrated index must route
        # to real candidates and rank that snippet first at a perfect
        # score — not merely return *something* non-empty.
        self.assertGreater(num, 0)
        self.assertEqual(len(matches), 3)
        self.assertEqual(matches[0][0].name_list, ["f5"])
        self.assertEqual(matches[0][1], 100.0)
        self.assertEqual(fingerprint_version_get(self.session), FINGERPRINT_VERSION)

    def test_find_fixes_stale_stamp(self):
        """A wrong (old) stamp triggers exactly one migration reindex."""
        from unittest.mock import patch

        from resembl.lsh import fingerprint_version_get, fingerprint_version_set
        from resembl.models import FINGERPRINT_VERSION

        self._add()
        fingerprint_version_set(self.session, 1)  # pre-weighting format
        with patch("resembl.core.db_reindex", wraps=db_reindex) as mock:
            num, matches = snippet_find_matches(
                self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3
            )
            self.assertEqual(mock.call_count, 1)
        # The migrated index routes to every stored snippet and ranks
        # the exact query first at a perfect score, not merely
        # returns something non-empty.
        self.assertEqual(num, 10)
        self.assertEqual(len(matches), 3)
        self.assertEqual(matches[0][0].name_list, ["f5"])
        self.assertEqual(matches[0][1], 100.0)
        self.assertEqual(fingerprint_version_get(self.session), FINGERPRINT_VERSION)
        # Second find: stamp is current — no reindex.
        with patch("resembl.core.db_reindex", wraps=db_reindex) as mock:
            snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
            mock.assert_not_called()

    def test_reindex_stamps_version(self):
        from resembl.lsh import fingerprint_version_get
        from resembl.models import FINGERPRINT_VERSION

        self._add()
        db_reindex(self.session, jobs=1)
        self.assertEqual(fingerprint_version_get(self.session), FINGERPRINT_VERSION)

    def test_default_perm_count_reindexes_nondefault_blobs(self):
        """A find at the default 128 perms heals blobs written at 64.

        ``fingerprints_need_reindex`` used to skip its blob probe whenever the
        requested count equalled the module default, so a database written
        while ``num_permutations`` was configured to 64 crashed the next
        default-count find (uncaught ValueError from the banding) instead of
        reindexing once.
        """
        from resembl.lsh import lsh_meta_get

        self._add()
        # Write fingerprints and an index at 64 permutations.
        _, _ = snippet_find_matches(
            self.session,
            "push ebx\nmov eax, 5\npop ebx\nret",
            top_n=3,
            num_permutations=64,
        )
        self.assertEqual(require_value(lsh_meta_get(self.session))[1], 64)

        # Back at the default count: must reindex + rebuild, not crash.
        n, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3
        )
        self.assertEqual(n, 10)
        self.assertEqual(len(matches), 3)
        self.assertEqual(matches[0][0].name_list, ["f5"])
        self.assertEqual(matches[0][1], 100.0)
        self.assertEqual(require_value(lsh_meta_get(self.session))[1], NUM_PERMUTATIONS)
        # And a second find at each count stays consistent (no crash loop).
        snippet_find_matches(
            self.session,
            "push ebx\nmov eax, 5\npop ebx\nret",
            top_n=3,
            num_permutations=64,
        )
        n64, _ = snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
        self.assertEqual(n64, n)

    def test_verify_reports_health(self):
        """db_verify flags pending work as warnings, staleness as an issue."""
        from resembl.core import db_verify

        self._add(10)
        report = db_verify(self.session)
        # Fresh DB: self-healing states are warnings, not issues. Pin
        # the exact warning: a ``> 0`` count passes if the missing-index
        # warning is replaced by any unrelated warning text.
        self.assertEqual(report["warnings"], ["no LSH index — the next `find` builds it"])
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["num_snippets"], 10)
        self.assertIsNone(report["expected_buckets"])
        snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
        report = db_verify(self.session)
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["num_buckets"], report["expected_buckets"])
        self.assertEqual(report["num_snippets"], 10)
        # A partially emptied index (meta intact) is a real issue.
        from sqlmodel import text

        OrmSession.execute(self.session, text("DELETE FROM lsh_bucket WHERE band = 0"))
        self.session.commit()
        report = db_verify(self.session)
        self.assertEqual(len(report["issues"]), 1)
        self.assertIn("index may be stale", report["issues"][0])
        self.assertEqual(report["num_buckets"], 0)
        self.assertEqual(report["expected_buckets"], 250)

    def test_restore_missing_tables_recreates_a_dropped_table(self):
        """The probe-gated restore must bring a dropped table back.

        ``_restore_missing_tables`` skips ``create_all`` when the
        ``sqlite_master`` probe finds every table; dropping one must
        flip it to recreating exactly that table, or the tearDown
        DELETEs fail on the missing name and every later test in the
        class inherits a broken schema. The probe alone (no further
        create_all) must find the schema whole again afterwards.
        """
        ENGINE.dispose()
        SQLModel.metadata.create_all(ENGINE)
        with ENGINE.begin() as conn:
            conn.execute(text("DROP TABLE lsh_meta"))
        self._restore_missing_tables()
        with Session(ENGINE) as session:
            rows = OrmSession.execute(
                session, text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).all()
        present = {row[0] for row in rows}
        self.assertTrue(present >= self._TABLE_NAMES)

    def test_verify_survives_missing_bucket_table(self):
        """verify warns (not crashes) when lsh_bucket is missing but meta exists."""
        from resembl.core import db_verify

        self._add(10)
        snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
        # Simulate the crash-window state: meta row present, table dropped.
        from sqlmodel import text

        OrmSession.execute(self.session, text("DROP TABLE lsh_bucket"))
        self.session.commit()
        report = db_verify(self.session)
        self.assertEqual(report["num_buckets"], 0)
        # Pin the exact warning: a ``> 0`` count plus a substring join
        # passes if the missing-table warning is replaced by any other
        # warning that merely contains "missing".
        self.assertEqual(
            report["warnings"],
            ["lsh_bucket table is missing — the next `find` rebuilds the index"],
        )
        # The missing table self-heals via the next `find`, so it must not
        # also surface as a stale-index issue (which exits `verify` non-zero).
        self.assertEqual(report["issues"], [])

    def test_verify_reports_unusable_stored_banding(self):
        """verify reports stored LSH parameters no index can be built from.

        A hand-edited or corrupt ``lsh_meta`` row (here a zero permutation
        count) used to reach the banding search, which raises numpy's
        "need at least one array to concatenate" out of a health check.
        """
        from resembl.core import db_verify

        self._add(3)
        # A legacy/hand-edited row with an unusable banding: the CHECK
        # constraints on `lsh_meta` refuse this write through the model,
        # so build the corrupt row the way it would arrive in practice —
        # a pre-constraint table.  Rebuild `lsh_meta` unconstrained, seed
        # it, and let verify report what it finds.
        from sqlalchemy.engine import Engine as _Engine

        bind = self.session.get_bind()
        assert isinstance(bind, _Engine)
        with bind.connect() as conn:
            create_sql = (
                "CREATE TABLE lsh_meta (id INTEGER NOT NULL, threshold FLOAT NOT NULL, "
                "num_perm INTEGER NOT NULL, PRIMARY KEY (id))"
            )
            for statement in (
                "DROP TABLE lsh_meta",
                create_sql,
                "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, 0.5, 0)",
            ):
                conn.exec_driver_sql(statement)
            conn.commit()
        report = db_verify(self.session)
        self.assertIsNone(report["expected_buckets"])
        self.assertEqual(report["num_buckets"], 0)
        self.assertEqual(
            report["issues"],
            [
                (
                    "stored LSH parameters (threshold 0.5, 0 permutations) "
                    "have no usable banding — run `resembl reindex --force`"
                )
            ],
        )

    def test_merge_clears_stamp(self):
        """Merge copies source blobs verbatim — the stamp must be cleared."""
        import os
        import tempfile

        from sqlmodel import Session as _Session
        from sqlmodel import SQLModel

        from resembl.database import create_db_engine
        from resembl.lsh import fingerprint_version_get, fingerprint_version_set
        from resembl.models import FINGERPRINT_VERSION

        self._add()
        fingerprint_version_set(self.session, FINGERPRINT_VERSION)
        _fd, src = tempfile.mkstemp(suffix=".db")
        os.close(_fd)
        source_engine = create_db_engine(f"sqlite:///{src}")
        try:
            SQLModel.metadata.create_all(source_engine)
            with _Session(source_engine) as source_session:
                snippet_add(source_session, "src", "mov eax, 1; ret")
            db_merge(self.session, src)
            self.assertIsNone(fingerprint_version_get(self.session))
        finally:
            # Before the unlink: Windows refuses to remove a database file
            # whose handle is still open.
            source_engine.dispose()
            for path in (src, src + "-wal", src + "-shm"):
                if os.path.exists(path):
                    os.remove(path)

    def test_merge_hostile_pickle_blob_is_not_deserialized(self):
        """A pickle minhash blob in the source DB must never be unpickled.

        ``merge`` treats another database as untrusted input.  A crafted
        source row whose fingerprint is a pickle payload used to reach
        ``pickle.loads`` (arbitrary code execution); it is now recomputed
        from the row's code instead.
        """
        import os
        import tempfile

        from sqlmodel import Session as _Session
        from sqlmodel import SQLModel, create_engine

        class _Canary:
            def __reduce__(self):  # detonates only if the blob is unpickled
                return _unpickle_canary, ()

        code = "mov eax, 1; ret"
        code_create_minhash(code)
        lexed = snippet_lex(code)
        assert lexed is not None
        checksum = lexed[0]
        _fd, src = tempfile.mkstemp(suffix=".db")
        os.close(_fd)
        source_engine = create_engine(f"sqlite:///{src}")
        try:
            SQLModel.metadata.create_all(source_engine)
            with _Session(source_engine) as source_session:
                source_session.add(
                    Snippet(
                        checksum=checksum,
                        names=json.dumps(["hostile_fn"]),
                        code=code,
                        minhash=pickle.dumps(_Canary()),  # hostile blob
                    )
                )
                source_session.commit()
            result = db_merge(self.session, src)
            self.assertNotIn("error", result)
            self.assertEqual(result["added"], 1)
            stored = snippet_get(self.session, checksum)
            assert stored is not None
            # The stored fingerprint was recomputed into the packed format.
            self.assertTrue(stored.minhash.startswith(b"RMLH"))
        finally:
            # Before the removal: Windows refuses to unlink a database file
            # whose handle is still open.
            source_engine.dispose()
            for path in (src, src + "-wal", src + "-shm"):
                if os.path.exists(path):
                    os.remove(path)

    def test_merge_from_duckdb_source(self):
        """Merge accepts a full URL — a DuckDB source works like a file."""
        import os
        import tempfile

        from sqlmodel import Session as _Session
        from sqlmodel import SQLModel, create_engine

        try:
            import duckdb_engine  # noqa: F401
        except ImportError as exc:
            # Only a genuinely absent package may skip: a present but
            # broken install (missing native lib, API drift raising
            # ImportError inside the package) must fail here, not read
            # as a passing merge gate on a runner whose install broke.
            if exc.name not in (None, "duckdb_engine"):
                raise
            import importlib.util

            if importlib.util.find_spec("duckdb_engine") is not None:
                raise
            self.skipTest("duckdb-engine not installed")

        self._add(5)
        # DuckDB refuses a pre-existing empty file; reserve the name then
        # remove the placeholder so the engine creates a fresh database.
        _fd, src = tempfile.mkstemp(suffix=".duckdb")
        os.close(_fd)
        os.unlink(src)
        source_engine = create_engine(f"duckdb:///{src}")
        try:
            SQLModel.metadata.create_all(source_engine)
            with _Session(source_engine) as source_session:
                snippet_add(source_session, "src", "mov eax, 1; ret")
                snippet_add(source_session, "src2", "cpuid; rdtsc; ret")
            result = db_merge(self.session, f"duckdb:///{src}")
            self.assertNotIn("error", result)
            self.assertEqual(result["added"], 2)
        finally:
            # Before the removal: Windows refuses to unlink a database file
            # whose handle is still open.
            source_engine.dispose()
            if os.path.exists(src):
                os.remove(src)


class TestFingerprintPermStamp(BaseScalingTest):
    """Permutation-count stamping and stale-perm fingerprint handling.

    ``snippet_add`` always fingerprints at the module default, while
    ``find``/``reindex`` honor the configured count — a config flip between
    writes produced databases with mixed permutation counts that crashed
    ``find`` (banding and batch Jaccard reject foreign counts).  The perm
    stamp makes detection exact; build/query skip stray mismatches.
    """

    def _add(self, n: int = 10) -> None:
        items = [
            snippet_prepare(f"f{i}", f"push ebx\nmov eax, {i}\npop ebx\nret", 3) for i in range(n)
        ]
        snippet_add_batch(self.session, [x for x in items if x])

    def test_writers_stamp_perm_count(self):
        from resembl.lsh import fingerprint_perm_get

        self._add()
        self.assertEqual(fingerprint_perm_get(self.session), NUM_PERMUTATIONS)
        db_reindex(self.session, jobs=1, num_perm=64)
        self.assertEqual(fingerprint_perm_get(self.session), 64)

    def test_fresh_import_stamps_version_and_skips_migration(self):
        """A write into an empty database owns the population: stamp it all.

        Without the version stamp, the first ``find`` after every fresh
        import ran a full spurious ``db_reindex`` (recomputing fingerprints
        that were just computed).
        """
        from unittest.mock import patch

        from resembl.lsh import fingerprint_version_get
        from resembl.models import FINGERPRINT_VERSION

        self._add()
        self.assertEqual(fingerprint_version_get(self.session), FINGERPRINT_VERSION)
        with patch("resembl.core.db_reindex", wraps=db_reindex) as mock:
            snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
            mock.assert_not_called()

    def test_partial_write_never_clobbers_conflicting_ngram_stamp(self):
        """An add at another n-gram must clear the stamp, not restamp it.

        Restamping used to declare a foreign-n-gram population current: its
        snippets then stopped sharing LSH buckets with any query and were
        permanently invisible, with no stamp mismatch left to trigger the
        healing reindex.
        """
        from unittest.mock import patch

        from resembl.lsh import fingerprint_ngram_get

        self._add(10)
        # Simulate a corpus written at n-gram 5 (as after a find at 5):
        # rewrite every blob and move the stamp, like db_reindex would.
        db_reindex(self.session, jobs=1, ngram_size=5)
        self.assertEqual(fingerprint_ngram_get(self.session), 5)

        # Config flips back to 3; a plain add must not vouch for old rows.
        snippet_add(self.session, "late", "push ebx\nmov eax, 99\npop ebx\nret", ngram_size=3)
        self.assertIsNone(fingerprint_ngram_get(self.session))

        # The next find heals once instead of silently missing old rows...
        with patch("resembl.core.db_reindex", wraps=db_reindex) as mock:
            n, _ = snippet_find_matches(
                self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3, ngram_size=3
            )
            mock.assert_called_once()
        self.assertEqual(fingerprint_ngram_get(self.session), 3)
        # ...and the pre-existing snippets are findable again afterwards.
        self.assertGreater(n, 0)

    def test_batch_write_keeps_conflicting_perm_stamp_healable(self):
        """Same rule for snippet_add_batch and the permutation stamp."""
        from unittest.mock import patch

        from resembl.lsh import fingerprint_perm_get

        self._add(10)
        db_reindex(self.session, jobs=1, num_perm=64)
        self.assertEqual(fingerprint_perm_get(self.session), 64)

        items = [snippet_prepare(f"g{i}", "pop eax\npush eax\nret", 3) for i in range(4)]
        snippet_add_batch(self.session, [x for x in items if x])
        self.assertIsNone(fingerprint_perm_get(self.session))

        with patch("resembl.core.db_reindex", wraps=db_reindex) as mock:
            snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
            mock.assert_called_once()
        self.assertEqual(fingerprint_perm_get(self.session), NUM_PERMUTATIONS)

    def test_partial_write_leaves_unknown_stamp_unset(self):
        """With pre-existing rows and no stamp, an add must not invent one."""
        from resembl.lsh import fingerprint_ngram_clear, fingerprint_ngram_get

        self._add(10)
        fingerprint_ngram_clear(self.session)  # e.g. a merge just cleared it
        snippet_add(self.session, "late", "push ebx\nmov eax, 98\npop ebx\nret")
        self.assertIsNone(fingerprint_ngram_get(self.session))

    def test_stamp_mismatch_forces_reindex_deterministically(self):
        """A stamped count differing from the request reindexes — no probe luck."""
        from unittest.mock import patch

        from resembl.lsh import fingerprint_perm_get, fingerprint_perm_set

        self._add()
        # Stamps current for 128; flip only the perm stamp to 64.  Every blob
        # still matches 128, so the legacy probe would pass — the stamp must
        # force the reindex regardless of which row it samples.
        fingerprint_perm_set(self.session, 64)
        with patch("resembl.core.db_reindex", wraps=db_reindex) as mock:
            snippet_find_matches(self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=3)
            mock.assert_called_once()
        self.assertEqual(fingerprint_perm_get(self.session), NUM_PERMUTATIONS)

    def _corrupt_last_blob_to_64_perms(self) -> str:
        """Rewrite one stored blob to a valid packed blob at 64 permutations."""
        from resembl.minhash import MinHash

        # Last row by rowid (insertion order), matching the probe's
        # unordered read order without materializing every row to keep
        # one (see test_find_survives_corrupt_candidate).
        victim = require_value(
            self.session.exec(select(Snippet).order_by(text("rowid DESC")).limit(1)).first()
        )
        victim.minhash = minhash_pack(MinHash(num_perm=64))
        self.session.add(victim)
        self.session.commit()
        return victim.checksum

    def test_index_build_skips_foreign_perm_blob(self):
        """A valid-format blob at a foreign perm count cannot crash a build."""
        from sqlmodel import text

        from resembl.lsh import fingerprint_version_set
        from resembl.models import FINGERPRINT_VERSION

        self._add(4)
        fingerprint_version_set(self.session, FINGERPRINT_VERSION)
        victim = self._corrupt_last_blob_to_64_perms()

        lsh = lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        self.assertIsNotNone(lsh)
        rows = OrmSession.execute(self.session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0]
        # Only the 3 healthy snippets contribute bucket rows (25 bands each).
        self.assertEqual(rows, 3 * 25)
        # The skipped snippet is still in the snippet table.
        self.assertIsNotNone(snippet_get(self.session, victim))

    def test_find_survives_foreign_perm_candidate(self):
        """A stale-perm candidate is excluded from scoring, not fatal."""
        from resembl.lsh import fingerprint_version_set
        from resembl.models import FINGERPRINT_VERSION

        self._add(4)
        fingerprint_version_set(self.session, FINGERPRINT_VERSION)
        # Build the index first so every snippet has bucket rows, then make
        # one stored blob stale: the LSH still routes to its checksum, and
        # scoring must skip it instead of raising ValueError.
        _n0, _ = snippet_find_matches(self.session, "push ebx\nmov eax, 1\npop ebx\nret", top_n=3)
        victim = self._corrupt_last_blob_to_64_perms()

        _n1, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 1\npop ebx\nret", top_n=4
        )
        # The exact-code snippet (f1) must rank first; the stale-perm
        # victim is excluded rather than scored or crashing the query,
        # leaving the other three healthy snippets as the matches.
        self.assertEqual(len(matches), 3)
        self.assertEqual(matches[0][0].name_list, ["f1"])
        self.assertEqual(matches[0][1], 100.0)
        self.assertNotIn(victim, [s.checksum for s, _score in matches])

    def test_merge_clears_perm_stamp(self):
        """Merge copies source blobs verbatim — the perm stamp must be cleared."""
        import os
        import tempfile

        from sqlmodel import Session as _Session
        from sqlmodel import SQLModel, create_engine

        from resembl.lsh import fingerprint_perm_get

        self._add()
        _fd, src = tempfile.mkstemp(suffix=".db")
        os.close(_fd)
        source_engine = create_engine(f"sqlite:///{src}")
        try:
            SQLModel.metadata.create_all(source_engine)
            with _Session(source_engine) as source_session:
                snippet_add(source_session, "src", "mov eax, 1; ret")
            db_merge(self.session, src)
            self.assertIsNone(fingerprint_perm_get(self.session))
        finally:
            # Before the removal: Windows refuses to unlink a database file
            # whose handle is still open.
            source_engine.dispose()
            for path in (src, src + "-wal", src + "-shm"):
                if os.path.exists(path):
                    os.remove(path)


class TestLSHMetaThresholdTolerance(BaseScalingTest):
    """The stored-index threshold must survive single-precision columns."""

    def test_matches_tolerate_single_precision_storage(self):
        """MySQL/DuckDB render the ORM Float as 4-byte FLOAT.

        Storing 0.7 there yields ~0.69999998808; an exact comparison made
        every find believe the index used a different threshold and silently
        rebuilt it in full on every query.
        """
        from resembl.lsh import lsh_meta_matches

        stored32 = struct.unpack("f", struct.pack("f", 0.7))[0]
        self.assertNotEqual(stored32, 0.7)  # precision actually lost
        self.assertTrue(lsh_meta_matches((stored32, 128), 0.7, 128))
        self.assertFalse(lsh_meta_matches((stored32, 128), 0.71, 128))
        self.assertFalse(lsh_meta_matches(None, 0.7, 128))

    def test_within_tolerance_but_different_banding_is_no_match(self):
        """A banding flip inside the tolerance window must force a rebuild.

        0.1406 bands as (59, 2) at 128 permutations and 0.1406009 (9e-7
        away, inside tolerance) as (58, 2); accepting the stored index
        would query bands the requested threshold never builds.
        """
        from resembl.lsh import banding_params, lsh_meta_matches

        self.assertNotEqual(banding_params(0.1406, 128), banding_params(0.1406009, 128))
        self.assertFalse(lsh_meta_matches((0.1406, 128), 0.1406009, 128))

    def test_non_finite_thresholds_never_match(self):
        """Inf/NaN stored or requested thresholds force a rebuild, never a match.

        ``abs(inf - inf)`` is NaN, which is not ``>=`` the tolerance, so the
        equality arm alone matched a corrupt stored Inf row against an Inf
        request and queried the unusable index instead of rebuilding it.
        """
        from resembl.lsh import lsh_meta_matches

        self.assertFalse(lsh_meta_matches((float("inf"), 128), float("inf"), 128))
        self.assertFalse(lsh_meta_matches((float("inf"), 128), 0.5, 128))
        self.assertFalse(lsh_meta_matches((0.5, 128), float("inf"), 128))
        self.assertFalse(lsh_meta_matches((float("nan"), 128), float("nan"), 128))
        self.assertFalse(lsh_meta_matches((0.5, 128), float("nan"), 128))

    def test_huge_int_thresholds_never_match(self):
        """A threshold too large for a float is corrupt, not a crash.

        ``math.isfinite(10**400)`` overflows the float conversion, so an
        unguarded probe raised ``OverflowError`` out of every find instead
        of answering "no match" and rebuilding — the sibling validators
        (``optimal_param``, ``ResemblLSH``) already refuse this shape.
        A bool threshold likewise never matches: ``True == 1.0`` would
        otherwise take the equality arm against a stored 1.0.
        """
        from resembl.lsh import lsh_meta_matches

        self.assertFalse(lsh_meta_matches((0.5, 128), 10**400, 128))
        self.assertFalse(lsh_meta_matches((10**400, 128), 0.5, 128))
        self.assertFalse(lsh_meta_matches((1.0, 128), True, 128))

    def test_meta_get_tolerates_corrupt_threshold_row(self):
        """A non-numeric stored threshold reads as no index, not a crash.

        A foreign or hand-edited database can hold text in the REAL
        column (SQLite typing is flexible); ``float(row)`` then raised
        ``ValueError`` out of every find.  Reading it as missing routes
        through the rebuild that overwrites the corrupt row.
        """
        # The CHECK constraints on `lsh_meta` refuse this write through the
        # model (and SQLite's text > numeric ordering makes 'bogus' fail
        # `threshold <= 1`), so build the corrupt row the way it arrives in
        # practice — a pre-constraint table from a foreign or hand-edited
        # database.  Same pattern as test_verify_reports_unusable_stored_banding.
        from sqlalchemy.engine import Engine as _Engine

        from resembl.lsh import lsh_meta_get

        bind = self.session.get_bind()
        assert isinstance(bind, _Engine)
        with bind.connect() as conn:
            create_sql = (
                "CREATE TABLE lsh_meta (id INTEGER NOT NULL, threshold FLOAT NOT NULL, "
                "num_perm INTEGER NOT NULL, PRIMARY KEY (id))"
            )
            for statement in (
                "DROP TABLE lsh_meta",
                create_sql,
                "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, 'bogus', 128)",
            ):
                conn.exec_driver_sql(statement)
            conn.commit()
        self.assertIsNone(lsh_meta_get(self.session))


class TestLegacyMigration(BaseScalingTest):
    """Databases created by older versions must keep working.

    Old databases store pickled MinHash blobs and have no ``lsh_bucket`` /
    ``lsh_meta`` tables.  The first ``find`` after an upgrade must build the
    database-backed index from the legacy blobs and keep working.
    """

    def _make_legacy_db(self, tmp_dir: str) -> str:
        """Create a file DB with the old schema: pickled minhashes, no LSH tables."""
        db_path = os.path.join(tmp_dir, "legacy.db")
        raw_engine = create_engine(f"sqlite:///{db_path}")
        with raw_engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE snippet ("
                    "checksum VARCHAR PRIMARY KEY, "
                    "names TEXT NOT NULL, "
                    "code TEXT NOT NULL, "
                    "minhash BLOB NOT NULL, "
                    "tags TEXT DEFAULT '[]', "
                    "collection VARCHAR"
                    ")"
                )
            )
        raw_session = Session(raw_engine)
        m = code_create_minhash("push ebx; mov eax, dword [esp+0x10]; pop ebx; ret")
        raw_session.add(
            Snippet(
                checksum="legacy1",
                names=json.dumps(["legacy_fn"]),
                code="push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
                minhash=pickle.dumps(m),  # legacy pickled fingerprint
            )
        )
        raw_session.commit()
        raw_session.close()
        raw_engine.dispose()
        return db_path

    def test_find_migrates_legacy_db(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = self._make_legacy_db(tmp_dir)
            engine = create_engine(f"sqlite:///{db_path}")
            # Simulate the CLI: create all tables (adds the LSH tables), then find.
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                num_candidates, matches = snippet_find_matches(
                    session,
                    "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
                    top_n=1,
                )
                self.assertEqual(num_candidates, 1)
                self.assertEqual(matches[0][0].checksum, "legacy1")
                # The index is now built with the migrated (packed) fingerprint.
                self.assertIsNotNone(lsh_meta_get(session))
            engine.dispose()

    def test_add_after_migration_keeps_index_synced(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = self._make_legacy_db(tmp_dir)
            engine = create_engine(f"sqlite:///{db_path}")
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                snippet_find_matches(
                    session,
                    "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
                    top_n=1,
                )
                # Add a new snippet after the index exists; find must see it.
                snippet_add(session, "new_fn", "XOR EAX, EAX; RET")
                _, matches = snippet_find_matches(session, "XOR EAX, EAX; RET", top_n=1)
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0][0].name_list, ["new_fn"])
            engine.dispose()


class TestBenchmarkWorkload(BaseScalingTest):
    """The scale benchmark's timed queries must be one workload, fully done.

    ``benchmarks/benchmark_scale.py`` times a serve warm find by sending
    the query plus a trailing ``; bench run N`` comment per run, because
    the server's result cache keys on the exact text.  That only measures
    the same find five times if the comment changes nothing else: tokens,
    fingerprint and result must all match the bare query, the five texts
    must be five distinct cache keys, and the query must reach real work
    (a comment-only query tokenizes to nothing and would time an empty
    path).  A lexer change that kept comment text would silently turn the
    "amortized warm find" into five different, larger finds.
    """

    def test_bench_run_suffix_changes_only_the_cache_key(self):
        from resembl.core import code_tokenize
        from resembl.server import _query_cache_key

        # The count and suffix come from the benchmark source, not a
        # copy typed here: a duplicated ``5`` kept passing when the
        # benchmark's run count or suffix shape changed, proving a
        # workload the benchmark no longer times while its timed texts
        # could share a cache entry or differ in tokens.
        benchmark_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(
            os.path.join(benchmark_root, "benchmarks", "benchmark_scale.py"),
            encoding="utf-8",
        ) as handle:
            benchmark_source = handle.read()
        runs_matches = _N_RUNS_RE.findall(benchmark_source)
        self.assertEqual(
            len(runs_matches),
            1,
            "benchmark_scale.py must name exactly one n_runs for its timed loop: "
            "a second timed loop at another count would run unproven beside "
            "the one this test times (suffix, cache keys and tokens below)",
        )
        n_runs = int(runs_matches[0])
        self.assertGreater(n_runs, 0, "benchmark timed loop runs nothing")
        self.assertIn(
            'f"{query_text}\\n; bench run {run}\\n"',
            benchmark_source,
            "benchmark timed suffix changed shape; this test must re-prove it",
        )
        # The loop bound, not only the declared count: ``n_runs = 5``
        # beside ``for run in range(3)`` (or ``range(n_runs - 1)``)
        # times three units under a five-run name, and the per-run
        # list printed beside the mean is then split by order with no
        # count check against the texts proven here. Pin the one
        # ``range(n_runs)`` loop the timed texts below mirror.
        self.assertEqual(
            benchmark_source.count("for run in range(n_runs):"),
            1,
            "benchmark timed loop must iterate range(n_runs) exactly once: "
            "a hard-coded or shrunken bound times fewer units than the "
            "count this test proves",
        )
        # The timed region and the count verdict are part of the
        # workload, not harness trivia: the pins above prove the texts
        # are one workload, but a clock stopped after the JSON parse
        # and require_find_work would charge that proof work to every
        # timed unit (unbounded on a loaded machine), an append before
        # the proof would average a refused run into the mean, and a
        # dropped len check would print an amortized figure over fewer
        # units than it names. Pin the order in the benchmark source:
        # elapsed captured at the subprocess boundary, proof after it,
        # append after the proof, count refused unequal, and exactly
        # one untimed warm-up before the loop (a timed first run is a
        # cold serve, not a warm find). An integration run cannot see
        # any of these: harness time inflates every unit alike and the
        # printed mean still recomputes from the printed units.
        capture_at = benchmark_source.find("elapsed = time.monotonic() - run_start")
        proof_at = benchmark_source.find("require_find_work(", capture_at)
        append_at = benchmark_source.find("run_elapsed.append(elapsed)", capture_at)
        self.assertGreater(capture_at, 0, "benchmark must capture elapsed in its timed loop")
        self.assertGreater(proof_at, capture_at, "proof work must run after the clock stops")
        self.assertGreater(
            append_at, proof_at, "a run must be appended only after its proof passes"
        )
        self.assertEqual(
            benchmark_source.count("if len(run_elapsed) != n_runs:"),
            1,
            "benchmark must refuse a timed count unequal to n_runs: "
            "an amortized figure over fewer units than it names decides nothing",
        )
        # The count check alone passes a benchmark that refuses short
        # lists yet averages a truncated prefix: ``_thin_client_avg_ms``
        # averages whatever list it is handed, and ``run_elapsed[:1]``
        # would print a one-run mean under the ``n_runs`` name with
        # every pin above still green. Pin the figure's input: the
        # helper must receive the whole per-run list, exactly once,
        # after the count refusal.
        count_at = benchmark_source.find("if len(run_elapsed) != n_runs:")
        avg_at = benchmark_source.find("_thin_client_avg_ms(run_elapsed)", count_at)
        self.assertEqual(
            benchmark_source.count("_thin_client_avg_ms(run_elapsed)"),
            1,
            "benchmark must average the full per-run list exactly once",
        )
        self.assertGreater(avg_at, count_at, "mean only after count refusal")
        self.assertIn(
            "avg_ms = _thin_client_avg_ms(run_elapsed)",
            benchmark_source,
            "printed figure must be helper over full per-run list",
        )
        self.assertEqual(
            benchmark_source.count("warmup = subprocess.run("),
            1,
            "benchmark must run exactly one untimed warm-up before the timed loop",
        )
        # Pin the order against the count this test just read by
        # regex, not the literal ``n_runs = 5``: the literal made a
        # legitimate count change (5 -> 7) fail here with a misleading
        # order verdict (``find`` returns -1, and ``warmup < -1`` is
        # false for the wrong reason), and it would pass a warm-up
        # moved after a *different* literal assignment. The regex
        # match position is the declaration this test proved.
        n_runs_decl = _N_RUNS_RE.search(benchmark_source)
        assert n_runs_decl is not None  # len == 1 checked above
        self.assertLess(
            benchmark_source.find("warmup = subprocess.run("),
            n_runs_decl.start(),
            "warm-up must precede the timed loop it warms",
        )

        query = "push ebp\nmov ebp, esp\nmov eax, dword [esp+0x10]\npop ebp\nret"
        timed = [f"{query}\n; bench run {run}\n" for run in range(n_runs)]

        keys = [_query_cache_key(text) for text in timed]
        self.assertEqual(len(set(keys)), n_runs, "timed runs must not share a result-cache entry")
        self.assertNotIn(_query_cache_key(query), keys)

        base_tokens = code_tokenize(query)
        self.assertTrue(base_tokens, "the timed query must reach real token work")
        for timed_text in timed:
            self.assertEqual(
                code_tokenize(timed_text),
                base_tokens,
                "the bench-run comment must not change the token work",
            )
        base = require_value(snippet_prepare("bench_base", query))
        for timed_text in timed:
            prepared = require_value(snippet_prepare("bench_run", timed_text))
            self.assertEqual(prepared[0], base[0], "same checksum: same snippet identity")
            self.assertEqual(prepared[3], base[3], "same fingerprint: same find work")

        # The candidates and their fingerprints are the bare query's; the
        # printed score is not: its text-ratio component compares the raw
        # query text (comment included) against the stored code. That is
        # why the suffix must stay a comment — as code it would change the
        # tokens above — and why the five timed runs, which differ only in
        # comment digits, all score alike: pin that directly.
        snippet_add(self.session, "bench_target", query)
        _n, first = snippet_find_matches(self.session, timed[0], top_n=1)
        self.assertEqual([s.name_list for s, _score in first], [["bench_target"]])
        for timed_text in timed[1:]:
            _n, suffixed = snippet_find_matches(self.session, timed_text, top_n=1)
            self.assertEqual(
                [(s.checksum, s.name_list, score) for s, score in suffixed],
                [(s.checksum, s.name_list, score) for s, score in first],
                "the timed queries differ only in a comment digit",
            )

    def test_generation_refuses_non_positive_counts(self):
        """0/negative file and worker counts are refused before any work.

        ``generate_files(num_files=0)`` used to succeed, leaving the scale
        benchmark to pick its timed query with ``random.choice`` over an
        empty listing (IndexError) and to divide import time by nothing;
        ``num_files=-1`` failed only as a misleading short-write count.
        ``jobs=0``/negative reached the pool as ``max_workers must be
        greater than 0`` and was silently degraded to a serial run by the
        pool-fallback path, so a run asking for workers timed serial
        generation as pool generation. The DB-size helper divided by
        1024*1024 but was named as MB: 1 MiB read as 1.0 MB, understating
        the SI megabyte figure by ~4.9%.
        """
        from benchmarks.benchmark_scale import db_size_mib
        from benchmarks.generate_data import generate_files

        for bad_files in (0, -1):
            with self.subTest(num_files=bad_files), tempfile.TemporaryDirectory() as work:
                with self.assertRaisesRegex(ValueError, "num_files must be at least 1"):
                    generate_files(data_dir=os.path.join(work, "data"), num_files=bad_files)

        for bad_jobs in (0, -3):
            with self.subTest(jobs=bad_jobs), tempfile.TemporaryDirectory() as work:
                with self.assertRaisesRegex(ValueError, "jobs must be at least 1"):
                    generate_files(
                        data_dir=os.path.join(work, "data"), num_files=5, jobs=bad_jobs, seed=1
                    )

        # MiB, not MB: exactly 1 MiB of file is 1.0 here.
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(b"x" * (1024 * 1024))
            mib_path = handle.name
        self.addCleanup(os.remove, mib_path)
        self.assertEqual(db_size_mib(mib_path), 1.0)
        self.assertEqual(db_size_mib(mib_path + ".missing"), 0.0)

    def test_import_rate_refuses_an_overflowing_quotient(self):
        """A denormal-tiny elapsed overflows ``num_files / t`` to inf.

        The elapsed guard alone (``t > 0`` and finite) passes a
        subnormal ``t`` such as ``5e-324``, and ``5 / 5e-324`` is
        ``inf`` in binary floating point -- printed as ``inf files/s``
        beside an import time the script refused to call unmeasurable.
        The thin-client ``avg_ms`` quotient in the same script already
        refuses a non-finite result; the import rate must refuse it
        too rather than publish an infinite rate over a clock that
        cannot measure the run.
        """
        from benchmarks.benchmark_scale import _import_rate_files_per_second

        self.assertEqual(_import_rate_files_per_second(1000, 2.0), 500.0)
        for elapsed in (5e-324, 1e-320):
            with self.subTest(elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, "import timing is not measurable"):
                    _import_rate_files_per_second(5, elapsed)
        # An int elapsed is measurable (only its bool twin refuses,
        # below), and 2**53 is the largest exact float64 integer:
        # magnitudes past it refuse as "not measurable", never by a
        # float()/OverflowError leak from the conversion.
        self.assertEqual(_import_rate_files_per_second(5, 1), 5.0)
        self.assertEqual(_import_rate_files_per_second(2**53, 2**53), 1.0)
        for num_files, elapsed in ((2**53 + 1, 1), (1, 2**53 + 1), (10**400, 1), (5, 10**400)):
            with self.subTest(num_files=num_files, elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, "import timing is not measurable"):
                    _import_rate_files_per_second(num_files, elapsed)
        # The inputs refuse too, not only an overflowing quotient:
        # ``5 / inf`` is the finite 0.0 and ``5 / -1.0`` a finite -5.0,
        # both printable figures over a clock that cannot measure the
        # run; ``5 / 0.0`` raised a bare ZeroDivisionError instead of
        # the named refusal, and ``True``/``0`` file counts passed the
        # old finite check.
        for num_files, elapsed in (
            (5, float("inf")),
            (5, float("nan")),
            (5, -1.0),
            (5, 0.0),
            (5, True),
            (0, 1.0),
            (-5, 1.0),
            (True, 1.0),
            # An int elapsed of 1 second is measurable (True's int twin
            # is not, above); a bool num_files of False is 0 files.
            (5, False),
            (False, 1.0),
        ):
            with self.subTest(num_files=num_files, elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, "import timing is not measurable"):
                    _import_rate_files_per_second(num_files, elapsed)

    def test_generation_refuses_a_workload_it_did_not_create(self):
        """A foreign .asm in the data dir is timed too; refuse it up front.

        ``generate_files`` writes exactly ``num_files`` files and callers
        divide import time by that number.  A pre-existing file would make
        the timed corpus larger than the named one (files/s understated),
        and a short write would time a smaller corpus under its name.
        """
        import concurrent.futures
        import io
        from contextlib import redirect_stderr

        from benchmarks.generate_data import generate_files

        with tempfile.TemporaryDirectory() as tmp_dir:
            with open(os.path.join(tmp_dir, "user.asm"), "w", encoding="utf-8") as handle:
                handle.write("ret\n")
            with self.assertRaisesRegex(ValueError, "already holds"):
                generate_files(data_dir=tmp_dir, num_files=5, seed=1)

        with tempfile.TemporaryDirectory() as tmp_dir:

            class _BoomPool(concurrent.futures.ProcessPoolExecutor):
                # pylint: disable=super-init-not-called  # raising is the point
                def __init__(self, *a, **kw):
                    raise OSError("planted: pool unavailable")

            # The pool fallback must say so: a serial run read as the
            # pool's cost is a verdict about the wrong code path.
            err = io.StringIO()
            with (
                patch.object(concurrent.futures, "ProcessPoolExecutor", _BoomPool),
                redirect_stderr(err),
            ):
                generate_files(data_dir=tmp_dir, num_files=5, jobs=2, seed=1)
            self.assertIn("process pool unavailable", err.getvalue())
            self.assertEqual(len(os.listdir(tmp_dir)), 5)

    def test_generation_seeded_output_ignores_scheduling(self):
        """Seeded generation is per-file, not a race on the module RNG.

        _generate_one used to random.seed(seed + index) the
        process-wide generator and draw every block from it.  Pool
        workers are processes, but the serial fallback and any threaded
        caller share that one generator without a lock in one process:
        two builders racing it interleave draws, so seeded output
        depended on scheduling and two generate_files calls into one
        directory interleaved sweep/write/count (one reporting
        wrote 19, expected 20).  The per-file stream plus the
        directory lock make both orders byte-identical to the serial
        seeded run, and the atomic publish leaves no truncated or temp
        .asm behind.
        """
        from benchmarks.generate_data import _generate_one, generate_files

        with tempfile.TemporaryDirectory() as work:
            serial_dir = os.path.join(work, "serial")
            threaded_dir = os.path.join(work, "threaded")
            generate_files(data_dir=serial_dir, num_files=20, jobs=1, seed=7)

            # Same seeded files built concurrently in threads.
            os.makedirs(threaded_dir)
            args = [(f"generated_func_{i:04d}", i, 20, threaded_dir, 7) for i in range(20)]
            barrier = threading.Barrier(20)
            errors: list[BaseException] = []
            errors_lock = threading.Lock()

            def build_one(one_arg) -> None:
                try:
                    # Barrier.wait raises BrokenBarrierError on timeout
                    # (fail-closed) and returns the party index, so the
                    # bare call needs no bool check.
                    barrier.wait(timeout=30)
                    _generate_one(one_arg)
                except BaseException as exc:
                    with errors_lock:
                        errors.append(exc)

            workers = [threading.Thread(target=build_one, args=(a,)) for a in args]
            for worker in workers:
                worker.start()
            # Join every worker before asserting: asserting inside this
            # loop would abort on the first stuck thread and leave the
            # rest running into the file comparisons below.
            for worker in workers:
                worker.join(timeout=60)
            for worker in workers:
                self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])
            for name in sorted(os.listdir(serial_dir)):
                with open(os.path.join(serial_dir, name), encoding="utf-8") as handle:
                    expected = handle.read()
                with open(os.path.join(threaded_dir, name), encoding="utf-8") as handle:
                    self.assertEqual(handle.read(), expected, name)
            # Atomic publish: no temp files survive a completed build.
            self.assertEqual([n for n in os.listdir(threaded_dir) if n.endswith(".tmp")], [])

            # Two whole generations into one directory serialize on the
            # directory lock instead of interleaving sweep/write/count.
            shared_dir = os.path.join(work, "shared")
            gen_errors: list[BaseException] = []
            gen_lock = threading.Lock()

            def generate() -> None:
                try:
                    generate_files(data_dir=shared_dir, num_files=20, jobs=1, seed=7)
                except BaseException as exc:
                    with gen_lock:
                        gen_errors.append(exc)

            racers = [threading.Thread(target=generate) for _ in range(2)]
            for racer in racers:
                racer.start()
            for racer in racers:
                racer.join(timeout=60)
            for racer in racers:
                self.assertFalse(racer.is_alive())
            self.assertEqual(gen_errors, [])
            self.assertEqual(len(os.listdir(shared_dir)), 20)


if __name__ == "__main__":
    unittest.main()
