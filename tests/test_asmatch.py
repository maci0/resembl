"""Unit tests for the resembl core module."""

# pylint: disable=protected-access  # tests exercise private internals

import json
import os
import shutil
import struct
import tempfile
import threading
import unittest
from typing import ClassVar
from unittest.mock import patch

from rapidfuzz import fuzz
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.pool import QueuePool
from sqlmodel import Session, SQLModel, col, create_engine, select, text

from resembl import lsh as lsh_module
from resembl.core import (
    code_create_minhash,
    code_tokenize,
    db_clean,
    db_reindex,
    score_hybrid,
    snippet_add,
    snippet_add_batch,
    snippet_compare,
    snippet_delete,
    snippet_export,
    snippet_find_matches,
    snippet_get,
    snippet_list,
    snippet_name_add,
    snippet_name_remove,
    snippet_names_stream,
    snippet_prepare,
    string_checksum,
)
from resembl.diagnostics import (
    _random_snippet_rows,
    db_calculate_average_similarity,
    db_stats,
)
from resembl.lsh import index_build_lock
from resembl.models import (
    Snippet,
    minhash_jaccard,
    minhash_jaccard_batch,
    minhash_pack,
)
from tests import require_value
from tests.lock_probe import ReachedLock

DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(DATABASE_URL)


def _packed(values):
    """Pack *values* as a ``minhash_pack`` blob for hand-built lanes."""
    return b"RMLH" + struct.pack(">I", len(values)) + struct.pack(f">{len(values)}I", *values)


class _SharedEngineDBTest(unittest.TestCase):
    """Shared in-memory engine, emptied per test by DELETE, never DDL.

    The schema is created once for a module-shared engine; each test
    empties every table (child tables first, by reverse dependency
    order) instead of dropping and recreating it.  Measured at 6
    tables: drop+create costs ~2.0 ms per test versus ~0.14 ms for
    this cleanup, and isolation is unchanged -- every test still
    starts from empty tables (the same pattern as ``BaseDBTest`` in
    ``test_unicode_text``/``test_idempotency``).  Sequential runner
    only: SQLite ``:memory:`` with the default pool gives each
    connection its own private database, so concurrent sessions would
    race the DELETE cleanup; pytest-xdist workers are separate
    processes and do not share the engine.
    """

    # Precompiled DELETE statements (child tables first, by reverse
    # dependency order): tearDown runs per test, and rebuilding a
    # TextClause per table per test was repeat parse work on the
    # suite's hottest path. Table names are fixed by the ORM metadata,
    # never user input, so interpolating them stays sound here.
    _DELETE_REVERSED: ClassVar[list] = [
        sql_text(f"DELETE FROM {table.name}") for table in reversed(SQLModel.metadata.sorted_tables)
    ]

    @classmethod
    def setUpClass(cls) -> None:
        SQLModel.metadata.create_all(engine)

    def setUp(self):
        """Set up a clean database for each test."""
        self.session = Session(engine)

    def tearDown(self):
        """Clean up the database after each test."""
        self.session.close()
        with Session(engine) as session:
            for statement in self._DELETE_REVERSED:
                OrmSession.execute(session, statement)
            session.commit()


