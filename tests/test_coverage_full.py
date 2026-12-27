"""Targeted tests aiming for 100% coverage of core.py, cache.py, database.py.

Each test class targets specific uncovered lines identified via coverage analysis.
"""

import os
import re
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import create_engine

from resembl.cache import (
    lsh_cache_load,
    lsh_cache_save,
    lsh_index_build,
)
from resembl.core import (
    NUM_PERMUTATIONS,
    code_create_minhash,
    code_create_minhash_batch,
    collection_add_snippet,
    collection_create,
    collection_delete,
    collection_remove_snippet,
    db_merge,
    snippet_add,
    snippet_delete,
    snippet_export,
    snippet_export_yara,
    snippet_find_matches,
    snippet_get,
    snippet_name_add,
    snippet_name_remove,
    snippet_tag_add,
    snippet_tag_remove,
)
from resembl.database import db_create
from resembl.diagnostics import db_calculate_average_similarity, db_stats
from resembl.lsh import banding_params
from resembl.minhash import MinHash
from tests import require_value
from tests.test_collections_merge import BaseDBTest

# Compiled once at import: assertRegex re-parses a string pattern on
# every call, and the YARA rule-name pins below each paid that.
_YARA_RULE_BASIC_RE = re.compile(r"^rule resembl_test_func_[0-9a-f]{8} \{$")
_YARA_RULE_NUMERIC_RE = re.compile(r"^rule resembl_r_123invalid_[0-9a-f]{8} \{$")


class TestTagEdgeCases(BaseDBTest):
    """Tests for tag add/remove edge cases (empty tags, quiet mode)."""

    def test_tag_add_empty_string(self):
        """Adding an empty tag should return None."""
        snippet = require_value(snippet_add(self.session, "func", "NOP"))
        result = snippet_tag_add(self.session, snippet.checksum, "")
        self.assertIsNone(result)

    def test_tag_add_whitespace_only(self):
        """Adding a whitespace-only tag should return None."""
        snippet = require_value(snippet_add(self.session, "func", "NOP"))
        result = snippet_tag_add(self.session, snippet.checksum, "   ")
        self.assertIsNone(result)

    def test_tag_add_empty_quiet(self):
        """Adding an empty tag in quiet mode should return None without logging."""
        snippet = snippet_add(self.session, "func", "NOP")
        with self.assertNoLogs("resembl.core", level="ERROR"):
            result = snippet_tag_add(self.session, require_value(snippet).checksum, "", quiet=True)
        self.assertIsNone(result)

    def test_tag_add_nonexistent_not_quiet(self):
        """Adding a tag with quiet=False to nonexistent snippet should log."""
        with self.assertLogs("resembl.core", level="ERROR"):
            result = snippet_tag_add(self.session, "bad_checksum", "tag", quiet=False)
        self.assertIsNone(result)

    def test_tag_remove_nonexistent_not_quiet(self):
        """Removing a tag from nonexistent snippet with quiet=False should log."""
        with self.assertLogs("resembl.core", level="ERROR"):
            result = snippet_tag_remove(self.session, "bad_checksum", "tag", quiet=False)
        self.assertIsNone(result)