class TestResembl(_SharedEngineDBTest):
    """Tests for core snippet operations."""

    def test_add_and_get_snippet(self):
        """Test adding a snippet and retrieving it by its checksum."""
        name = "test_snippet"
        code = "MOV EAX, 1"
        checksum = string_checksum(code)

        snippet_add(self.session, name, code)

        retrieved = snippet_get(self.session, checksum)
        assert retrieved is not None
        self.assertIn(name, retrieved.name_list)
        self.assertEqual(retrieved.code, code)
        self.assertEqual(retrieved.checksum, checksum)

    def test_add_alias_to_existing_code(self):
        """Test that adding a snippet with identical code adds an alias."""
        name1 = "snippet_one"
        name2 = "snippet_two"
        code = "MOV EBX, 2"

        snippet_add(self.session, name1, code)
        result = snippet_add(self.session, name2, code)
        self.assertIsNotNone(result)

        # ``limit(2)`` keeps the verdict exact (0 or 2 rows both fail)
        # without materializing the whole table (code/minhash blobs
        # included) when the corpus grows past this fixture.
        snippets = self.session.exec(select(Snippet).limit(2)).all()
        self.assertEqual(len(snippets), 1)
        self.assertIn(name1, snippets[0].name_list)
        self.assertIn(name2, snippets[0].name_list)

    def test_normalization(self):
        """Test the normalization function."""
        code1 = "MOV EAX, [ESP+4] ; load first argument"
        code2 = "mov eax, [esp+4]"
        minhash1 = code_create_minhash(code1)
        minhash2 = code_create_minhash(code2)
        # Normalization must make these byte-identical, not merely close:
        # a drift to 0.99 would silently change every stored fingerprint.
        self.assertEqual(struct.pack(">d", minhash1.jaccard(minhash2)), struct.pack(">d", 1.0))
        self.assertEqual(code_tokenize(code1), code_tokenize(code2))

    def test_find_matches(self):
        """Test finding top matches for a query."""
        snippet1_name = "string_copy"
        snippet1_code = """
        string_copy:
            lodsb
            stosb
            test al, al
            jnz string_copy
        """
        snippet1_checksum = string_checksum(snippet1_code)
        snippet_add(self.session, snippet1_name, snippet1_code)

        snippet2_name = "sum_array"
        snippet2_code = """
        sum_loop:
            add eax, [esi]
            esi, 4
            dec ecx
            jnz sum_loop
        """
        snippet_add(self.session, snippet2_name, snippet2_code)

        query = """
        copy_loop:
            lodsb
            stosb
            test al, al
            jnz copy_loop
        """
        _num_candidates, matches = snippet_find_matches(self.session, query, top_n=1)

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0][0].checksum, snippet1_checksum)

    def test_large_and_unicode_snippets(self):
        """Ensure very large and unicode-heavy snippets are handled."""
        large_code = "\n".join(["MOV EAX, EBX"] * 1000)
        unicode_code = "MOV EAX, 1 ; π≈3.14"

        snippet_add(self.session, "big", large_code)
        snippet_add(self.session, "unicode", unicode_code)

        checksum_large = string_checksum(large_code)
        checksum_unicode = string_checksum(unicode_code)

        # IsNotNone alone would pass if the rows stored truncated or
        # mangled code under the right checksum; pin the round-trip.
        big = snippet_get(self.session, checksum_large)
        assert big is not None
        self.assertEqual(big.code, large_code)
        self.assertEqual(big.name_list, ["big"])
        uni = snippet_get(self.session, checksum_unicode)
        assert uni is not None
        self.assertEqual(uni.code, unicode_code)
        self.assertEqual(uni.name_list, ["unicode"])

    def test_find_no_matches(self):
        """Find returns no matches for an unmatched or empty query."""
        snippet_add(self.session, "test", "MOV EAX, 1")
        for query in ("JMP 0x42", ""):
            with self.subTest(query=query):
                num, matches = snippet_find_matches(self.session, query)
                # Zero matches must come from zero candidates, not from a
                # candidate set that was scored and then dropped.
                self.assertEqual(num, 0)
                self.assertEqual(matches, [])

    def test_add_empty_snippet(self):
        """Test that adding an empty snippet does nothing."""
        result = snippet_add(self.session, "empty", "")
        self.assertIsNone(result)
        self.assertIsNone(snippet_get(self.session, string_checksum("")))

    def test_get_by_name_not_found(self):
        """Test getting a snippet by a name that does not exist."""
        retrieved = Snippet.get_by_name(self.session, "non_existent")
        self.assertIsNone(retrieved)

    def test_get_tokens_no_normalize(self):
        """Test getting tokens without normalization."""
        tokens = code_tokenize("mov eax, 1", normalize=False)
        self.assertEqual(tokens, ["MOV", "EAX", "1"])

    def test_find_matches_no_candidates(self):
        """Test finding matches with no candidates."""
        _num, matches = snippet_find_matches(self.session, "MOV EAX, 1")
        self.assertEqual(len(matches), 0)

    def test_minhash_jaccard_batch_matches_per_blob(self):
        """Batch jaccard is bit-identical to repeated per-blob scoring."""
        m1 = code_create_minhash("MOV EAX, 1\nPUSH EBX")
        m2 = code_create_minhash("MOV EAX, 1\nPUSH ECX")
        m3 = code_create_minhash("XOR EAX, EAX ; RET")
        query = minhash_pack(m1)
        blobs = [minhash_pack(m1), minhash_pack(m2), minhash_pack(m3)]
        batch = minhash_jaccard_batch(query, blobs)
        per_blob = [minhash_jaccard(query, b) for b in blobs]
        # Bit compare, not ``==``: ``-0.0 == 0.0`` and a lane one ulp
        # off its scalar value both pass float equality, so a batch
        # lane with the wrong sign bit (or a rounded ratio) would
        # ship under this pin while the scalar bits diverge.
        self.assertEqual(
            [struct.pack(">d", value) for value in batch],
            [struct.pack(">d", value) for value in per_blob],
        )
        self.assertEqual(struct.pack(">d", batch[0]), struct.pack(">d", 1.0))  # exact match
        self.assertEqual(minhash_jaccard_batch(query, []), [])

    def test_minhash_jaccard_batch_bit_identical_at_odd_perm(self):
        """Batch lanes are bit-identical to scalar at a non-power-of-two count.

        The documented contract is bit-identical numpy results.  Compare
        float64 bit patterns explicitly so a reassociation landing one ULP
        away at an odd permutation count cannot hide.  Random lanes plus a
        short final chunk (7 blobs at chunk_size=3) exercise the vector
        reshape with spare lanes absent.
        """
        import random

        perm = 97
        rng = random.Random(97)
        query = _packed([rng.randrange(2**32) for _ in range(perm)])
        blobs = [_packed([rng.randrange(2**32) for _ in range(perm)]) for _ in range(7)]
        blobs[0] = query
        batch = minhash_jaccard_batch(query, blobs, chunk_size=3)
        expected = [minhash_jaccard(query, b) for b in blobs]
        self.assertEqual(len(batch), len(expected))
        for got, want in zip(batch, expected, strict=True):
            self.assertEqual(struct.pack(">d", got), struct.pack(">d", want))

    def test_minhash_jaccard_batch_bits_with_tied_interior_lanes(self):
        """Batch lanes equal scalar bits when most lanes tie (interior counts).

        Uniform random lanes almost never tie, so every count is 0 (or
        the full self-match): a lane form that reassociated, went
        float32, or rounded the ratio would still match those two
        endpoints bit-for-bit.  Small-domain lanes (values 0..3) force
        partial ties, so counts land strictly between 0 and ``perm`` at
        an odd permutation count -- the interior lanes where such a
        fault changes the float64 bits.  7 blobs at chunk_size=3 leaves
        a short final batch.  Oracle is the scalar ``minhash_jaccard``
        path, compared lane-by-lane as raw float64 bits (sign of zero
        included), never as a reducing checksum/mean.
        """
        import random
        from fractions import Fraction

        perm = 97
        rng = random.Random(11)
        query = _packed([rng.randrange(4) for _ in range(perm)])
        blobs = [_packed([rng.randrange(4) for _ in range(perm)]) for _ in range(7)]
        blobs[0] = query
        expected = [minhash_jaccard(query, b) for b in blobs]
        # Non-vacuity: interior lanes must exist and carry distinct
        # counts, else the bit compare below pins only 0.0/1.0.
        self.assertEqual(struct.pack(">d", expected[0]), struct.pack(">d", 1.0))
        interior = [v for v in expected if 0.0 < v < 1.0]
        self.assertGreaterEqual(len(interior), 5, f"tied lanes gave no interior counts: {expected}")
        self.assertGreater(
            len(set(interior)), 1, f"interior lanes collapsed to one count: {expected}"
        )
        batch = minhash_jaccard_batch(query, blobs, chunk_size=3)
        self.assertEqual(len(batch), len(expected))
        fmt = f">{perm}I"
        query_lanes = struct.unpack(fmt, query[8 : 8 + 4 * perm])
        for index, (got, want) in enumerate(zip(batch, expected, strict=True)):
            self.assertEqual(
                struct.pack(">d", got),
                struct.pack(">d", want),
                f"lane {index}: batch {got!r} != scalar {want!r}",
            )
            # Exact rational oracle: count/perm correctly rounded once.
            # The count comes from the integer lanes, never round(want*perm):
            # deriving it from the float under test makes the oracle agree
            # with any off-by-one count (want=11/97 derives 11 and passes
            # bit-for-bit), and round() round-trips through binary float
            # with banker's rounding on exact halves.
            count = sum(
                a == b
                for a, b in zip(
                    query_lanes,
                    struct.unpack(fmt, blobs[index][8 : 8 + 4 * perm]),
                    strict=True,
                )
            )
            self.assertEqual(
                struct.pack(">d", want), struct.pack(">d", float(Fraction(count, perm)))
            )

    def test_minhash_jaccard_batch_bits_at_uint32_lane_extremes(self):
        """Batch lanes equal scalar bits at 0 / 0xffffffff lane extremes.

        Random and small-domain lanes above never pin the uint32
        endpoints: a signed read of ``>u4`` (or a lane masked to
        signed width) maps ``0xffffffff`` to -1, so blobs differing
        only there would score as equal -- and blob 1 below differs
        from the query on exactly those extremes, giving an exact
        0.0 if read unsigned and a wrong interior count if signed.
        Blob 2 ties only on extremes (interior count), blob 3 ties
        nowhere. Oracle: scalar ``minhash_jaccard`` plus exact
        integer/Fraction counts, compared as float64 bits per lane,
        over a short final chunk (4 blobs at ``chunk_size=3``).
        """
        from fractions import Fraction

        perm = 97
        max_lane = 2**32 - 1
        query_lanes = [0] * 48 + [max_lane] * 49
        query = _packed(query_lanes)
        blobs_lanes = [
            list(query_lanes),  # identical at extremes: 1.0
            [max_lane] * 48 + [0] * 49,  # every lane differs: 0.0 unsigned
            [0] * 48 + [0] * 49,  # ties only the 48 zero lanes: 48/97
            [1] * 48 + [max_lane - 1] * 49,  # off-by-one extremes: 0.0
        ]
        blobs = [_packed(lanes) for lanes in blobs_lanes]
        expected = [minhash_jaccard(query, blob) for blob in blobs]
        # Bit compare against independently computed lanes: ``==``
        # cannot tell ``-0.0`` from ``+0.0`` (the zero-match lanes
        # below), and ``48 / 97`` here is the same binary-float
        # division the production counter performs -- pin it as its
        # correctly rounded ``float(Fraction(48, 97))`` bits instead.
        self.assertEqual(
            [struct.pack(">d", value) for value in expected],
            [struct.pack(">d", value) for value in (1.0, 0.0, float(Fraction(48, 97)), 0.0)],
        )
        batch = minhash_jaccard_batch(query, blobs, chunk_size=3)
        self.assertEqual(len(batch), len(expected))
        fmt = f">{perm}I"
        for index, (got, want) in enumerate(zip(batch, expected, strict=True)):
            self.assertEqual(
                struct.pack(">d", got),
                struct.pack(">d", want),
                f"lane {index}: batch {got!r} != scalar {want!r}",
            )
            count = sum(
                a == b
                for a, b in zip(
                    query_lanes,
                    struct.unpack(fmt, blobs[index][8 : 8 + 4 * perm]),
                    strict=True,
                )
            )
            self.assertEqual(
                struct.pack(">d", want), struct.pack(">d", float(Fraction(count, perm)))
            )
            if count == 0:
                self.assertEqual(struct.pack(">d", want), struct.pack(">d", 0.0))

    def test_minhash_jaccard_batch_refuses_malformed_in_later_chunk(self):
        """A malformed lane in chunk 2 refuses verbatim; no scored prefix ships.

        The sole-lane refusal pins drive each bad blob as the only lane
        (one chunk).  Production chunks at ``chunk_size`` blobs: a fault
        that scored and kept chunk 1, then raised (or returned the scored
        prefix) on the bad lane in chunk 2 would pass the sole-lane pins
        while shipping partial scores.  Genuine lanes fill chunk 1
        (``chunk_size=2``), the long blob opens chunk 2, and the scalar
        ``(type, message)`` refusal must match verbatim.  Every candidate
        before the bad lane is genuine, so the refusal proves the lanes
        were walked in input order across the chunk boundary, not merely
        that the bad blob is rejected in isolation.
        """
        query = _packed([10, 20, 30, 40])
        genuine = _packed([10, 99, 99, 99])
        long_blob = genuine + b"XX"

        def refusal(run):  # type: ignore[no-untyped-def]
            try:
                run()
            except ValueError as exc:
                return (type(exc).__name__, str(exc))
            return self.fail("malformed candidate in a later chunk was scored instead of refused")

        candidates = [genuine, genuine, long_blob, genuine]
        want = refusal(lambda: minhash_jaccard(query, long_blob))
        got = refusal(lambda: minhash_jaccard_batch(query, candidates, chunk_size=2))
        self.assertEqual(got, want)
        # Genuine lanes alone stay bit-exact beside the refusal.
        batch = minhash_jaccard_batch(query, [genuine, genuine], chunk_size=2)
        expected = [minhash_jaccard(query, genuine), minhash_jaccard(query, genuine)]
        self.assertEqual(len(batch), len(expected))
        for lane_got, lane_want in zip(batch, expected, strict=True):
            self.assertEqual(struct.pack(">d", lane_got), struct.pack(">d", lane_want))

    def test_minhash_jaccard_batch_rejects_non_packed_blob(self):
        """Batch jaccard rejects non-packed blobs instead of deserializing."""
        import pickle

        query = minhash_pack(code_create_minhash("MOV EAX, 1"))
        legacy = pickle.dumps(code_create_minhash("MOV EBX, 2"))
        packed = minhash_pack(code_create_minhash("MOV EAX, 1"))
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(query, [packed, legacy])

    def test_minhash_jaccard_batch_permutation_mismatch(self):
        """Batch jaccard rejects candidates with a different permutation count."""
        from resembl.minhash import MinHash

        small = MinHash(num_perm=64)
        small.update(b"x")
        query = minhash_pack(code_create_minhash("MOV EAX, 1"))
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(query, [minhash_pack(small)])

    def test_minhash_jaccard_scalar_permutation_mismatch(self):
        """Scalar jaccard rejects a perm-mismatched blob with the shared message.

        The batch sibling above pins the batch lane; the scalar path
        reaches the same ``require_same_num_perm`` guard only when both
        blobs are packed and unequal (identical blobs take the memcmp
        shortcut, unpacked blobs go through datasketch). A scalar path
        that dropped the guard would slice the 64-perm blob at 128
        lanes and silently score garbage instead of refusing.
        """
        from resembl.minhash import MinHash

        small = MinHash(num_perm=64)
        small.update(b"x")
        query = minhash_pack(code_create_minhash("MOV EAX, 1"))
        with self.assertRaisesRegex(ValueError, r"different permutation counts \(128 vs 64\)"):
            minhash_jaccard(query, minhash_pack(small))

    def test_find_crowded_candidates_matches_bruteforce(self):
        """find ranks a crowded candidate set identically to brute-force scoring.

        Sixty snippets share the query's exact token stream (so every one of
        them is an LSH candidate with jaccard 1.0) and fifty more share only
        the first shingle — admitted as candidates at threshold 0.0 (b=128,
        r=1: any single shared hash value counts).  The mixed jaccards make
        the early-exit path skip the Levenshtein computation for the low
        scorers; the returned top-n must still equal scoring every candidate.
        """
        # One batch insert, not 110 commits: the seed path is irrelevant to
        # what this test pins (candidate ranking), and snippet_add per row
        # dominated the suite's wall time for no coverage gain.
        snippet_add_batch(
            self.session,
            [
                require_value(
                    snippet_prepare(
                        f"crowd_{i}", f"mov eax, {i}\npush ebx\ncall 0x{i:x}\nadd eax, ebx\nret", 3
                    )
                )
                for i in range(60)
            ]
            + [
                require_value(snippet_prepare(f"far_{i}", f"mov eax, {i}\nret", 3))
                for i in range(50)
            ],
        )

        query = "mov eax, 999\npush ebx\ncall 0x3e7\nadd eax, ebx\nret"
        num, matches = snippet_find_matches(self.session, query, top_n=5, threshold=0.0)
        # The far snippets must actually be candidates, otherwise the test
        # would not exercise the crowded path.
        self.assertGreater(num, 60)

        query_packed = minhash_pack(code_create_minhash(query))
        # Column-narrowed fetch: the brute-force reference reads only
        # checksum/minhash/code, so hydrating full Snippet entities
        # (every column, ORM identity map) for 110 rows was pure
        # over-fetch; select the three columns the score loop uses.
        scored = []
        for checksum, packed_minhash, code in self.session.exec(
            select(Snippet.checksum, Snippet.minhash, Snippet.code)
        ).all():
            jaccard = minhash_jaccard(query_packed, packed_minhash)
            levenshtein = fuzz.ratio(query, code)
            scored.append((score_hybrid(jaccard, levenshtein), checksum))
        scored.sort(key=lambda t: -t[0])

        got = [m[0].checksum for m in matches]
        expected = [c for _, c in scored[:5]]
        self.assertEqual(sorted(got), sorted(expected))
        self.assertEqual(sorted(m[1] for m in matches), sorted(h for h, _ in scored[:5]))

    def test_find_matches_bruteforce_across_candidate_chunks(self):
        """find is chunk-independent: the shortlist never drops a top-n match.

        The candidate prefilter walks the LSH candidates in bounded chunks
        and keeps only those whose score upper bound can still reach the
        top-n.  A candidate set larger than one chunk, with both distinct
        and exactly tied bounds, must produce the same ranking as scoring
        every candidate: the shortlist may be a superset of the answer, but
        never a subset of it.
        """
        from resembl import core as core_module

        snippet_add_batch(
            self.session,
            [
                require_value(
                    snippet_prepare(
                        f"chunk_{i}", f"mov eax, {i}\npush ebx\ncall 0x{i:x}\nadd eax, ebx\nret", 3
                    )
                )
                for i in range(40)
            ]
            + [
                require_value(snippet_prepare(f"near_{i}", f"mov eax, {i}\npush ebx\nret", 3))
                for i in range(40)
            ],
        )

        query = "mov eax, 999\npush ebx\ncall 0x3e7\nadd eax, ebx\nret"
        brute = []
        query_packed = minhash_pack(code_create_minhash(query))
        # Column-narrowed fetch (see crowded-candidates above): the
        # brute-force reference reads only checksum/minhash/code.
        for checksum, packed_minhash, code in self.session.exec(
            select(Snippet.checksum, Snippet.minhash, Snippet.code)
        ).all():
            levenshtein = fuzz.ratio(query, code)
            brute.append(
                (
                    score_hybrid(minhash_jaccard(query_packed, packed_minhash), levenshtein),
                    checksum,
                )
            )
        brute.sort(key=lambda t: -t[0])
        expected = sorted(c for _, c in brute[:5])

        original = core_module._FIND_CANDIDATE_CHUNK
        try:
            for chunk_size in (1, 3, 7, original):
                core_module._FIND_CANDIDATE_CHUNK = chunk_size
                _, matches = snippet_find_matches(self.session, query, top_n=5, threshold=0.0)
                self.assertEqual(sorted(m[0].checksum for m in matches), expected, chunk_size)
        finally:
            core_module._FIND_CANDIDATE_CHUNK = original

    def test_find_candidate_jaccards_is_chunk_independent(self):
        """Jaccard scoring gives the same answer whatever the chunk size is.

        Candidates are Jaccard-scored in bounded chunks so a crowded band
        does not have to fit in memory; the chunking must not be observable
        in the result, and every candidate must be scored exactly once.
        """
        from resembl import core as core_module
        from resembl.core import _find_candidate_jaccards

        snippet_add_batch(
            self.session,
            [
                require_value(
                    snippet_prepare(
                        f"scored_{i}", f"mov eax, {i}\npush ebx\ncall 0x{i:x}\nadd eax, ebx\nret", 3
                    )
                )
                for i in range(60)
            ],
        )
        query = "mov eax, 999\npush ebx\ncall 0x3e7\nadd eax, ebx\nret"
        packed = minhash_pack(code_create_minhash(query))
        # Checksums only, in checksum order: snippet_list would rebuild
        # full Snippet objects (names parsed) just to drop all but the key.
        candidates = list(
            self.session.exec(select(Snippet.checksum).order_by(Snippet.checksum)).all()
        )

        original = core_module._FIND_CANDIDATE_CHUNK
        try:
            reference = None
            for chunk_size in (1, 5, 17, original):
                core_module._FIND_CANDIDATE_CHUNK = chunk_size
                keys, jaccards = _find_candidate_jaccards(self.session, candidates, packed, 128)
                self.assertEqual(keys, candidates)
                if reference is None:
                    reference = jaccards
                # Bits, not ``==``: ``-0.0 == 0.0`` hides a signed-zero
                # lane a chunk-size-dependent form could emit.
                self.assertEqual(
                    [struct.pack(">d", value) for value in jaccards],
                    [struct.pack(">d", value) for value in reference],
                )
        finally:
            core_module._FIND_CANDIDATE_CHUNK = original

    def test_find_candidate_jaccards_chunk_bits_match_scalar_per_candidate(self):
        """Chunked candidate lanes equal scalar bits per candidate, each once.

        Chunk-independence above compares chunk runs against each other
        (``==`` on floats): a form wrong the same way at every chunk
        size -- float32 lanes, a rounded ratio, a dropped candidate
        whose absence every chunk agrees on -- passes it.  Here every
        candidate is scored once per chunk size, the keys must be the
        input list exactly (no drop, duplicate or reorder), and each
        lane must match the scalar ``minhash_jaccard`` reference
        bit-for-bit.  Chunk sizes 1, 5, 17 leave short final batches
        (60 candidates); interior lanes must be present so the bit
        compare is not over only 0.0/1.0 endpoints.
        """
        import struct

        from resembl import core as core_module
        from resembl.core import _find_candidate_jaccards

        # Varied token streams: near-identical snippets all fingerprint
        # to jaccard 1.0 against any near query, pinning only endpoints.
        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
                + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
            )
            for i in range(60)
        ]
        snippet_add_batch(
            self.session,
            [
                require_value(snippet_prepare(f"bitlane_{i}", code, 3))
                for i, code in enumerate(codes)
            ],
        )
        query = codes[0]
        packed = minhash_pack(code_create_minhash(query))
        # Column-narrowed fetch in checksum order (the snippet_list
        # order the chunked path must preserve): only checksum + the
        # packed fingerprint are read below, so a second
        # snippet_list() scan re-fetched the same 60 rows to rebuild
        # the candidate list this fetch already carries.
        rows = list(
            self.session.exec(
                select(Snippet.checksum, Snippet.minhash).order_by(Snippet.checksum)
            ).all()
        )
        candidates = [key for key, _blob in rows]
        by_key = dict(rows)
        expected = [minhash_jaccard(packed, by_key[key]) for key in candidates]
        self.assertEqual(len(expected), len(candidates))
        self.assertTrue(
            any(0.0 < value < 1.0 for value in expected),
            f"no interior lane; bit compare would pin only endpoints: {expected}",
        )
        expected_bits = [struct.pack(">d", value) for value in expected]

        original = core_module._FIND_CANDIDATE_CHUNK
        try:
            for chunk_size in (1, 5, 17):
                with self.subTest(chunk_size=chunk_size):
                    core_module._FIND_CANDIDATE_CHUNK = chunk_size
                    keys, jaccards = _find_candidate_jaccards(self.session, candidates, packed, 128)
                    self.assertEqual(keys, candidates, "every candidate exactly once, in order")
                    self.assertEqual(
                        [struct.pack(">d", value) for value in jaccards],
                        expected_bits,
                        "chunked lanes differ from scalar bits",
                    )
        finally:
            core_module._FIND_CANDIDATE_CHUNK = original