class TestBatchMinhashEdgeCases(BaseDBTest):
    """Tests for code_create_minhash_batch with short/empty snippets."""

    def test_batch_minhash_empty_code(self):
        """Empty code must yield a MinHash identical to the single path."""
        results = code_create_minhash_batch([""], normalize=True, ngram_size=3)
        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], MinHash)
        self.assertEqual(results[0].jaccard(code_create_minhash("")), 1.0)

    def test_batch_minhash_short_tokens(self):
        """Code shorter than ngram_size must match the single path."""
        results = code_create_minhash_batch(["NOP"], normalize=True, ngram_size=3)
        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], MinHash)
        self.assertEqual(results[0].jaccard(code_create_minhash("NOP")), 1.0)

    def test_batch_minhash_tokens_equal_to_ngram(self):
        """Code with tokens == ngram_size should use shingles."""
        results = code_create_minhash_batch(["MOV EAX, 1"], normalize=True, ngram_size=3)
        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0].jaccard(code_create_minhash("MOV EAX, 1", ngram_size=3)),
            1.0,
        )

    def test_batch_minhash_every_lane_matches_scalar_bits(self):
        """Every batch lane equals the scalar fingerprint lane-for-lane, as ints.

        ``jaccard == 1.0`` on a size-1 batch only proves the reduced
        score, which can hide a lane that differs in a way that cancels
        (or a batch-wide drift both sides share).  Compare every lane
        as integer bits, in order, over a mixed batch that carries the
        short/empty shapes above, unnormalized input, and a
        non-default ``num_perm``: a batch that dropped the short final
        batch, emitted a spare lane, or reordered the codes fails here.
        """
        codes = [
            "",
            "NOP",
            "MOV EAX, 1",
            "cpuid; mov ecx, 0x1a; rdtsc; ret",
            "push ebx; mov eax, dword [esp+0x10]; pop ebx; ret",
            "MOV EAX, 1",
        ]
        for normalize in (True, False):
            for num_perm in (NUM_PERMUTATIONS, 32):
                with self.subTest(normalize=normalize, num_perm=num_perm):
                    batch = code_create_minhash_batch(
                        codes, normalize=normalize, ngram_size=3, num_perm=num_perm
                    )
                    singles = [
                        code_create_minhash(c, normalize=normalize, ngram_size=3, num_perm=num_perm)
                        for c in codes
                    ]
                    self.assertEqual(len(batch), len(codes))
                    # ``digest()`` copies the hashvalues array; comparing the
                    # copies as lists paid a copy plus a Python-int list per
                    # lane, twice for the duplicate-lane check.  Comparing
                    # the arrays is the same lane-for-lane bit comparison
                    # without the lists, and caching the lane digests stops
                    # lanes 2 and 5 being copied twice.
                    got_digests = [m.digest() for m in batch]
                    want_digests = [m.digest() for m in singles]
                    for got, want in zip(got_digests, want_digests, strict=True):
                        self.assertTrue(
                            (got == want).all(),
                            f"lane differs for normalize={normalize} num_perm={num_perm}",
                        )
                    # The duplicate code must occupy two equal lanes, in
                    # place: a compaction or reordering still passes a
                    # set comparison but not this position check.
                    self.assertTrue((got_digests[2] == got_digests[5]).all())

    def test_update_batch_and_object_jaccard_match_scalar_lanes(self):
        """Vector lanes equal scalar integer lanes, bit-for-bit, past one pass.

        ``MinHash.update_batch`` folds ``_BATCH_PASS`` elements per pass
        through a ``(elements, num_perm)`` matrix and must land the
        same digest as repeated scalar ``update`` (its docstring states
        the identity); ``MinHash.jaccard`` counts equal lanes via
        ``count_nonzero`` and must land the same float64 bits as the
        scalar packed ``minhash_jaccard``.  A size-1 ``jaccard == 1.0``
        check (above) reduces lanes first and passes even if a later
        pass is dropped or a lane drifts, so compare every lane as
        integers at a non-dyadic perm over more than one pass, with
        edge values (empty, NUL/0xFF, long) and a short final pass --
        a dropped, duplicated or reset-between-passes lane shows here.
        """
        import struct as _struct

        from resembl.minhash import _BATCH_PASS
        from resembl.models import minhash_jaccard, minhash_pack

        edges = [b"", b"\x00\xff\xfe", b"a" * 100, b"MOV EAX, 1", b"\xff" * 17]
        # More than two passes plus a short final pass: 2*_BATCH_PASS + 5
        # inputs, so a first-pass-only or reset-between-passes fault
        # changes the digest while a single-pass test would not see it.
        # Repeating the edge values alone would saturate every lane in
        # the first pass (a per-lane minimum cannot move past a repeat),
        # so the tail carries distinct tokens that move every pass.
        values = edges + [f"token-{i}".encode() for i in range(2 * _BATCH_PASS + 5 - len(edges))]
        self.assertGreater(len(values), 2 * _BATCH_PASS)
        for num_perm in (7, 128):
            with self.subTest(num_perm=num_perm):
                scalar = MinHash(num_perm=num_perm)
                for value in values:
                    scalar.update(value)
                batched = MinHash(num_perm=num_perm)
                batched.update_batch(iter(values))
                want = scalar.digest()
                got = batched.digest()
                self.assertTrue(
                    bool((got == want).all()),
                    f"update_batch lanes differ from scalar update at num_perm={num_perm}",
                )
                # Non-vacuity: the full fold moved past every single
                # pass, so dropping a pass cannot reproduce it.
                for start in range(0, len(values), _BATCH_PASS):
                    one_pass = MinHash(num_perm=num_perm)
                    for value in values[start : start + _BATCH_PASS]:
                        one_pass.update(value)
                    self.assertFalse(
                        bool((got == one_pass.digest()).all()),
                        f"full fold equals pass at {start} alone; multi-pass check vacuous",
                    )
                # Object jaccard (count_nonzero lane) vs scalar packed
                # ratio: raw float64 bits, sign of zero included, over
                # a superset fold (interior/zero lanes, not only 1.0).
                superset = MinHash(num_perm=num_perm)
                superset.update_batch(iter(values + edges))
                other = MinHash(num_perm=num_perm)
                other.update_batch(iter(edges))
                empty = MinHash(num_perm=num_perm)
                for first, second in ((scalar, batched), (scalar, superset), (scalar, other)):
                    self.assertEqual(
                        _struct.pack(">d", first.jaccard(second)),
                        _struct.pack(
                            ">d", minhash_jaccard(minhash_pack(first), minhash_pack(second))
                        ),
                    )
                self.assertEqual(
                    _struct.pack(">d", empty.jaccard(other)),
                    _struct.pack(">d", minhash_jaccard(minhash_pack(empty), minhash_pack(other))),
                )
                self.assertFalse(
                    bool((empty.digest() == other.digest()).all()),
                    "empty and edge folds collided; zero-lane check would be vacuous",
                )

    def test_jaccard_batch_lanes_match_scalar_bits_on_tied_lanes(self):
        """Batch Jaccard lanes equal scalar bits where endpoints cannot hide a drop.

        ``minhash_jaccard_batch`` counts equal lanes in NumPy and
        divides in float64; its docstring promises bit-for-bit
        identity with repeated ``minhash_jaccard``.  The cases above
        never call it, and the ``== 1.0`` endpoints a find-work check
        sees pass even when a lane is dropped from the count (the
        count drops, the divisor stays, and only an interior lane
        shows it).  Small-domain lanes (0..3) at an odd, non-dyadic
        perm (97) force strictly interior counts, with a short final
        chunk (7 blobs at ``chunk_size=3``) and a nowhere-tying lane
        for the 0.0 endpoint.  Every lane is compared as raw float64
        bits (``struct.pack``) against the scalar path, never
        through a reducing checksum.  Non-vacuity is asserted
        in-line: endpoints present, at least five interior counts
        with more than one distinct value, and a float32 lane form
        already disagreeing with the scalar bits, so a cheaper or
        lane-dropping form cannot pass.
        """
        import random as _random
        import struct as _struct
        from fractions import Fraction

        import numpy as np

        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        def packed(values):
            return (
                b"RMLH"
                + _struct.pack(">I", len(values))
                + _struct.pack(f">{len(values)}I", *values)
            )

        perm = 97
        rng = _random.Random(11)
        query_values = [rng.randrange(4) for _ in range(perm)]
        blobs = [packed([rng.randrange(4) for _ in range(perm)]) for _ in range(6)]
        blobs[0] = packed(query_values)
        # A lane that ties nowhere: the exact 0.0 endpoint.
        blobs.append(packed([(value % 4 + 1) % 4 for value in query_values]))
        query = blobs[0]
        expected = [minhash_jaccard(query, blob) for blob in blobs]
        self.assertEqual(expected[0], 1.0)
        self.assertEqual(expected[-1], 0.0)
        interior = [value for value in expected if 0.0 < value < 1.0]
        self.assertGreaterEqual(len(interior), 5, f"tied lanes gave no interior counts: {expected}")
        self.assertGreater(
            len(set(interior)), 1, f"interior lanes collapsed to one count: {expected}"
        )
        for index, want in enumerate(expected):
            count = round(want * perm)
            self.assertEqual(
                _struct.pack(">d", want),
                _struct.pack(">d", float(Fraction(count, perm))),
                f"lane {index}: scalar reference is not the exact rational count/perm",
            )
        # Non-vacuity: a float32 lane must differ on at least one
        # lane, or the bit compare below could not catch a cheaper
        # lane form.
        float32_lanes = [
            float(np.float32(count) / np.float32(perm))
            for count in (round(value * perm) for value in expected)
        ]
        self.assertNotEqual(
            [_struct.pack(">d", value) for value in float32_lanes],
            [_struct.pack(">d", value) for value in expected],
            "float32 lanes already match scalar bits; bit check would be vacuous",
        )
        for chunk_size in (3, 1, len(blobs)):
            with self.subTest(chunk_size=chunk_size):
                batch = minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)
                self.assertEqual(
                    [_struct.pack(">d", value) for value in batch],
                    [_struct.pack(">d", value) for value in expected],
                    f"batch jaccard lanes diverged from scalar bits (chunk_size={chunk_size})",
                )
        self.assertEqual(minhash_jaccard_batch(query, []), [])
        # A malformed candidate refuses like the scalar path, and a
        # genuine lane after it still scores exactly.
        packed_genuine = packed(query_values)
        want_genuine = minhash_jaccard(query, packed_genuine)
        for blob in (b"not-packed", b"RMLH" + _struct.pack(">I", 4) + b"\x00" * 16):
            with self.subTest(blob=blob[:12]):
                with self.assertRaises(ValueError):
                    minhash_jaccard(query, blob)
                with self.assertRaises(ValueError):
                    minhash_jaccard_batch(query, [blob])
        self.assertEqual(
            _struct.pack(">d", minhash_jaccard_batch(query, [packed_genuine])[0]),
            _struct.pack(">d", want_genuine),
        )

    def test_optimal_param_lanes_match_scalar_fsum_reference(self):
        """Quadrature-lane banding winner equals the scalar ``fsum`` winner.

        ``optimal_param`` builds every candidate's FP/FN terms in
        NumPy lanes and reduces each candidate with ``math.fsum``
        (not a BLAS matmul, whose reassociation is build-dependent),
        keeping the first minimum in (``b`` ascending, ``r``
        ascending) order.  No scoped test called it: a reassociated
        reduction, a swapped FP/FN weight, or a last-on-tie scan
        (``<=``) ships green because the winner is an integer pair
        that only moves at a near-tie.  The reference below
        recomputes the same terms with a plain-Python scalar loop
        over the cached nodes/weights.  Cases include the documented
        near-tie flip (thresholds 9e-7 apart band differently) and
        the all-zero-weight tie, so a lane reassociation, a swapped
        weight or a last-on-tie scan fails.  Non-vacuity: swapping
        the weights must move the winner on the asymmetric case.
        """
        import math as _math

        from resembl.minhash import _quad_nodes_weights, optimal_param

        nodes, weights = _quad_nodes_weights()
        node_list = nodes.tolist()
        weight_list = weights.tolist()

        def scalar_best(
            threshold: float, num_perm: int, w_fp: float, w_fn: float
        ) -> tuple[int, int]:
            s_pos_list = [threshold * (node + 1.0) / 2.0 for node in node_list]
            s_neg_list = [threshold + (1.0 - threshold) * (node + 1.0) / 2.0 for node in node_list]
            fp_factor = [weight * (threshold / 2.0) for weight in weight_list]
            fn_factor = [weight * ((1.0 - threshold) / 2.0) for weight in weight_list]
            inners = {
                r: (
                    [1.0 - s_pos**r for s_pos in s_pos_list],
                    [1.0 - s_neg**r for s_neg in s_neg_list],
                )
                for r in range(1, num_perm + 1)
            }
            best_pair: tuple[int, int] | None = None
            best_err: float | None = None
            # Node count is fixed for the nested (b, r) scan; taking it
            # once replaces a len() per node per candidate.  Same
            # indices, same terms, same fsum order.
            n_nodes = len(node_list)
            for b in range(1, num_perm + 1):
                for r in range(1, num_perm // b + 1):
                    fp_inner, fn_inner = inners[r]
                    fp_terms = [fp_factor[i] * (1.0 - fp_inner[i] ** b) for i in range(n_nodes)]
                    fn_terms = [
                        fn_factor[i] * (1.0 - (1.0 - fn_inner[i] ** b)) for i in range(n_nodes)
                    ]
                    err = _math.fsum(fp_terms) * w_fp + _math.fsum(fn_terms) * w_fn
                    if best_err is None or err < best_err:
                        best_err = err
                        best_pair = (b, r)
            self.assertIsNotNone(best_pair)
            return require_value(best_pair)

        cases = (
            (0.5, 128, 0.5, 0.5),
            (0.1406, 128, 0.5, 0.5),
            (0.1406009, 128, 0.5, 0.5),
            (0.05, 64, 0.2, 0.8),
            (0.37, 32, 0.9, 0.1),
            (0.8, 16, 1.0, 0.0),
            (0.5, 128, 0.0, 0.0),
        )
        for threshold, num_perm, w_fp, w_fn in cases:
            with self.subTest(threshold=threshold, num_perm=num_perm, weights=(w_fp, w_fn)):
                self.assertEqual(
                    optimal_param(threshold, num_perm, w_fp, w_fn),
                    scalar_best(threshold, num_perm, w_fp, w_fn),
                )
        # The documented near-tie flip itself: each side keeps its winner.
        self.assertEqual(optimal_param(0.1406, 128, 0.5, 0.5), (59, 2))
        self.assertEqual(optimal_param(0.1406009, 128, 0.5, 0.5), (58, 2))
        # Exact tie (both weights zero): the first candidate wins, so
        # a last-on-tie scan cannot hide behind this fixture.
        self.assertEqual(optimal_param(0.5, 128, 0.0, 0.0), (1, 1))
        # Subnormal weights: ``fsum * 5e-324`` underflows every
        # candidate's error to 0.0, so without the max-weight scale
        # the argmin returned the first candidate ``(1, 1)`` for an
        # equal-weight search (and for a single-sided subnormal
        # search).  The winner is scale-invariant, so each subnormal
        # pair must match its scaled normal-weight equivalent --
        # not ``(1, 1)``.  The asymmetric pair keeps the pairing
        # check non-vacuous at this scale.
        self.assertEqual(
            optimal_param(0.5, 128, 5e-324, 5e-324),
            optimal_param(0.5, 128, 0.5, 0.5),
        )
        self.assertEqual(
            optimal_param(0.5, 128, 0.0, 5e-324),
            optimal_param(0.5, 128, 0.0, 1.0),
        )
        self.assertEqual(
            optimal_param(0.5, 128, 5e-324, 0.0),
            optimal_param(0.5, 128, 1.0, 0.0),
        )
        self.assertEqual(
            optimal_param(0.5, 128, 5e-324, 1e-320),
            optimal_param(0.5, 128, 5e-324 / 1e-320, 1.0),
        )
        self.assertNotEqual(
            optimal_param(0.5, 128, 5e-324, 1e-320),
            optimal_param(0.5, 128, 1e-320, 5e-324),
            "swapped subnormal weights keep the winner; scale pairing check would be vacuous",
        )
        self.assertNotEqual(
            optimal_param(0.5, 128, 5e-324, 5e-324),
            (1, 1),
            "subnormal equal weights collapsed to the first candidate",
        )
        # Non-vacuity: swapping FP/FN weights moves this winner, so
        # a weight swap in the lane form cannot hide here.
        self.assertNotEqual(
            scalar_best(0.37, 32, 0.9, 0.1),
            scalar_best(0.37, 32, 0.1, 0.9),
            "swapped weights keep the winner; FP/FN pairing check would be vacuous",
        )


class TestUsableBandCount(BaseDBTest):
    """``_usable_band_count`` mirrors ``ResemblLSH`` refusals exactly.

    ``db_verify`` reads stored ``(threshold, num_perm)`` through this
    guard instead of constructing the index: an int result must be
    the banding's ``b`` only where ``ResemblLSH.__init__`` accepts
    (threshold in range, ``num_perm >= 2``, ``b >= 2``), and ``None``
    exactly where it refuses.  A drifted bound (``b >= 1``, an
    inclusive/exclusive threshold edge, or ``num_perm < 3``) reports
    a usable index where ``find`` would refuse to build one.
    """

    def test_usable_band_count_matches_resembl_lsh_acceptance(self):
        """Guard equals the index constructor's verdict, integer for integer."""
        from resembl.core import _usable_band_count
        from resembl.lsh import ResemblLSH

        cases = (
            (0.5, 128),
            (0.5, 2),
            (0.5, 3),
            (0.0, 128),
            (1.0, 128),
            (0.99, 128),
            (0.01, 128),
            (0.5, 1),
            (0.5, 0),
            (-0.1, 128),
            (1.1, 128),
            (float("nan"), 128),
            (float("inf"), 128),
            (float("-inf"), 128),
        )
        judged = 0
        for threshold, num_perm in cases:
            judged += 1
            with self.subTest(threshold=threshold, num_perm=num_perm):
                got = _usable_band_count(threshold, num_perm)
                try:
                    accepted = ResemblLSH(self.session, threshold, num_perm)
                except ValueError:
                    self.assertIsNone(got)
                else:
                    self.assertEqual(got, accepted.b)
                    self.assertIsNotNone(got)
                    self.assertGreaterEqual(require_value(got), 2)
                if got is not None:
                    self.assertEqual(got, banding_params(threshold, num_perm)[0])
        self.assertEqual(judged, len(cases), f"judged {judged} cases, want {len(cases)}")


class TestFindMatchesEmpty(BaseDBTest):
    """snippet_find_matches edge cases."""

    def test_find_matches_empty_db(self):
        """Finding matches in an empty DB should return 0 candidates."""
        num, matches = snippet_find_matches(self.session, "MOV EAX, 1", top_n=5, threshold=0.5)
        self.assertEqual(num, 0)
        self.assertEqual(len(matches), 0)

    def test_find_failed_build_raises(self):
        """A failed index build raises IndexBuildError instead of faking zero matches."""
        from unittest.mock import patch

        from resembl.core import IndexBuildError

        with (
            patch("resembl.core.lsh_cache_load", return_value=None),
            patch("resembl.core.lsh_index_build", return_value=None),
        ):
            with self.assertRaises(IndexBuildError):
                snippet_find_matches(self.session, "MOV EAX, 1", top_n=5)

    def test_find_failed_migration_reindex_raises(self):
        """A failed migration reindex raises instead of indexing stale blobs.

        ``db_reindex`` signals failure through its result dict (e.g. its
        index clear lost the race for the database lock).  Ignoring the
        signal let ``find`` continue: the subsequent build indexed the
        stale fingerprints and stamped them current, permanently masking
        the pending migration.
        """
        from unittest.mock import patch

        from resembl.core import IndexBuildError

        # Fresh in-memory database: no version stamp, so a migration
        # reindex is always required on the first find.
        with patch(
            "resembl.core.db_reindex",
            return_value={"error": "could not clear the index (locked)"},
        ) as mock:
            with self.assertRaises(IndexBuildError) as ctx:
                snippet_find_matches(self.session, "MOV EAX, 1", top_n=5)
        mock.assert_called_once()
        self.assertIn("could not clear the index (locked)", str(ctx.exception))

    def test_find_missing_index_no_build_raises_missing_not_build(self):
        """``build_missing=False`` over no index raises IndexMissingError.

        ``serve`` finds with ``build_missing=False`` so a request never
        writes; a missing index must surface as the distinct
        ``IndexMissingError`` its handler maps to 503 — silently
        building (or returning zero matches) would hide a dead index
        behind a green answer, and raising the plain
        ``IndexBuildError`` would read as an internal failure instead
        of the named restart/reindex refusal. Pin the exact subclass
        and that no build was attempted.
        """
        from unittest.mock import patch

        from resembl.core import IndexMissingError

        with (
            patch("resembl.core.fingerprints_need_reindex", return_value=False),
            patch("resembl.core.lsh_cache_load", return_value=None),
            patch("resembl.core.lsh_index_build") as build,
        ):
            with self.assertRaises(IndexMissingError) as ctx:
                snippet_find_matches(self.session, "MOV EAX, 1", top_n=5, build_missing=False)
        self.assertIn("index is missing", str(ctx.exception))
        build.assert_not_called()


class TestExportYara(BaseDBTest):
    """Tests for snippet_export_yara."""

    def _export(self, name, code):
        """Add one snippet and export it to a YARA file; return the rule text."""
        snippet_add(self.session, name, code)
        with tempfile.NamedTemporaryFile(suffix=".yar", delete=False, mode="w") as f:
            out_path = f.name
        try:
            result = snippet_export_yara(self.session, out_path)
            self.assertEqual(result["num_exported"], 1)
            with open(out_path, encoding="utf-8") as f:
                return f.read()
        finally:
            os.unlink(out_path)

    def test_export_yara_basic(self):
        """Exporting a snippet to YARA should produce a valid rule file."""
        content = self._export("test_func", "MOV EAX, 1; RET")
        # Exact rule line and exact string body: the old substring
        # checks passed a rule named ``resembl_test_funcXYZ`` (suffix
        # drift) and any ``$asm`` mention (e.g. in a comment) beside a
        # broken string literal.
        rule_line = next(ln for ln in content.splitlines() if ln.startswith("rule "))
        self.assertRegex(rule_line, _YARA_RULE_BASIC_RE)
        self.assertIn('$asm = "MOV EAX, 1; RET" nocase ascii wide', content)

    def test_export_yara_special_chars(self):
        """YARA export should escape special characters in code."""
        content = self._export("esc_test", 'MOV EAX, "hello\\nworld"')
        # Exact escaped body: the old ``assertNotIn('\n"')`` on the
        # segment also passed when quotes were doubled, dropped, or
        # backslash-escaped with the wrong target.
        self.assertIn('$asm = "MOV EAX, \\"hello\\\\nworld\\"" nocase ascii wide', content)

    def test_export_yara_numeric_first_char(self):
        """YARA rule names starting with a digit should be prefixed."""
        content = self._export("123invalid", "RET")
        rule_line = next(ln for ln in content.splitlines() if ln.startswith("rule "))
        self.assertRegex(rule_line, _YARA_RULE_NUMERIC_RE)

    def test_export_yara_empty_db(self):
        """Exporting from empty DB produces an empty file and no duration verdict.

        With zero exported rules there is no work to average, so both
        timing fields ship ``None`` deciding nothing (see
        ``snippet_export_yara``): a measured-looking ``0.0`` average would
        pass a field-only budget on work that never ran. Asserting the
        whole result dict also pins the file on disk empty — the old
        ``0.0`` expectation passed a no-work guard that regressed to a
        division-guarded zero.
        """
        with tempfile.NamedTemporaryFile(suffix=".yar", delete=False, mode="w") as f:
            out_path = f.name
        try:
            result = snippet_export_yara(self.session, out_path)
            self.assertEqual(
                result,
                {"num_exported": 0, "time_elapsed": None, "avg_time_per_snippet": None},
            )
            with open(out_path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "")
        finally:
            os.unlink(out_path)

    def test_export_yara_name_cannot_inject_rule_syntax(self):
        """Names are user-controlled: they must stay inside the quoted string.

        A name containing quotes/backslashes/newlines used to be embedded
        raw in ``description = "..."``, letting stored names inject
        arbitrary rule syntax into the generated YARA file.
        """
        hostile = 'evil", threat = 100 //\nrule injected {condition: false}'
        snippet_add(self.session, hostile, "MOV EAX, 1; RET")
        with tempfile.NamedTemporaryFile(suffix=".yar", delete=False, mode="w") as f:
            out_path = f.name
        try:
            result = snippet_export_yara(self.session, out_path)
            self.assertEqual(result["num_exported"], 1)
            with open(out_path, encoding="utf-8") as f:
                content = f.read()
            rule_lines = [ln for ln in content.splitlines() if ln.startswith("rule ")]
            self.assertEqual(len(rule_lines), 1)
            self.assertTrue(rule_lines[0].startswith("rule resembl_"))
            self.assertIn('\\"', content)
            self.assertIn("\\n", content)
        finally:
            os.unlink(out_path)


class TestAverageSimilarity(BaseDBTest):
    """Tests for db_calculate_average_similarity."""

    def test_avg_similarity_one_snippet(self):
        """One snippet has no pair to average: ``None``, never a perfect 1.0.

        A single usable fingerprint forms zero pairs, so there is no
        measured similarity; returning 1.0 read as a perfect match over
        work that never ran. The neighbouring multi-snippet test pins
        that a genuine pair still returns an exact float mean.
        """
        snippet_add(self.session, "func", "NOP")
        result = db_calculate_average_similarity(self.session)
        self.assertIsNone(result)

    def test_avg_similarity_many_snippets(self):
        """Mean pairwise Jaccard over all pairs, not merely a value in [0, 1].

        The old bounds-only assertion passed for any value in range —
        including the 0.0 a broken implementation returns when it drops
        every pair, and 1.0 when it compares each blob to itself.  Pin the
        exact rational mean: pairs are 128/128, 0/128, 67/128, 0/128,
        67/128 and 0/128 (at 128 perms), so (128+67+67)/(128*6) = 131/384.
        ``float(Fraction(...))`` is the correctly rounded value production
        computes as one int/int division; the decimal-literal form
        ``2.046875 / 6`` happens to agree only because 2.046875 is exact
        binary (131/64) — a hand-rounded decimal here would silently
        pin a wrong last bit.
        """
        from fractions import Fraction

        snippet_add(self.session, "func1", "MOV EAX, 1")
        snippet_add(self.session, "func2", "MOV EAX, 2")
        snippet_add(self.session, "func3", "XOR EBX, EBX")
        snippet_add(self.session, "func4", "MOV EAX, 1\nRET")
        result = db_calculate_average_similarity(self.session)
        self.assertIs(type(result), float)
        self.assertEqual(result, float(Fraction(131, 384)))

    def test_avg_similarity_rejects_non_positive_sample_size(self):
        """Sample sizes below 1 raise instead of reporting 1.0 / no limit."""
        for sample_size in (0, -1):
            with self.assertRaises(ValueError):
                db_calculate_average_similarity(self.session, sample_size=sample_size)

    def test_avg_similarity_is_exact_rational_mean_at_non_dyadic_perms(self):
        """The vectorized mean equals the correctly rounded rational mean, bit-exact.

        At the default 128 perms every ``count / 128`` is dyadic, so a
        pairwise float sum over the per-pair values cannot drift and
        the many-snippets test passes even if the reduction reassociates.
        At perm=100 (and the odd counts below) the per-pair values are
        not dyadic: a float sum of them — reassociated by numpy's
        blocked reduction or by lane order — lands last bits away from
        the exact mean, which this seeded corpus discriminates (the
        pairwise-float mean differs from the exact mean here).  The
        vector form must carry the integer counts and divide once.
        """
        import json as _json
        import random as _random
        import struct as _struct
        from fractions import Fraction

        from resembl.models import Snippet

        for perm, count, seed in ((100, 20, 7), (3, 12, 1234), (10, 5, 42)):
            with self.subTest(perm=perm, count=count, seed=seed):
                rng = _random.Random(seed)
                unpacked = [[rng.randrange(50) for _ in range(perm)] for _ in range(count)]
                blobs = [
                    b"RMLH" + _struct.pack(">I", perm) + _struct.pack(f">{perm}I", *values)
                    for values in unpacked
                ]
                for idx, blob in enumerate(blobs):
                    self.session.add(
                        Snippet(
                            checksum=f"{perm}-{seed}-{idx}".rjust(64, "0"),
                            names=_json.dumps([f"s{perm}_{seed}_{idx}"]),
                            code=f"MOV EAX, {idx}",
                            minhash=blob,
                            tags="[]",
                            collection=None,
                        )
                    )
                self.session.commit()
                total = sum(
                    sum(1 for a, b in zip(unpacked[i], unpacked[j], strict=True) if a == b)
                    for i in range(count)
                    for j in range(i + 1, count)
                )
                num_pairs = count * (count - 1) // 2
                expected = float(Fraction(total, perm * num_pairs))
                self.assertEqual(
                    db_calculate_average_similarity(self.session, sample_size=1000),
                    expected,
                )
                # One bulk DELETE for the whole subTest corpus instead of
                # loading every row and deleting it one by one (an
                # N-delete round trip per cleanup); expire_all keeps the
                # session from serving the deleted rows from its identity
                # map to the next subTest.
                from sqlalchemy import delete as _delete

                self.session.exec(_delete(Snippet))
                self.session.commit()
                self.session.expire_all()

    def test_avg_similarity_every_lane_matches_scalar_bits_short_batch(self):
        """Every numpy lane matches the scalar int count, short final batch included.

        ``db_calculate_average_similarity``'s ``values`` matrix is the
        vector form; the scalar reference is the Python-int equality
        count over the same unpacked lanes.  The rational-mean test
        above reduces the lanes first, which can hide a lane that
        differs yet cancels in the total.  Compare each lane's packed
        ``>u4`` value (what ``np.frombuffer(...).reshape`` reads) to
        the scalar unpack, and the final float's bits (``struct.pack``)
        to the one-division ``Fraction`` value, over a short batch
        (5 rows: fewer than a blocking width, so a short-batch load
        past the end or a spare lane would show) at a non-dyadic perm,
        with duplicate and edge lanes (0, max ``>u4``).
        """
        import json as _json
        import random as _random
        import struct as _struct
        from fractions import Fraction

        from resembl.models import Snippet

        perm, count, seed = 7, 5, 99
        rng = _random.Random(seed)
        unpacked = [[rng.randrange(50) for _ in range(perm)] for _ in range(count)]
        unpacked[0][0] = 0
        unpacked[1][0] = 0xFFFFFFFF
        unpacked[2] = list(unpacked[0])
        blobs = [
            b"RMLH" + _struct.pack(">I", perm) + _struct.pack(f">{perm}I", *values)
            for values in unpacked
        ]
        import numpy as np

        values = np.frombuffer(b"".join(blob[8:] for blob in blobs), dtype=">u4").reshape(
            count, perm
        )
        self.assertEqual(values.shape, (count, perm))
        for row, want in enumerate(unpacked):
            self.assertEqual(values[row].tolist(), want, f"lane row {row} differs")

        for idx, blob in enumerate(blobs):
            self.session.add(
                Snippet(
                    checksum=f"lane-{idx}".rjust(64, "0"),
                    names=_json.dumps([f"lane{idx}"]),
                    code=f"MOV EAX, {idx}",
                    minhash=blob,
                    tags="[]",
                    collection=None,
                )
            )
        self.session.commit()
        total = sum(
            sum(1 for a, b in zip(unpacked[i], unpacked[j], strict=True) if a == b)
            for i in range(count)
            for j in range(i + 1, count)
        )
        expected = float(Fraction(total, perm * (count * (count - 1) // 2)))
        got = db_calculate_average_similarity(self.session, sample_size=1000)
        self.assertEqual(_struct.pack(">d", got), _struct.pack(">d", expected))


# snippet_export


def _exported_asm_files(export_dir: str) -> list[str]:
    """The ``.asm`` files an export wrote (its manifest is not one of them)."""
    return sorted(f for f in os.listdir(export_dir) if f.endswith(".asm"))


class TestSnippetExport(BaseDBTest):
    """Tests for snippet_export to directory."""

    def test_export_basic(self):
        """Exporting snippets should write .asm files."""
        snippet_add(self.session, "func_a", "NOP\nRET")
        with tempfile.TemporaryDirectory() as tmpdir:
            result = snippet_export(self.session, tmpdir)
            self.assertEqual(result["num_exported"], 1)
            files = [f for f in os.listdir(tmpdir) if f.endswith(".asm")]
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].endswith(".asm"))

    def test_export_writes_lf_regardless_of_platform(self):
        """Exported .asm files are LF on every platform, not os.linesep.

        Text mode rewrites "\\n" to ``os.linesep``, so the same database
        would export CRLF on Windows and LF elsewhere and the two trees
        would diff against each other forever.  The file is read in binary
        here because reading it in text mode is what hides the difference.
        """
        snippet_add(self.session, "func_lf", "MOV EAX, 1\nXOR EBX, EBX\nRET")
        with tempfile.TemporaryDirectory() as tmpdir:
            result = snippet_export(self.session, tmpdir)
            self.assertEqual(result["num_exported"], 1)
            exported = os.path.join(tmpdir, _exported_asm_files(tmpdir)[0])
            with open(exported, "rb") as handle:
                raw = handle.read()
        self.assertNotIn(b"\r\n", raw)
        self.assertEqual(raw.count(b"\n"), 2)

    def test_export_empty_db(self):
        """Exporting from empty DB should write no files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = snippet_export(self.session, tmpdir)
            self.assertEqual(result["num_exported"], 0)

    def test_export_does_not_follow_symlink_at_predictable_temp_name(self):
        """A planted symlink at the old predictable temp name is not followed."""
        import threading

        snippet_add(self.session, "func_a", "NOP\nRET")
        with tempfile.TemporaryDirectory() as tmpdir:
            victim = os.path.join(tmpdir, "victim.txt")
            with open(victim, "w", encoding="utf-8") as f:
                f.write("secret")
            planted = os.path.join(tmpdir, f"func_a.asm.{os.getpid()}-{threading.get_ident()}.tmp")
            os.symlink(victim, planted)
            result = snippet_export(self.session, tmpdir)
            self.assertEqual(result["num_exported"], 1)
            with open(victim, encoding="utf-8") as f:
                self.assertEqual(f.read(), "secret")

    def test_export_traversal_names_stay_inside_directory(self):
        """Hostile snippet names must not write outside the export dir."""
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            tempfile.TemporaryDirectory() as sibling,
        ):
            for i, hostile in enumerate(("../evil", "..\\..\\evil", "sub/dir/evil")):
                snippet_add(self.session, hostile, f"MOV EAX, {i}")
            result = snippet_export(self.session, tmpdir)
            written = _exported_asm_files(tmpdir)
            self.assertEqual(result["num_exported"], len(written))
            self.assertTrue(all(f.endswith(".asm") for f in written))
            self.assertEqual(os.listdir(sibling), [])


class TestCollectionErrorPaths(BaseDBTest):
    """Tests for collection functions error handling in non-quiet mode."""

    def test_collection_delete_nonexistent_not_quiet(self):
        """Deleting a nonexistent collection with quiet=False should log."""
        with self.assertLogs("resembl.core", level="ERROR"):
            result = collection_delete(self.session, "nope", quiet=False)
        self.assertFalse(result)

    def test_collection_add_snippet_nonexistent_collection_not_quiet(self):
        """Adding to a nonexistent collection with quiet=False should log."""
        snippet = snippet_add(self.session, "func", "NOP")
        with self.assertLogs("resembl.core", level="ERROR"):
            result = collection_add_snippet(
                self.session, "bad_col", require_value(snippet).checksum, quiet=False
            )
        self.assertIsNone(result)

    def test_collection_add_snippet_nonexistent_snippet_not_quiet(self):
        """Adding a nonexistent snippet with quiet=False should log."""
        collection_create(self.session, "col")
        with self.assertLogs("resembl.core", level="ERROR"):
            result = collection_add_snippet(self.session, "col", "bad_checksum", quiet=False)
        self.assertIsNone(result)

    def test_collection_remove_snippet_nonexistent_not_quiet(self):
        """Removing a nonexistent snippet with quiet=False should log."""
        with self.assertLogs("resembl.core", level="ERROR"):
            result = collection_remove_snippet(self.session, "bad_checksum", quiet=False)
        self.assertIsNone(result)


class TestNameOperations(BaseDBTest):
    """Tests for snippet_name_add and snippet_name_remove."""

    def test_name_add_duplicate(self):
        """Adding an existing name is a no-op returning the snippet."""
        snippet = require_value(snippet_add(self.session, "original", "NOP"))
        result = snippet_name_add(self.session, snippet.checksum, "original", quiet=True)
        assert result is not None
        self.assertEqual(result.name_list, ["original"])

    def test_collection_create_empty_rejected(self):
        """Empty/whitespace collection name must raise ValueError."""
        from resembl.core import collection_create

        for bad in ("", "   "):
            with self.assertRaises(ValueError):
                collection_create(self.session, bad)

    def test_name_add_empty_rejected(self):
        """Empty/whitespace alias must be rejected, leaving names unchanged."""
        snippet = require_value(snippet_add(self.session, "original", "NOP"))
        for bad in ("", "   "):
            result = snippet_name_add(
                self.session, require_value(snippet).checksum, bad, quiet=True
            )
            self.assertIsNone(result)
        refreshed = snippet_get(self.session, snippet.checksum)
        assert refreshed is not None
        self.assertEqual(refreshed.name_list, ["original"])

    def test_name_remove_last_name(self):
        """Removing the last name must be refused, keeping the snippet named."""
        snippet = require_value(snippet_add(self.session, "only_name", "NOP"))
        result = snippet_name_remove(self.session, snippet.checksum, "only_name")
        # The removal is rejected (None) and the name survives.
        self.assertIsNone(result)
        refreshed = snippet_get(self.session, snippet.checksum)
        assert refreshed is not None
        self.assertEqual(refreshed.name_list, ["only_name"])

    def test_name_add_nonexistent_snippet(self):
        """Adding a name to a nonexistent snippet should return None."""
        result = snippet_name_add(self.session, "bad_checksum", "name")
        self.assertIsNone(result)

    def test_name_remove_nonexistent_snippet(self):
        """Removing a name from a nonexistent snippet should return None."""
        result = snippet_name_remove(self.session, "bad_checksum", "name")
        self.assertIsNone(result)


class TestMergeEdgeCases(BaseDBTest):
    """Additional merge tests for collection assignment and coverage."""

    def test_merge_assigns_collection_to_existing(self):
        """Merging should assign source collection to existing snippet without one."""
        snippet = require_value(snippet_add(self.session, "func", "MOV EAX, 1"))
        self.assertIsNone(snippet.collection)

        source_path = self._create_source_db(
            snippets=[("func", "MOV EAX, 1", [], "src_col")],
            collections=[("src_col", "Source collection")],
        )
        try:
            db_merge(self.session, source_path)
            s = require_value(snippet_get(self.session, require_value(snippet).checksum))
            self.assertEqual(s.collection, "src_col")
        finally:
            os.unlink(source_path)

    def test_merge_does_not_overwrite_existing_collection(self):
        """Merging should NOT overwrite an existing snippet's collection."""
        collection_create(self.session, "my_col")
        snippet = require_value(snippet_add(self.session, "func", "MOV EAX, 1"))
        collection_add_snippet(self.session, "my_col", snippet.checksum)

        source_path = self._create_source_db(
            snippets=[("func", "MOV EAX, 1", [], "other_col")],
            collections=[("other_col", "Other collection")],
        )
        try:
            db_merge(self.session, source_path)
            s = require_value(snippet_get(self.session, require_value(snippet).checksum))
            self.assertEqual(s.collection, "my_col")  # Should keep original
        finally:
            os.unlink(source_path)

    def test_merge_invalid_source(self):
        """Merging an invalid path (directory) should trigger error handling."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # A directory can't be a SQLite DB — triggers the exception path.
            # Exact stable message (masked path, no driver text); a bare
            # ``"error" in result`` also passes a success dict or a leaked
            # traceback string.
            result = db_merge(self.session, tmpdir)
            self.assertEqual(result, {"error": f"merge failed for {tmpdir}"})


class TestCacheBuildCorruptFingerprints(BaseDBTest):
    """A corrupt stored fingerprint must not abort an index build."""

    def test_build_skips_corrupt_fingerprint_with_warning(self):
        """Corrupt blobs are skipped with a warning; good ones still index."""
        from resembl import cache as cache_mod

        good = require_value(snippet_add(self.session, "good", "MOV EAX, 1"))
        bad = require_value(snippet_add(self.session, "bad", "XOR EBX, EBX"))
        bad.minhash = b"garbage"
        with self.assertLogs(cache_mod.logger, level="WARNING"):
            lsh = lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        assert lsh is not None
        keys = lsh.query(good.minhash)
        self.assertIn(good.checksum, keys)
        self.assertNotIn(bad.checksum, keys)


class TestDatabaseModule(unittest.TestCase):
    """Tests for database.py functions."""

    def test_db_create_runs(self):
        """db_create should create all tables in the configured engine."""
        from unittest.mock import patch

        from sqlalchemy import inspect

        with tempfile.TemporaryDirectory() as temp_dir:
            engine = create_engine(f"sqlite:///{os.path.join(temp_dir, 'test.db')}")
            try:
                # Route the module-level engine into the temp DB so the
                # default `sqlite:///assembly.db` is never created in CWD.
                with patch("resembl.database._engine", engine):
                    db_create()
                tables = set(inspect(engine).get_table_names())
                # Exact set: SQLModel.metadata is the source of truth, so
                # a table dropped from models.py (or a stray table) fails.
                # Subset checks passed when e.g. snippetversion vanished.
                from sqlmodel import SQLModel as _SQLModel

                self.assertEqual(tables, set(_SQLModel.metadata.tables))
            finally:
                engine.dispose()


class TestDBStats(BaseDBTest):
    """Tests for db_stats."""

    def test_stats_empty_db(self):
        """Stats on empty DB should return zeros and no average."""
        stats = db_stats(self.session)
        # Both averages are ``None`` on an empty database, not ``0``/``0.0``:
        # no average exists, so a measured-looking zero would lie and
        # ``avg_snippet_size`` 0 was indistinguishable from a genuine
        # corpus of empty snippets (see ``db_stats``). Counts and
        # sampled counts are literal 0 in the empty branch.
        self.assertEqual(
            stats,
            {
                "num_snippets": 0,
                "avg_snippet_size": None,
                "vocabulary_size": 0,
                "vocabulary_sampled": 0,
                "avg_jaccard_similarity": None,
                "similarity_sampled": 0,
            },
        )

    def test_stats_with_data(self):
        """Stats with data should return correct counts."""
        snippet_add(self.session, "func1", "NOP")
        snippet_add(self.session, "func2", "RET")
        stats = db_stats(self.session)
        self.assertEqual(stats["num_snippets"], 2)
        # "NOP" and "RET" are 3 chars each.
        self.assertEqual(stats["avg_snippet_size"], 3.0)
        # Vocabulary is the normalized tokens: {"NOP", "RET"}.
        self.assertEqual(stats["vocabulary_size"], 2)
        # NOP and RET share no MinHash positions.
        self.assertIs(type(stats["avg_jaccard_similarity"]), float)
        self.assertEqual(stats["avg_jaccard_similarity"], 0.0)

    def test_stats_count_every_token_of_a_snippet(self):
        """The vocabulary comes from the whole code, not from its first character."""
        snippet_add(self.session, "sum", "mov ecx, ebx\nadd eax, 2\nret")
        # MOV, ADD, RET, one class for the registers and one for the immediate.
        self.assertEqual(db_stats(self.session)["vocabulary_size"], 5)


class TestSnippetDeleteEdge(BaseDBTest):
    """Edge cases for snippet_delete."""

    def test_delete_nonexistent(self):
        """Deleting a nonexistent snippet should return False."""
        result = snippet_delete(self.session, "bad_checksum", quiet=True)
        self.assertFalse(result)

    def test_delete_with_collection(self):
        """Deleting a snippet assigned to a collection should succeed."""
        collection_create(self.session, "col")
        snippet = require_value(snippet_add(self.session, "func", "NOP"))
        collection_add_snippet(self.session, "col", snippet.checksum)
        result = snippet_delete(self.session, snippet.checksum)
        self.assertTrue(result)
        self.assertIsNone(snippet_get(self.session, snippet.checksum))

    def test_delete_purges_lsh_buckets(self):
        """A delete leaves no ``lsh_bucket`` row behind for the checksum.

        The snippet row and its index rows share one transaction, so a
        committed delete can never leave the index pointing at a checksum
        that no longer exists (nothing would repair it: ``lsh_meta`` still
        marks the index complete).
        """
        snippet = snippet_add(self.session, "func", "MOV EAX, 1; RET")
        assert snippet is not None
        lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        kept = snippet_add(self.session, "other", "XOR EBX, EBX")
        assert kept is not None
        bands = banding_params(0.5, NUM_PERMUTATIONS)[0]
        self.assertEqual(self._bucket_count(snippet.checksum), bands)

        self.assertTrue(snippet_delete(self.session, snippet.checksum))

        self.assertEqual(self._bucket_count(snippet.checksum), 0)
        self.assertEqual(self._bucket_count(kept.checksum), bands)

    def test_failed_purge_keeps_snippet(self):
        """A purge that fails must not leave the snippet deleted.

        The two tables share one transaction, so a failure anywhere in the
        operation rolls the whole thing back.  With the delete committed
        first, this left the snippet gone and its bucket rows behind.
        """
        snippet = snippet_add(self.session, "func", "MOV EAX, 1; RET")
        assert snippet is not None
        lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        bands = banding_params(0.5, NUM_PERMUTATIONS)[0]
        self.assertEqual(self._bucket_count(snippet.checksum), bands)

        with patch("resembl.core.lsh_index_purge", side_effect=RuntimeError("index gone")):
            with self.assertRaises(RuntimeError):
                snippet_delete(self.session, require_value(snippet).checksum, quiet=True)
        self.session.rollback()

        self.assertIsNotNone(snippet_get(self.session, snippet.checksum))
        self.assertEqual(self._bucket_count(snippet.checksum), bands)

    def _bucket_count(self, checksum: str) -> int:
        """Return how many ``lsh_bucket`` rows reference *checksum*."""
        row = OrmSession.execute(
            self.session,
            text("SELECT count(*) FROM lsh_bucket WHERE checksum = :checksum"),
            {"checksum": checksum},
        ).one()
        return int(row[0])


class TestSnippetAddDedup(BaseDBTest):
    """Tests for snippet_add deduplication behavior."""

    def test_add_duplicate_code(self):
        """Adding the same code should return existing snippet with merged names."""
        s1 = require_value(snippet_add(self.session, "name_a", "MOV EAX, 1"))
        s2 = require_value(snippet_add(self.session, "name_b", "MOV EAX, 1"))
        self.assertEqual(s1.checksum, s2.checksum)
        refreshed = require_value(snippet_get(self.session, s1.checksum))
        self.assertIn("name_a", refreshed.name_list)
        self.assertIn("name_b", refreshed.name_list)


class TestLSHCacheLifecycle(BaseDBTest):
    """Tests for LSH cache save/load flow."""

    def test_build_and_save_cache(self):
        """Build + save leaves a loadable index that still finds the snippet.

        A build that wrote no bucket rows, or a save that stamped the
        wrong threshold, used to pass: ``lsh_cache_load`` happily
        constructs an index object over an empty/mismatched table.
        Pin the observable contract: the loaded index answers a query
        for the stored fingerprint with the snippet's checksum, a
        load at a different threshold misses, and no legacy pickle is
        written to the cache directory.
        """
        snippet = require_value(snippet_add(self.session, "func", "MOV EAX, 1"))
        built = lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        self.assertIsNotNone(built)
        assert built is not None  # narrow for the type checker
        self.assertIn(snippet.checksum, built.query(snippet.minhash))
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                lsh_cache_save(self.session, 0.5)
                loaded = lsh_cache_load(self.session, 0.5)
                self.assertIsNotNone(loaded)
                assert loaded is not None  # narrow for the type checker
                self.assertIn(
                    require_value(snippet).checksum, loaded.query(require_value(snippet).minhash)
                )
                self.assertIsNone(lsh_cache_load(self.session, 0.75, NUM_PERMUTATIONS))
                self.assertEqual(os.listdir(tmpdir), [])


if __name__ == "__main__":
    unittest.main()