class _IsolatedDBTest(_SharedEngineDBTest):
    """Per-test in-memory database on the shared engine.

    ``self.engine`` names the module engine so tests that build their
    own file databases from it keep referring to the same in-memory
    corpus the DELETE cleanup empties.
    """

    def setUp(self):
        """Set up a clean, in-memory database for each test."""
        super().setUp()
        self.engine = engine


class TestDBCoreFunctions(_IsolatedDBTest):
    """Tests for core database functions."""

    def test_db_reindex(self):
        """Test reindexing the database."""
        snippet_add(self.session, "test", "MOV EAX, 1")
        result = db_reindex(self.session)
        self.assertEqual(result["num_reindexed"], 1)

    def test_db_stats(self):
        """Test getting database statistics."""
        snippet_add(self.session, "test", "MOV EAX, 1")
        stats = db_stats(self.session)
        self.assertEqual(stats["num_snippets"], 1)

    def test_db_clean(self):
        """Cleaning drops the LSH index and vacuums; snippets survive.

        ``vacuum_success`` alone passes a clean that forgot
        ``lsh_index_clear``: the vacuum still succeeds over a stale
        bucket/meta index that later finds would trust as complete.
        """
        from resembl.core import lsh_index_build
        from resembl.models import LSHBucket, LSHMeta

        snippet_add(self.session, "test", "MOV EAX, 1")
        lsh_index_build(self.session, 0.5, 128)
        # ``limit(1)``: these verdicts need one row, not the whole table
        # materialized (bucket rows carry the band blob per row).
        self.assertTrue(
            self.session.exec(select(LSHBucket).limit(1)).first(), "index must exist first"
        )
        self.assertTrue(
            self.session.exec(select(LSHMeta).limit(1)).first(), "metastamp must exist first"
        )
        result = db_clean(self.session)
        self.assertTrue(result["vacuum_success"])
        self.assertIsNone(self.session.exec(select(LSHBucket).limit(1)).first())
        self.assertIsNone(self.session.exec(select(LSHMeta).limit(1)).first())
        # Clean drops the index, not the corpus. ``limit(2)`` keeps the
        # verdict exact (0 or 2 rows both fail) without materializing
        # the corpus, checksum column only.
        self.assertEqual(len(self.session.exec(select(Snippet.checksum).limit(2)).all()), 1)

    def test_db_clean_waits_for_a_running_index_rebuild(self):
        """A clean must not interleave with a rebuild of the same index.

        ``db_clean`` drops every ``lsh_bucket`` row, so one landing between a
        rebuild's own clear and its final ``lsh_meta`` stamp deletes rows the
        rebuild already inserted, and the rebuild then advertises a complete
        index over the holes.  It therefore runs under the same per-database
        lock ``db_reindex`` takes: while a rebuild holds it, the clean blocks
        and only proceeds once the rebuild is done.
        """
        snippet_add(self.session, "test", "MOV EAX, 1")
        cleaned = threading.Event()
        errors: list[BaseException] = []
        # A file-backed database of this test's own: the default pool for
        # ``:memory:`` hands every thread its own private (empty) database, so
        # the worker would clean a database the test never wrote to.
        tmp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_dir, True)
        engine = create_engine(f"sqlite:///{os.path.join(tmp_dir, 'clean.db')}")
        self.addCleanup(engine.dispose)
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        self.addCleanup(session.close)

        def run_clean() -> None:
            try:
                db_clean(Session(engine))
            except BaseException as exc:
                errors.append(exc)
            finally:
                cleaned.set()

        key = os.path.realpath(os.path.join(tmp_dir, "clean.db"))
        worker: threading.Thread | None = None

        def _join_worker() -> None:
            # Join before the dispose/rmtree cleanups (registered above,
            # run LIFO after this one): a failed probe wait above must
            # not orphan the worker onto a disposed engine and a removed
            # directory, where it would keep cleaning concurrently with
            # the next test. Bounded so a stuck clean fails, not hangs.
            if worker is not None:
                worker.join(timeout=30)
                self.assertFalse(worker.is_alive(), "clean worker never finished")

        self.addCleanup(_join_worker)
        with index_build_lock(session):
            probe = ReachedLock(lsh_module._BUILD_LOCKS[key])
            with patch.dict(lsh_module._BUILD_LOCKS, {key: probe}):
                worker = threading.Thread(target=run_clean, daemon=True)
                worker.start()
                # The clean has reached the lock this thread holds, so it
                # cannot have passed it; one that skipped the lock never arrives.
                self.assertTrue(probe.reached.wait(timeout=30))
                self.assertFalse(cleaned.is_set())
        self.assertTrue(cleaned.wait(timeout=30))
        _join_worker()
        self.assertEqual(errors, [])
        # The index really was wiped, once the rebuild slot was free.
        self.assertEqual(
            OrmSession.execute(session, text("SELECT COUNT(*) FROM lsh_bucket")).one()[0], 0
        )

    def test_db_clean_waits_across_engines_of_the_same_file(self):
        """Two engines over one SQLite file must share the rebuild fence."""
        for relative in (False, True):
            with self.subTest(relative=relative):
                with tempfile.TemporaryDirectory(dir=os.getcwd()) as directory:
                    url = f"sqlite:///{os.path.join(directory, 'shared.db')}"
                    builder = create_engine(url)
                    cleaner_path = os.path.join(directory, "shared.db")
                    if relative:
                        cleaner_path = os.path.relpath(cleaner_path)
                    cleaner = create_engine(f"sqlite:///{cleaner_path}")
                    cleaned = threading.Event()
                    started = threading.Event()
                    errors: list[BaseException] = []
                    results: list[dict] = []

                    def run_clean(engine, starting, output, failures, completed) -> None:
                        try:
                            with Session(engine) as session:
                                starting.set()
                                output.append(db_clean(session))
                        except BaseException as exc:
                            failures.append(exc)
                        finally:
                            completed.set()

                    worker: threading.Thread | None = None
                    try:
                        SQLModel.metadata.create_all(builder)
                        with Session(builder) as session:
                            snippet_add(session, "fixture", "MOV EAX, 1\nRET")
                            candidates, _matches = snippet_find_matches(session, "MOV EAX, 1\nRET")
                            self.assertGreater(candidates, 0)
                            session.rollback()
                            key = os.path.realpath(os.path.join(directory, "shared.db"))
                            with index_build_lock(session):
                                probe = ReachedLock(lsh_module._BUILD_LOCKS[key])
                                with patch.dict(lsh_module._BUILD_LOCKS, {key: probe}):
                                    worker = threading.Thread(
                                        target=run_clean,
                                        args=(cleaner, started, results, errors, cleaned),
                                        daemon=True,
                                    )
                                    worker.start()
                                    # Reached under the other engine's path spelling,
                                    # so it is the same fence and still held here.
                                    self.assertTrue(probe.reached.wait(timeout=30))
                                    finished_while_locked = cleaned.is_set()
                            worker.join(timeout=30)
                            self.assertFalse(worker.is_alive())
                            self.assertEqual(errors, [])
                            self.assertTrue(results[0]["vacuum_success"])
                            self.assertEqual(
                                OrmSession.execute(
                                    session, text("SELECT COUNT(*) FROM lsh_bucket")
                                ).scalar(),
                                0,
                            )
                            self.assertFalse(
                                finished_while_locked,
                                "clean dropped rows while another engine held the rebuild fence",
                            )
                    finally:
                        # Join before dispose (see the first clean-waits
                        # test): a failed probe wait must not orphan the
                        # worker onto disposed engines / a removed dir.
                        if worker is not None:
                            worker.join(timeout=30)
                        cleaner.dispose()
                        builder.dispose()

    def test_shared_memory_clean_waits_without_blocking_an_independent_file(self):
        """Filename-less shared databases need one fence; separate files keep theirs."""
        scratch = os.path.join(os.path.dirname(__file__), "..", ".scratch")
        os.makedirs(scratch, exist_ok=True)
        for shared_memory in (True, False):
            with self.subTest(shared_memory=shared_memory):
                with tempfile.TemporaryDirectory(dir=scratch) as directory:
                    if shared_memory:
                        builder_url = (
                            f"sqlite:///file:{os.path.basename(directory)}"
                            "?mode=memory&cache=shared&uri=true"
                        )
                        cleaner_url = builder_url
                    else:
                        builder_url = f"sqlite:///{os.path.join(directory, 'builder.db')}"
                        cleaner_url = f"sqlite:///{os.path.join(directory, 'cleaner.db')}"
                    builder = create_engine(
                        builder_url, poolclass=QueuePool, connect_args={"check_same_thread": False}
                    )
                    cleaner = create_engine(
                        cleaner_url, poolclass=QueuePool, connect_args={"check_same_thread": False}
                    )
                    started, cleaned = threading.Event(), threading.Event()
                    errors: list[BaseException] = []

                    def run_clean(cleaning_engine, starting, failures, completed) -> None:
                        """Clean through the other engine and signal its outcome."""
                        try:
                            with Session(cleaning_engine) as cleaning_session:
                                starting.set()
                                db_clean(cleaning_session)
                        except BaseException as error:
                            failures.append(error)
                        finally:
                            completed.set()

                    worker: threading.Thread | None = None
                    try:
                        for candidate in ((builder,) if shared_memory else (builder, cleaner)):
                            SQLModel.metadata.create_all(candidate)
                            with Session(candidate) as seed:
                                snippet_add(seed, "fixture", "MOV EAX, 1\nRET")
                                candidates, _matches = snippet_find_matches(seed, "MOV EAX, 1\nRET")
                                self.assertGreater(candidates, 0)
                        with Session(builder) as session:
                            before = OrmSession.execute(
                                session, text("SELECT COUNT(*) FROM lsh_bucket")
                            ).scalar()
                            self.assertGreater(require_value(before), 0)
                            session.rollback()
                            # The barrier key index_build_lock uses for this
                            # session: the SQLite filename for a file
                            # database, one shared ("sqlite", None) key for
                            # filename-less ones (shared-memory included).
                            # Probing it proves the cleaner reached the
                            # fence, so the verdict below never rests on a
                            # timed wait: the shared case waits for arrival,
                            # the independent case waits for completion.
                            probe_key = ("sqlite", None)
                            for _seq, name, filename in (
                                session.connection().exec_driver_sql("PRAGMA database_list").all()
                            ):
                                if name == "main" and filename:
                                    probe_key = os.path.realpath(filename)
                                    break
                            session.rollback()
                            with index_build_lock(session):
                                probe = ReachedLock(lsh_module._BUILD_LOCKS[probe_key])
                                with patch.dict(lsh_module._BUILD_LOCKS, {probe_key: probe}):
                                    worker = threading.Thread(
                                        target=run_clean,
                                        args=(cleaner, started, errors, cleaned),
                                        daemon=True,
                                    )
                                    worker.start()
                                    self.assertTrue(started.wait(timeout=5))
                                    if shared_memory:
                                        # The clean has reached the held
                                        # fence, so it cannot have passed it;
                                        # a clean that skipped the lock
                                        # never arrives and fails here.
                                        self.assertTrue(probe.reached.wait(timeout=30))
                                        finished_inside = cleaned.is_set()
                                    else:
                                        finished_inside = cleaned.wait(timeout=30)
                                    protected = OrmSession.execute(
                                        session, text("SELECT COUNT(*) FROM lsh_bucket")
                                    ).scalar()
                                    session.rollback()
                            worker.join(timeout=30)
                            self.assertFalse(worker.is_alive())
                            self.assertEqual(errors, [])
                            self.assertTrue(cleaned.is_set())
                            self.assertEqual(finished_inside, not shared_memory)
                            self.assertEqual(protected, before)
                        with Session(cleaner) as session:
                            self.assertEqual(
                                OrmSession.execute(
                                    session, text("SELECT COUNT(*) FROM lsh_bucket")
                                ).scalar(),
                                0,
                            )
                    finally:
                        # Join before dispose (see the first clean-waits
                        # test): a failed started/probe wait must not
                        # orphan the worker onto disposed engines.
                        if worker is not None:
                            worker.join(timeout=30)
                        cleaner.dispose()
                        builder.dispose()

    def test_db_reindex_empty_db(self):
        """Test reindexing an empty database."""
        result = db_reindex(self.session)
        self.assertEqual(result["num_reindexed"], 0)

    def test_db_stats_empty_db(self):
        """Test getting stats for an empty database."""
        stats = db_stats(self.session)
        self.assertEqual(stats["num_snippets"], 0)

    def test_avg_similarity_bit_identical_to_scalar_mean_at_odd_perm(self):
        """Vector mean is bit-identical to the scalar pairwise mean.

        ``db_calculate_average_similarity`` accumulates integer equality
        counts and divides once, explicitly so the result does not depend
        on numpy's blocked float reduction at non-power-of-two counts.
        Snippets are stored with a 97-permutation fingerprint (inserted
        directly, as ``snippet_add`` would use the default count) and the
        result must equal, bit-for-bit, the exact rational mean of the
        per-pair equality counts, counted directly as integers.
        """
        import random
        import struct
        from fractions import Fraction

        from resembl.minhash import MinHash

        rng = random.Random(97)
        perm = 97
        blobs = []
        for i in range(6):
            values = [rng.randrange(2**32) for _ in range(perm)]
            fingerprint = MinHash(hashvalues=values)
            blob = minhash_pack(fingerprint)
            blobs.append(blob)
            OrmSession.execute(
                self.session,
                text(
                    "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                    "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
                ),
                {
                    "checksum": f"{i:064x}",
                    "names": json.dumps([f"fn_{i}"]),
                    "code": f"MOV EAX, {i}\nRET",
                    "minhash": blob,
                    "tags": "[]",
                    "collection": None,
                },
            )
        self.session.commit()

        # Integer oracle: count equal uint32 positions directly, mirroring
        # the production integer accumulation.  Reconstructing counts via
        # ``round(minhash_jaccard(...) * perm)`` round-trips through a
        # binary float (banker's rounding on exact halves) and could mask
        # a one-count drift the bit-identical assertion exists to catch.
        total = 0
        pairs = 0
        # Hoist the format (fixed for this perm) out of the per-blob unpack.
        fmt = f">{perm}I"
        unpacked = [struct.unpack(fmt, blob[8 : 8 + 4 * perm]) for blob in blobs]
        for i, values_i in enumerate(unpacked):
            for values_j in unpacked[i + 1 :]:
                total += sum(a == b for a, b in zip(values_i, values_j, strict=True))
                pairs += 1
        # Exact rational oracle, not total/(perm*pairs): int/int division
        # is correctly rounded today, but spelling the Fraction states the
        # contract (one correctly-rounded int/int -> float64) and cannot
        # silently become a truncating or float32 division.
        expected = float(Fraction(total, perm * pairs))

        got = db_calculate_average_similarity(self.session)
        self.assertEqual(struct.pack(">d", got), struct.pack(">d", expected))

    def test_avg_similarity_bits_at_odd_perm_with_tied_lanes(self):
        """Vector all-pairs mean bits equal exact rational at perm 97, tied lanes.

        Random uint32 lanes almost never tie, so every pair count is near
        zero and a one-count drift in the numpy lane reduction could hide
        behind the same rounded float at other shapes.  Small-domain lanes
        (values 0..3, plus all-zero/all-one rows) force many ties and
        widely spread counts; a short 8-row corpus exercises pairs where
        the vector rows overlap partially.  The oracle is the exact
        integer/Fraction mean, compared as float64 bits, sign included.
        """
        import random
        import struct
        from fractions import Fraction

        rng = random.Random(7)
        perm = 97
        fmt = f">{perm}I"
        blobs = []
        for i in range(8):
            values = [rng.randrange(4) for _ in range(perm)]
            if i == 0:
                values = [0] * perm  # identical to row 1: a 1.0 pair
            elif i == 1:
                values = [0] * perm
            elif i == 2:
                values = [1] * perm  # disjoint from rows 0/1: 0.0 pairs
            blob = b"RMLH" + struct.pack(">I", perm) + struct.pack(fmt, *values)
            blobs.append(blob)
            self.session.add(
                Snippet(
                    checksum=f"{i:064x}",
                    names=json.dumps([f"tied_{i}"]),
                    code=f"MOV EAX, {i}\nRET",
                    minhash=blob,
                    tags="[]",
                    collection=None,
                )
            )
        self.session.commit()
        unpacked = [struct.unpack(fmt, blob[8 : 8 + 4 * perm]) for blob in blobs]
        total = sum(
            sum(a == b for a, b in zip(left, right, strict=True))
            for i, left in enumerate(unpacked)
            for right in unpacked[i + 1 :]
        )
        n_blobs = len(blobs)
        expected = float(Fraction(total, perm * (n_blobs * (n_blobs - 1) // 2)))
        self.assertNotIn(expected, (0.0, 1.0))
        got = db_calculate_average_similarity(self.session, sample_size=1000)
        self.assertEqual(struct.pack(">d", got), struct.pack(">d", expected))

    def test_minhash_object_jaccard_lanes_match_scalar_count_bits(self):
        """Object MinHash lane bits equal the scalar equality count.

        ``MinHash.jaccard`` counts equal lanes over either a numpy
        ``count_nonzero`` reduction or the pure-Python oracle loop and
        divides once. At odd permutation counts (1, 97) a float32 or
        blocked reduction would round the quotient differently, so
        compare the float64 bits (``struct.pack``) against
        ``float(Fraction(count, perm))`` with the count taken by direct
        integer comparison -- never via a float round-trip. Small-domain
        lanes force ties so a one-lane drift moves the quotient at 97.
        """
        import random
        from fractions import Fraction

        from resembl.minhash import MinHash

        rng = random.Random(11)
        for perm in (1, 97, 128):
            with self.subTest(perm=perm):
                left_values = [rng.randrange(4) for _ in range(perm)]
                right_values = [rng.randrange(4) for _ in range(perm)]
                left = MinHash(hashvalues=left_values)
                right = MinHash(hashvalues=right_values)
                count = sum(a == b for a, b in zip(left_values, right_values, strict=True))
                self.assertTrue(0 < count < perm or perm == 1)
                expected = float(Fraction(count, perm))
                self.assertEqual(
                    struct.pack(">d", left.jaccard(right)),
                    struct.pack(">d", expected),
                )
                self.assertEqual(
                    struct.pack(">d", right.jaccard(left)),
                    struct.pack(">d", expected),
                )


class TestSnippetCoreFunctions(_IsolatedDBTest):
    """Tests for core snippet functions."""

    def test_snippet_name_add(self):
        """Test adding a name to a snippet."""
        snippet = snippet_add(self.session, "test", "MOV EAX, 1")
        assert snippet is not None
        snippet_name_add(self.session, snippet.checksum, "new_name")
        retrieved = require_value(snippet_get(self.session, snippet.checksum))
        self.assertIn("new_name", retrieved.name_list)

    def test_snippet_name_remove(self):
        """Test removing a name from a snippet."""
        snippet = snippet_add(self.session, "test", "MOV EAX, 1")
        assert snippet is not None
        snippet_add(self.session, "test2", "MOV EAX, 1")
        snippet_name_remove(self.session, snippet.checksum, "test")
        retrieved = require_value(snippet_get(self.session, snippet.checksum))
        self.assertNotIn("test", retrieved.name_list)

    def test_snippet_delete(self):
        """Test deleting a snippet."""
        snippet = snippet_add(self.session, "test", "MOV EAX, 1")
        assert snippet is not None
        snippet_delete(self.session, snippet.checksum)
        retrieved = snippet_get(self.session, snippet.checksum)
        self.assertIsNone(retrieved)

    def test_snippet_compare(self):
        """Comparing two snippets pins the exact metrics, not key presence.

        Both codes normalize to the same token stream, so Jaccard is
        1.0 and CFG similarity 1.0; Levenshtein on the raw code is
        90.0, hybrid is 0.4*100 + 0.6*90 = 94.0, and all 3 normalized
        tokens are shared.  Key-presence alone passed a compare that
        returned zeros or swapped its metrics.
        """
        s1 = snippet_add(self.session, "s1", "MOV EAX, 1")
        s2 = snippet_add(self.session, "s2", "MOV EAX, 2")
        assert s1 is not None
        assert s2 is not None
        result = snippet_compare(self.session, s1.checksum, s2.checksum)
        self.assertIsNotNone(result)
        assert result is not None  # narrow for the type checker
        self.assertEqual(result["snippet1"]["checksum"], s1.checksum)
        self.assertEqual(result["snippet2"]["checksum"], s2.checksum)
        self.assertEqual(result["snippet1"]["names"], ["s1"])
        self.assertEqual(result["snippet2"]["names"], ["s2"])
        comp = result["comparison"]
        # Bit compares, not ``==``: a one-ulp weighted-sum drift
        # (``0.4*100 + 0.6*90`` regrouped) still reads 94.0-adjacent
        # under tolerance-free-looking equality only by accident of
        # rounding, and ``-0.0`` reads as these exact endpoints.
        self.assertEqual(struct.pack(">d", comp["jaccard_similarity"]), struct.pack(">d", 1.0))
        self.assertEqual(struct.pack(">d", comp["levenshtein_score"]), struct.pack(">d", 90.0))
        self.assertEqual(struct.pack(">d", comp["hybrid_score"]), struct.pack(">d", 94.0))
        self.assertEqual(struct.pack(">d", comp["cfg_similarity"]), struct.pack(">d", 1.0))
        self.assertEqual(comp["shared_normalized_tokens"], 3)

    def test_snippet_list(self):
        """Test listing snippets."""
        snippet_add(self.session, "test1", "MOV EAX, 1")
        snippet_add(self.session, "test2", "MOV EAX, 2")
        snippets = snippet_list(self.session)
        self.assertEqual(len(snippets), 2)
        snippets = snippet_list(self.session, start=1, end=2)
        self.assertEqual(len(snippets), 1)

    def test_snippet_list_negative_start_is_empty_window(self):
        """A negative start lies before the first row, so the window is empty.

        SQLite reads ``OFFSET -1`` as 0, so without a guard the window
        returned every row from the start instead of no rows.
        """
        snippet_add(self.session, "test1", "MOV EAX, 1")
        snippet_add(self.session, "test2", "MOV EAX, 2")
        self.assertEqual(snippet_list(self.session, start=-1, end=2), [])
        self.assertEqual(snippet_list(self.session, start=-5), [])

    def test_snippet_names_stream(self):
        """snippet_names_stream yields (checksum, names) across batch boundaries."""
        snippet_add_batch(
            self.session,
            [require_value(snippet_prepare(f"n_{i}", f"MOV EAX, {i}", 3)) for i in range(2500)],
        )
        batches = list(snippet_names_stream(self.session, batch_size=1000))
        self.assertEqual(len(batches), 3)  # 1000 + 1000 + 500
        self.assertEqual(sum(len(b) for b in batches), 2500)
        pairs = [pair for batch in batches for pair in batch]
        checksums = [c for c, _ in pairs]
        self.assertEqual(len(checksums), 2500)
        self.assertEqual(len(set(checksums)), 2500)  # unique, no dupes/omissions
        all_names = {name for _, raw in pairs for name in json.loads(raw)}
        self.assertEqual(all_names, {f"n_{i}" for i in range(2500)})

    def test_snippet_collection_names_stream(self):
        """snippet_collection_names_stream yields only that collection's rows."""
        from resembl.core import collection_create, snippet_collection_names_stream

        collection_create(self.session, "col")
        prepared = [
            require_value(snippet_prepare(f"in_{i}", f"MOV R{i}, {i}", 3)) for i in range(50)
        ]
        snippet_add_batch(self.session, prepared)
        # One bulk UPDATE instead of a ``collection_add_snippet`` per row:
        # that helper commits (and re-fetches the collection + snippet)
        # per call, so the loop paid 50 commits for a fixture whose only
        # verdict is which rows the stream yields -- measured ~50 ms vs
        # ~1 ms for the single statement on this 50-row seed. The
        # ``collection`` column written is the same name
        # ``collection_create`` normalized above (``"col"`` is already
        # NFC), so the stream below reads identical rows.
        from sqlalchemy import update as _sa_update

        checksums = [checksum for checksum, _name, _code, _minhash in prepared]
        self.session.exec(
            _sa_update(Snippet).where(col(Snippet.checksum).in_(checksums)).values(collection="col")
        )
        self.session.commit()
        snippet_add_batch(
            self.session,
            [require_value(snippet_prepare(f"out_{i}", f"XOR R{i}, {i}", 3)) for i in range(20)],
        )

        batches = list(snippet_collection_names_stream(self.session, "col", batch_size=20))
        self.assertEqual(len(batches), 3)  # 20 + 20 + 10
        pairs = [pair for batch in batches for pair in batch]
        checksums = [c for c, _ in pairs]
        self.assertEqual(len(checksums), 50)
        self.assertEqual(len(set(checksums)), 50)  # keyset pagination, no dupes/omissions
        all_names = {name for _, raw in pairs for name in json.loads(raw)}
        self.assertEqual(all_names, {f"in_{i}" for i in range(50)})
        # An unknown collection yields nothing.
        self.assertEqual(list(snippet_collection_names_stream(self.session, "nope")), [])

    def test_snippet_export(self):
        """Test exporting snippets."""
        snippet_add(self.session, "test", "MOV EAX, 1")
        with tempfile.TemporaryDirectory() as temp_dir:
            result = snippet_export(self.session, temp_dir)
            self.assertEqual(result["num_exported"], 1)
            self.assertTrue(os.path.exists(os.path.join(temp_dir, "test.asm")))

    def test_get_average_similarity(self):
        """Test getting the average similarity."""
        snippet_add(self.session, "s1", "MOV EAX, 1")
        snippet_add(self.session, "s2", "MOV EAX, 2")
        similarity = db_calculate_average_similarity(self.session)
        # Both normalize to the same token stream, so the sole pair has
        # Jaccard 1.0; a broken pairwise mean would not be caught by a
        # type-only assertion. Bits, not ``==`` (``-0.0 == 0.0``).
        assert similarity is not None
        self.assertEqual(struct.pack(">d", similarity), struct.pack(">d", 1.0))

    def test_random_snippet_rows_returns_the_run_at_the_key(self):
        """A sample is the checksum-ordered run from the first key >= the drawn key, wrapping."""
        snippet_add_batch(
            self.session,
            [require_value(snippet_prepare(f"r{i}", f"MOV EAX, {i}", 3)) for i in range(500)],
        )
        keys = list(self.session.exec(select(Snippet.checksum).order_by(Snippet.checksum)).all())
        drawn = [
            keys[200],
            # Any key in the gap after keys[199] starts the same run, so two
            # unseeded draws repeat a sample whenever they share a gap.
            f"{int(keys[199], 16) + 1:064x}",
            keys[201],
            keys[450],
            "f" * 64,  # past the highest checksum
            keys[450],
        ]
        with patch("resembl.diagnostics._sample_key", side_effect=drawn):
            samples = [
                [s.checksum for s in _random_snippet_rows(self.session, limit)]
                for limit in (100, 100, 100, 100, 100, 600)
            ]
        self.assertEqual(samples[0], keys[200:300])
        self.assertEqual(samples[1], keys[200:300])
        self.assertEqual(samples[2], keys[201:301])
        self.assertEqual(samples[3], keys[450:] + keys[:50])
        self.assertEqual(samples[4], keys[:100])
        # A limit above the row count returns every row once.
        self.assertEqual(samples[5], keys[450:] + keys[:450])

    def test_snippet_name_add_nonexistent_snippet(self):
        """Test adding a name to a non-existent snippet."""
        result = snippet_name_add(self.session, "nonexistent", "new_name")
        self.assertIsNone(result)

    def test_snippet_name_add_existing_name(self):
        """Adding a name that already exists is a no-op, like tag add."""
        snippet = snippet_add(self.session, "test", "MOV EAX, 1")
        assert snippet is not None
        result = snippet_name_add(self.session, snippet.checksum, "test")
        assert result is not None
        self.assertEqual(result.name_list, ["test"])

    def test_snippet_name_remove_nonexistent_snippet(self):
        """Test removing a name from a non-existent snippet."""
        result = snippet_name_remove(self.session, "nonexistent", "test")
        self.assertIsNone(result)

    def test_snippet_name_remove_nonexistent_name(self):
        """Test removing a name that does not exist: already in the end state."""
        snippet = snippet_add(self.session, "test", "MOV EAX, 1")
        assert snippet is not None
        result = snippet_name_remove(self.session, snippet.checksum, "nonexistent")
        assert result is not None
        self.assertEqual(result.name_list, ["test"])

    def test_snippet_name_remove_last_name(self):
        """Test that the last name cannot be removed from a snippet."""
        snippet = snippet_add(self.session, "test", "MOV EAX, 1")
        assert snippet is not None
        result = snippet_name_remove(self.session, snippet.checksum, "test")
        self.assertIsNone(result)

    def test_snippet_delete_nonexistent_snippet(self):
        """Test deleting a non-existent snippet."""
        result = snippet_delete(self.session, "nonexistent")
        self.assertFalse(result)

    def test_snippet_compare_nonexistent_snippet(self):
        """Test comparing a non-existent snippet."""
        s1 = snippet_add(self.session, "s1", "MOV EAX, 1")
        assert s1 is not None
        result = snippet_compare(self.session, s1.checksum, "nonexistent")
        self.assertIsNone(result)

    def test_get_average_similarity_empty_db(self):
        """An empty database has no pair to average: the verdict is None.

        The historical 1.0 read as measured perfect similarity over
        zero pairs; ``db_calculate_average_similarity`` returns None
        deciding nothing, exactly as ``_similarity_estimate`` does.
        A genuine perfect sample still returns 1.0 (see
        ``test_get_average_similarity``).
        """
        similarity = db_calculate_average_similarity(self.session)
        self.assertIsNone(similarity)

    def test_snippet_name_add_quiet(self):
        """Test the quiet flag in snippet_name_add."""
        result = snippet_name_add(self.session, "nonexistent", "new_name", quiet=True)
        self.assertIsNone(result)

    def test_snippet_name_remove_quiet(self):
        """Test the quiet flag in snippet_name_remove."""
        result = snippet_name_remove(self.session, "nonexistent", "new_name", quiet=True)
        self.assertIsNone(result)

    def test_snippet_export_empty_db(self):
        """Test exporting an empty database."""
        with tempfile.TemporaryDirectory() as temp_dir:
            result = snippet_export(self.session, temp_dir)
            self.assertEqual(result["num_exported"], 0)

    def test_snippet_export_sanitizes_names(self):
        """Verify that path-traversal snippet names are sanitized on export."""
        snippet_add(self.session, "../../evil", "MOV EAX, 0xDEAD")
        with tempfile.TemporaryDirectory() as temp_dir:
            result = snippet_export(self.session, temp_dir)
            self.assertEqual(result["num_exported"], 1)
            # The file should be inside temp_dir, not outside. An
            # empty listing would loop over nothing and pass, so
            # pin the export's one file first: ``num_exported``
            # alone passes if the file landed outside the listing
            # (or nowhere) while the traversal check below never ran.
            exported = os.listdir(temp_dir)
            self.assertTrue(exported, "export wrote no file inside temp_dir to check")
            real_temp_dir = os.path.realpath(temp_dir)
            for fname in exported:
                full_path = os.path.realpath(os.path.join(temp_dir, fname))
                self.assertTrue(full_path.startswith(real_temp_dir))

    def test_snippet_export_long_names_do_not_crash(self):
        """A name longer than any filesystem's filename limit still exports.

        Names are arbitrary user text (`resembl add`), so a 300-char name
        used to raise ENAMETOOLONG mid-export and abort the whole run with
        only part of the database written.
        """
        from resembl.core import _EXPORT_STEM_MAX_BYTES

        snippet_add(self.session, "ok", "MOV EAX, 1")
        snippet_add(self.session, "a" * 300, "MOV EBX, 2")
        with tempfile.TemporaryDirectory() as temp_dir:
            result = snippet_export(self.session, temp_dir)
            self.assertEqual(result["num_exported"], 2)
            exported = sorted(f for f in os.listdir(temp_dir) if f.endswith(".asm"))
            self.assertEqual(len(exported), 2)
            for fname in exported:
                stem = fname[: -len(".asm")]
                self.assertLessEqual(len(stem.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)
                self.assertTrue(os.path.exists(os.path.join(temp_dir, fname)))

    def test_safe_filename_bounds_multi_byte_names_by_bytes(self):
        """The stem bound is on UTF-8 bytes: CJK names truncate far sooner.

        POSIX filesystems cap filenames at 255 bytes, not characters —
        a character-only cap would still overflow for non-ASCII names.
        """
        from resembl.core import _EXPORT_STEM_MAX_BYTES, _export_safe_filename

        stem = _export_safe_filename("界" * 300)  # 900 bytes of UTF-8
        # 200 bytes holds 66 whole 3-byte characters (198 bytes); a
        # 67th would need 201. Pin the byte count, not a char-count
        # division, so the oracle cannot drift from the byte budget.
        self.assertEqual(len(stem.encode("utf-8")), 198)
        self.assertLessEqual(len(stem.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)
        # Truncation must yield valid text (no partial codepoint artifacts).
        self.assertEqual(stem, "界" * 66)
        # Mixed widths fill bytes greedily: 197 ASCII bytes plus one
        # 3-byte character land exactly on the 200-byte budget, and a
        # character that would cross it is dropped whole.
        exact_fit = _export_safe_filename("a" * 197 + "界" + "b" * 20)
        self.assertEqual(len(exact_fit.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)
        self.assertTrue(exact_fit.endswith("界"))
        crossing = _export_safe_filename("a" * 198 + "界" + "b" * 20)
        self.assertEqual(len(crossing.encode("utf-8")), 198)
        self.assertNotIn("界", crossing)

    def test_safe_filename_reserved_prefix_byte_verdict(self):
        """Pin the reserved-prefix byte verdict exactly.

        ``con.<padding>`` truncates to 200 bytes; the reserved-name
        prefix must reserve its byte *before* truncating, so the
        prefixed stem still lands exactly on the 200-byte budget
        ``snippet_export`` relies on for the ``.asm`` suffix and
        checksum disambiguator -- not 201, over budget. The expected
        length is pinned exactly (not ``<=``) so a regression to a
        bare ``f"_{cleaned}"`` prefix -- which let a ``con.`` stem
        read back 201 bytes past the bound this function promises --
        fails here, and so does silently shrinking the stem.
        """
        from resembl.core import _EXPORT_STEM_MAX_BYTES, _export_safe_filename

        stem = _export_safe_filename("con." + "a" * 300)
        self.assertTrue(stem.startswith("_con."))
        self.assertEqual(len(stem.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)
        # Every reserved stem, short and long, is prefixed and stays
        # in budget: a regression touching only the short path (or
        # only one stem) would pass the long ``con.`` case above.
        for reserved in ("con", "CON", "aux", "prn", "nul", "com1", "COM9", "lpt1", "LPT9"):
            short = _export_safe_filename(reserved)
            self.assertTrue(short.startswith("_"), f"{reserved!r} -> {short!r}")
            # The stripped stem equals the reserved name by design
            # (``_con``); Windows must not see the bare reserved stem.
            self.assertEqual(short[1:].lower(), reserved.lower())
        long_reserved = _export_safe_filename("aux." + "b" * 300)
        self.assertTrue(long_reserved.startswith("_aux."))
        self.assertEqual(len(long_reserved.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)
        # A near-reserved name is not a reserved stem: the prefix is
        # on the pre-extension stem, so ``confoo`` stays ``confoo``.
        self.assertEqual(_export_safe_filename("confoo"), "confoo")

    def test_safe_filename_truncation_keeps_distinct_names_distinct(self):
        """Two long names sharing a prefix must not overwrite each other."""
        from resembl.core import _export_safe_filename

        long_prefix = "b" * 500
        stem1 = _export_safe_filename(long_prefix + "_one")
        stem2 = _export_safe_filename(long_prefix + "_two")
        # Both truncate to the same stem, which is fine: snippet_export's
        # checksum disambiguator makes the written files distinct.  Here we
        # pin that sanitization itself stays deterministic and legal.
        self.assertEqual(stem1, stem2)
        self.assertTrue(stem1)


if __name__ == "__main__":
    unittest.main()
