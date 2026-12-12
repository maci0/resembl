"""Tests for the core algorithm improvements: weighted shingling, hybrid scoring, CFG similarity."""

import os
import random
import re
import struct
import sys
import unittest
from functools import partial
from typing import Any, cast

from resembl.core import (
    BRANCH_INSTRUCTIONS,
    COMMON_INSTRUCTIONS,
    RARE_INSTRUCTIONS,
    cfg_extract,
    cfg_similarity,
    code_create_minhash,
    code_tokenize,
    score_hybrid,
    shingle_weight,
    snippet_add,
    snippet_compare,
    snippet_find_matches,
    snippet_lex,
    snippet_matches_payload,
    snippet_prepare,
    string_checksum,
)
from tests import require_value

# Path to the real test ASM file
TEST_DATA_DIR = os.path.join(os.path.dirname(__file__), "test_data")

_REGISTER_RE = re.compile(r"\$?[a-z][a-z0-9]*")
# Ranges in the doc use an en dash between endpoints (U+2013).
_REGISTER_RANGE_RE = re.compile(r"`([a-z]+)(\d+)`?\s*[\u2013-]\s*`?([a-z]+)(\d+)")
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_SUPPORTS_RE = re.compile(r"Supports .*?\.(?:\s|$)", re.DOTALL)


# Weighted Shingling


class TestShingleWeight(unittest.TestCase):
    """Tests for shingle_weight()."""

    def test_rare_instruction_returns_3(self):
        """Shingle containing a rare instruction should get weight 3."""
        self.assertEqual(shingle_weight("MOV REG CPUID"), 3)
        self.assertEqual(shingle_weight("RDTSC REG IMM"), 3)
        self.assertEqual(shingle_weight("INT IMM RET"), 3)

    def test_common_only_returns_1(self):
        """Shingle with only common instructions should get weight 1."""
        self.assertEqual(shingle_weight("MOV REG IMM"), 1)
        self.assertEqual(shingle_weight("PUSH POP NOP"), 1)
        self.assertEqual(shingle_weight("ADD SUB XOR"), 1)

    def test_mixed_returns_2(self):
        """Shingle with neither rare nor all-common should get weight 2."""
        self.assertEqual(shingle_weight("MOV STOSB REG"), 2)
        self.assertEqual(shingle_weight("REP STOSD NOP"), 2)

    def test_empty_shingle(self):
        """Empty shingle should return 1 (all tokens are common — vacuously true)."""
        self.assertEqual(shingle_weight(""), 1)

    def test_single_rare_token(self):
        """Single-token shingle with a rare instruction."""
        self.assertEqual(shingle_weight("CPUID"), 3)

    def test_single_common_token(self):
        """Single-token shingle with a common instruction."""
        self.assertEqual(shingle_weight("MOV"), 1)

    def test_instruction_sets_disjoint(self):
        """RARE and COMMON instruction sets should not overlap."""
        overlap = RARE_INSTRUCTIONS & COMMON_INSTRUCTIONS
        self.assertEqual(overlap, set(), f"Overlap found: {overlap}")


class TestWeightedMinHash(unittest.TestCase):
    """Tests verifying weighted shingling affects MinHash output."""

    def test_rare_instructions_boost_similarity(self):
        """Two snippets sharing rare instructions should be more similar
        with weighting than without."""
        # Both share CPUID — a rare instruction
        code1 = "CPUID\nMOV EAX, 1\nMOV EBX, 2"
        code2 = "CPUID\nMOV ECX, 3\nMOV EDX, 4"
        code3 = "MOV EAX, 1\nMOV EBX, 2\nMOV ECX, 3"

        m1 = code_create_minhash(code1)
        m2 = code_create_minhash(code2)
        m3 = code_create_minhash(code3)

        # Normalization maps every register to REG and every immediate to
        # IMM, so code1 and code2 share the exact token stream (including
        # the weighted CPUID shingles) and must fingerprint identically.
        # code3 has a different stream, so it must not collide with m1.
        sim_with_rare = m1.jaccard(m2)
        sim_without_rare = m1.jaccard(m3)
        self.assertEqual(sim_with_rare, 1.0)
        # Exact, not < 1.0: a bounds check also passed a degenerate
        # fingerprint scoring 0.0 against everything (the rare-touching
        # shingles dropped entirely). 67/128 lanes agree.
        self.assertEqual(sim_without_rare, 0.5234375)


# Hybrid Scoring


class TestScoreHybrid(unittest.TestCase):
    """Tests for score_hybrid()."""

    def test_default_weight(self):
        """Default weight (0.4 Jaccard, 0.6 Levenshtein)."""
        # Jaccard=1.0 (100%), Levenshtein=100 → 0.4*100 + 0.6*100 = 100.
        # Exact, not AlmostEqual: the products are exact in binary here
        # (40.0 + 60.0 after the clamp's inputs), so a places=7 tolerance
        # would pass a drifted score a hair off 100.
        self.assertEqual(score_hybrid(1.0, 100.0), 100.0)

    def test_zero_scores(self):
        """Both scores zero gives zero."""
        self.assertEqual(score_hybrid(0.0, 0.0), 0.0)

    def test_perfect_match_never_exceeds_100(self):
        """Binary rounding must not push a perfect match past the 0-100 cap.

        At w=0.0004 the unclamped sum is 100.00000000000001; the documented
        range is [0, 100] and consumers (early-exit bound, JSON) rely on it.
        """
        self.assertEqual(score_hybrid(1.0, 100.0, jaccard_weight=0.0004), 100.0)
        # Boundary weights only: the clamp is exact at the ends and
        # monotone between them, so sweeping all 10001 weights repeated
        # the same validation 100x over for no added coverage.
        judged = 0
        for jaccard_weight in (0.0, 0.0001, 0.0004, 0.001, 0.01, 0.5, 0.99, 0.9999, 1.0):
            judged += 1
            self.assertLessEqual(score_hybrid(1.0, 100.0, jaccard_weight=jaccard_weight), 100.0)
        # Vacuity guard: an emptied weight table would pass the loop
        # having judged no boundary weight past the single exact pin.
        self.assertEqual(judged, 9, f"judged {judged} boundary weights, want 9 (table truncated?)")

    def test_pure_jaccard(self):
        """Weight 1.0 should give pure Jaccard (scaled to 100)."""
        self.assertEqual(score_hybrid(0.8, 50.0, jaccard_weight=1.0), 80.0)

    def test_integral_int_inputs_score_like_floats(self):
        """``score_hybrid(1, 100)`` is the float perfect match, exactly.

        Ints are accepted by the validator; an ``int`` score near the
        cap must clamp identically to its float twin rather than
        slipping a hair past 100 through a different rounding path.
        """
        self.assertEqual(score_hybrid(1, 100), 100.0)
        self.assertEqual(score_hybrid(0, 0), 0.0)

    def test_pure_levenshtein(self):
        """Weight 0.0 should give pure Levenshtein."""
        self.assertEqual(score_hybrid(0.8, 50.0, jaccard_weight=0.0), 50.0)

    def test_custom_weight(self):
        """Custom weight 0.5/0.5."""
        # Jaccard=0.6 → 60, Levenshtein=80; 0.5 and the products are
        # exact in binary, so 0.5 * 60 + 0.5 * 80 = 70 exactly.
        self.assertEqual(score_hybrid(0.6, 80.0, jaccard_weight=0.5), 70.0)

    def test_out_of_domain_rejected(self):
        """Out-of-range / non-finite inputs must raise, not silently score."""
        judged = 0
        for args, kwargs in [
            ((2.0, 50.0), {}),
            ((-0.1, 50.0), {}),
            ((0.5, 200.0), {}),
            ((0.5, -1.0), {}),
            ((0.5, 50.0), {"jaccard_weight": 2.0}),
            ((0.5, 50.0), {"jaccard_weight": -0.1}),
            ((float("nan"), 50.0), {}),
            ((0.5, float("inf")), {}),
            ((0.5, 50.0), {"jaccard_weight": float("nan")}),
            # ``10**400`` overflows the float conversion inside
            # ``math.isfinite``; it is out of range, not finite-and-usable.
            ((10**400, 50.0), {}),
            ((0.5, 10**400), {}),
            ((0.5, 50.0), {"jaccard_weight": 10**400}),
        ]:
            judged += 1
            with self.subTest(args=args, kwargs=kwargs):
                with self.assertRaises(ValueError):
                    cast("Any", score_hybrid)(*args, **kwargs)
        # Vacuity guard, as in the lex tables: an emptied case table
        # would enter no assertRaises and pass having refused nothing.
        self.assertEqual(
            judged, 12, f"judged {judged} out-of-domain cases, want 12 (table truncated?)"
        )

    def test_signed_zero_and_subnormal_weight(self):
        """-0.0 is in range and scores +0.0; a subnormal weight is kept.

        ``-0.0`` compares equal to ``0.0`` (never ``< 0``), so it must
        not be rejected as negative, and the clamp returns positive
        zero, not -0.0, for serialization.  The smallest subnormal
        weight (5e-324) rounds ``1 - w`` back to exactly 1.0, leaving
        the Levenshtein term untouched rather than flushing it.
        """
        self.assertEqual(struct.pack(">d", score_hybrid(-0.0, -0.0)), struct.pack(">d", 0.0))
        self.assertEqual(score_hybrid(1.0, 42.0, jaccard_weight=-0.0), 42.0)
        self.assertEqual(score_hybrid(0.0, 42.0, jaccard_weight=5e-324), 42.0)

    def test_hybrid_upper_bound_lanes_match_scalar_bits(self):
        """``_hybrid_upper_bound`` lanes equal ``score_hybrid(·, 100)`` bits.

        The find ranking loop prunes candidates by this bound, which
        promises bit-identity with ``score_hybrid(jaccard, 100.0,
        weight)`` ("a few ulps below … would prune a genuine top-n
        candidate"); the production loop hoists ``100.0 * (1 - w)`` as
        ``_lev_term``.  Endpoint pins above only grade the snapped
        corners, so an interior reassociation -- regrouping the
        product as ``jaccard * (100 * w)`` -- would pass them while
        pruning/ranking a hair off.  Every lane is compared as raw
        float64 bits (sign of zero included) over interior jaccards
        at non-dyadic weights, in both the plain and hoisted forms,
        plus the ``-0.0`` lane against ``score_hybrid``'s zero-match
        snap.  A regrouped-product witness must differ on the
        fixture, so the bit compare cannot pass over that cheaper
        lane form (swapping the two sum terms commutes bit-exactly
        and is not such a form).
        """
        from resembl.core import _hybrid_upper_bound

        def bits(value: float) -> bytes:
            return struct.pack(">d", value)

        jaccards = [0.0, -0.0, 0.1, 1 / 3, 0.5, 0.9, 0.999999, 1.0]
        weights = [0.0, -0.0, 0.00011, 0.1, 0.4, 1 / 3, 0.9, 1.0]
        judged = 0
        reassociated_differs = False
        for weight in weights:
            hoisted = 100.0 * (1 - weight)
            for jaccard in jaccards:
                judged += 1
                want = score_hybrid(jaccard, 100.0, weight)
                self.assertEqual(
                    bits(_hybrid_upper_bound(jaccard, weight)),
                    bits(want),
                    f"bound lane diverged: jaccard={jaccard!r} weight={weight!r}",
                )
                self.assertEqual(
                    bits(_hybrid_upper_bound(jaccard, weight, hoisted)),
                    bits(want),
                    f"hoisted bound lane diverged: jaccard={jaccard!r} weight={weight!r}",
                )
                regrouped = min(
                    100.0, max(0.0, (jaccard * (100 * weight)) + (100.0 * (1 - weight)))
                )
                if jaccard not in (0.0, 1.0) and bits(regrouped) != bits(want):
                    reassociated_differs = True
        self.assertEqual(judged, 64, f"judged {judged} bound lanes, want 64 (table truncated?)")
        # Seeded random interior lanes, bit-exact against score_hybrid.
        rng = random.Random(20261211)
        random_judged = 0
        for _ in range(512):
            random_judged += 1
            jaccard = rng.random()
            weight = rng.random()
            want = score_hybrid(jaccard, 100.0, weight)
            self.assertEqual(
                bits(_hybrid_upper_bound(jaccard, weight)),
                bits(want),
                f"random bound lane diverged: jaccard={jaccard!r} weight={weight!r}",
            )
            self.assertEqual(
                bits(_hybrid_upper_bound(jaccard, weight, 100.0 * (1 - weight))),
                bits(want),
                f"random hoisted bound lane diverged: jaccard={jaccard!r} weight={weight!r}",
            )
            if not reassociated_differs:
                regrouped = min(
                    100.0, max(0.0, (jaccard * (100 * weight)) + (100.0 * (1 - weight)))
                )
                if bits(regrouped) != bits(want):
                    reassociated_differs = True
        self.assertEqual(random_judged, 512, f"judged {random_judged} random lanes, want 512")
        self.assertTrue(
            reassociated_differs,
            "regrouped bound already matches on this fixture; interior bit check would be vacuous",
        )
        self.assertEqual(bits(_hybrid_upper_bound(-0.0, 0.4)), bits(score_hybrid(-0.0, 100.0, 0.4)))

    def test_asymmetric_scores(self):
        """Jaccard high, Levenshtein low."""
        # Jaccard=0.9 → 90 * 0.4 = 36, Levenshtein=20 * 0.6 = 12 → 48.
        # The binary roundings cancel to exactly 48.0 (verified), so
        # pin it exactly rather than with a 1e-7 absolute tolerance.
        self.assertEqual(score_hybrid(0.9, 20.0), 48.0)

    def test_bool_and_non_numeric_rejected(self):
        """bool and non-numeric inputs raise ValueError, not silent score/TypeError.

        bool is an int subclass (True==1), so without an explicit guard
        score_hybrid(True, 50) silently scored 70.0; cfg_similarity and
        the server float validator already reject bool with ValueError /
        BadRequestError.  A string reached math.isfinite as TypeError,
        contradicting the documented ValueError contract.
        """
        judged = 0
        for args, kwargs in [
            ((True, 50.0), {}),
            ((0.5, True), {}),
            ((0.5, 50.0), {"jaccard_weight": True}),
            (("0.5", 50.0), {}),
            ((0.5, "50"), {}),
            ((0.5, 50.0), {"jaccard_weight": "0.4"}),
            ((None, 50.0), {}),
        ]:
            judged += 1
            with self.subTest(args=args, kwargs=kwargs):
                with self.assertRaises(ValueError):
                    cast("Any", score_hybrid)(*args, **kwargs)
        self.assertEqual(
            judged, 7, f"judged {judged} bool/non-numeric cases, want 7 (table truncated?)"
        )


# CFG Extraction


class TestCfgExtract(unittest.TestCase):
    """Tests for cfg_extract()."""

    def test_empty_code(self):
        """Empty code should return empty CFG."""
        cfg = cfg_extract("")
        self.assertEqual(cfg["num_blocks"], 0)
        self.assertEqual(cfg["num_edges"], 0)
        self.assertEqual(cfg["block_sizes"], [])
        self.assertEqual(cfg["adj"], {})

    def test_long_s_mnemonic_is_not_js(self):
        """ASCII-only fold: j + long s must not read as JS branch."""
        cfg = cfg_extract("j\u017f foo\nmov eax,1\nfoo: ret")
        self.assertEqual(cfg["num_blocks"], 2)
        self.assertEqual(cfg["num_edges"], 1)

    def test_linear_code(self):
        """Linear code with no branches should be a single block."""
        code = "MOV EAX, 1\nMOV EBX, 2\nADD EAX, EBX"
        cfg = cfg_extract(code)
        self.assertEqual(cfg["num_blocks"], 1)
        self.assertEqual(cfg["block_sizes"], [3])

    def test_code_with_ret(self):
        """Code ending with RET should have no successor on the last block."""
        code = "MOV EAX, 1\nRET"
        cfg = cfg_extract(code)
        # Exact, not >=1: a RET that split the block or invented a
        # successor edge (fallthrough past RET) passed the old bounds
        # check. One block of two instructions, zero edges.
        self.assertEqual(cfg["num_blocks"], 1)
        self.assertEqual(cfg["block_sizes"], [2])
        self.assertEqual(cfg["num_edges"], 0)
        self.assertEqual(cfg["adj"], {0: []})

    def test_code_with_label(self):
        """Labels should start new blocks."""
        code = "MOV EAX, 1\nJMP label1\nlabel1:\nMOV EBX, 2\nRET"
        cfg = cfg_extract(code)
        # Exact: >=2 passed a label splitting every line into its own
        # block, or a JMP whose target edge was dropped entirely.
        self.assertEqual(cfg["num_blocks"], 2)
        self.assertEqual(cfg["block_sizes"], [2, 2])
        self.assertEqual(cfg["num_edges"], 1)
        self.assertEqual(cfg["adj"], {0: [1], 1: []})

    def test_inline_label_branch_matches_separate_label(self):
        """An instruction on a label line has the same control flow."""
        judged = 0
        for instruction in ("JMP end", "JZ end", "RET"):
            judged += 1
            with self.subTest(instruction=instruction):
                inline = f"start: {instruction}\nMOV EAX, 1\nend: RET"
                separate = f"start:\n{instruction}\nMOV EAX, 1\nend:\nRET"
                self.assertEqual(cfg_extract(inline), cfg_extract(separate))
                compact = f"start:{instruction}\nMOV EAX, 1\nend:RET"
                self.assertEqual(cfg_extract(compact), cfg_extract(separate))
        self.assertEqual(judged, 3, f"judged {judged} instructions, want 3 (table truncated?)")

    def test_segment_override_not_a_label(self):
        """Memory operands with segment overrides must not split blocks.

        ``mov eax, [fs:0]`` contains a colon but is an instruction, not a
        label — treating it as one fragmented the CFG.
        """
        code = "MOV EAX, [FS:0]\nRET"
        cfg = cfg_extract(code)
        self.assertEqual(cfg["num_blocks"], 1)
        self.assertEqual(cfg["block_sizes"], [2])

    def test_conditional_branch(self):
        """Conditional branches should create fallthrough + target edges."""
        code = "CMP EAX, 0\nJZ skip\nMOV EBX, 1\nskip:\nRET"
        cfg = cfg_extract(code)
        # Exact: >=1 edge passed dropping either the fallthrough or the
        # target edge. JZ from block 0 reaches both block 1 (fallthrough)
        # and block 2 (target); block 1 falls through to block 2.
        self.assertEqual(cfg["num_blocks"], 3)
        self.assertEqual(cfg["block_sizes"], [2, 1, 1])
        self.assertEqual(cfg["num_edges"], 3)
        self.assertEqual(cfg["adj"], {0: [1, 2], 1: [2], 2: []})

    def test_dangling_label_no_phantom_edge(self):
        """A label with no following instruction must not create an edge.

        ``start:`` at the end of the code never materializes as a basic
        block; the jump to it must be dropped instead of recording a
        phantom edge to block index num_blocks (inflating num_edges and
        pointing outside the adjacency list).
        """
        cfg = cfg_extract("JMP start\nstart:")
        self.assertEqual(cfg["num_blocks"], 1)
        self.assertEqual(cfg["num_edges"], 0)
        self.assertEqual(cfg["adj"], {0: []})

    def test_dangling_label_conditional_branch(self):
        """Same dangling-target rule for conditional branches."""
        cfg = cfg_extract("CMP EAX, 0\nJZ end\nMOV EBX, 1\nend:")
        self.assertEqual(cfg["num_blocks"], 2)
        # Only the fallthrough edge survives; the JZ target is dangling.
        self.assertEqual(cfg["adj"], {0: [1], 1: []})
        self.assertEqual(cfg["num_edges"], 1)

    def test_unconditional_jump_to_unknown_label_has_no_edge(self):
        """A JMP to a never-defined label must not fabricate an edge.

        The edge-resolution helper drops unknown targets; without this
        assertion a regression that resolves a missing label to block 0
        (or counts a phantom edge) would pass the dangling-label tests
        above, which only cover labels that are defined but empty.
        """
        cfg = cfg_extract("JMP nowhere\nMOV EAX, 1")
        self.assertEqual(cfg["num_blocks"], 2)
        self.assertEqual(cfg["num_edges"], 0)
        self.assertEqual(cfg["adj"], {0: [], 1: []})

    def test_real_asm_file(self):
        """Test CFG extraction on a real ASM file (1000A133.asm)."""
        asm_path = os.path.join(TEST_DATA_DIR, "1000A133.asm")
        # A tracked fixture, not an optional tool: its absence is a broken
        # checkout, and skipping would let the gate pass having run nothing.
        self.assertTrue(os.path.exists(asm_path), f"test data file not found: {asm_path}")

        with open(asm_path, encoding="utf-8") as f:
            code = f.read()

        cfg = cfg_extract(code)
        # Exact counts, not bounds: >3 / >2 also passed a CFG that
        # split every line into its own block or dropped most edges.
        # 118 instructions in 16 blocks; block 14 (RET) and block 15
        # (trailing) have no successors.
        self.assertEqual(cfg["num_blocks"], 16)
        self.assertEqual(cfg["num_edges"], 18)
        self.assertEqual(cfg["block_sizes"], [10, 8, 17, 3, 5, 3, 9, 3, 6, 5, 2, 3, 22, 6, 8, 8])
        self.assertEqual(sum(cfg["block_sizes"]), 118)
        self.assertEqual(
            cfg["adj"],
            {
                0: [1],
                1: [2],
                2: [3, 4],
                3: [4],
                4: [5],
                5: [6],
                6: [7, 8],
                7: [9],
                8: [9, 10],
                9: [11],
                10: [11],
                11: [12, 6],
                12: [13],
                13: [14],
                14: [],
                15: [],
            },
        )
        self.assertEqual(len(cfg["block_sizes"]), cfg["num_blocks"])
        self.assertEqual(len(cfg["adj"]), cfg["num_blocks"])

    def test_branch_instructions_set(self):
        """BRANCH_INSTRUCTIONS should contain expected mnemonics."""
        self.assertIn("JMP", BRANCH_INSTRUCTIONS)
        self.assertIn("JZ", BRANCH_INSTRUCTIONS)
        self.assertIn("JNZ", BRANCH_INSTRUCTIONS)
        self.assertIn("RET", BRANCH_INSTRUCTIONS)
        self.assertIn("CALL", BRANCH_INSTRUCTIONS)
        self.assertIn("LOOP", BRANCH_INSTRUCTIONS)


# CFG Similarity


class TestCfgSimilarity(unittest.TestCase):
    """Tests for cfg_similarity()."""

    def test_identical_cfgs(self):
        """Identical CFGs should return 1.0, exactly (clamped)."""
        cfg = {"num_blocks": 3, "num_edges": 4, "block_sizes": [2, 3, 1], "adj": {}}
        self.assertEqual(cfg_similarity(cfg, cfg), 1.0)

    def test_both_empty(self):
        """Two empty CFGs should return 1.0, exactly."""
        empty = {"num_blocks": 0, "num_edges": 0, "block_sizes": [], "adj": {}}
        self.assertEqual(cfg_similarity(empty, empty), 1.0)

    def test_one_empty(self):
        """One empty CFG should return 0.0, exactly."""
        empty = {"num_blocks": 0, "num_edges": 0, "block_sizes": [], "adj": {}}
        full = {"num_blocks": 3, "num_edges": 2, "block_sizes": [2, 3, 1], "adj": {}}
        self.assertEqual(cfg_similarity(empty, full), 0.0)
        self.assertEqual(cfg_similarity(full, empty), 0.0)

    def test_similar_cfgs(self):
        """Similar CFGs should return a score close to 1.0."""
        cfg1 = {"num_blocks": 4, "num_edges": 5, "block_sizes": [3, 2, 4, 1], "adj": {}}
        cfg2 = {"num_blocks": 4, "num_edges": 5, "block_sizes": [3, 2, 4, 1], "adj": {}}
        self.assertEqual(cfg_similarity(cfg1, cfg2), 1.0)

    def test_different_cfgs(self):
        """Very different CFGs should return a low score."""
        cfg1 = {"num_blocks": 1, "num_edges": 0, "block_sizes": [10], "adj": {}}
        cfg2 = {"num_blocks": 10, "num_edges": 15, "block_sizes": [1] * 10, "adj": {}}
        sim = cfg_similarity(cfg1, cfg2)
        # Exact: a bare < 0.5 also passed 0.0 (every dissimilar pair
        # scoring zero regardless of how close they are), and the
        # correctly rounded int/int divisions land bit-exactly on
        # 1.0 / 30.0, so a 1e-7 tolerance would only hide drift.
        self.assertEqual(sim, 1.0 / 30.0)

    def test_symmetry(self):
        """cfg_similarity(a, b) should equal cfg_similarity(b, a)."""
        # Swapped-order calls are the point of this test.
        cfg1 = {"num_blocks": 3, "num_edges": 4, "block_sizes": [2, 3, 1], "adj": {}}
        cfg2 = {
            "num_blocks": 5,
            "num_edges": 6,
            "block_sizes": [1, 2, 3, 4, 5],
            "adj": {},
        }
        forward = cfg_similarity(cfg1, cfg2)
        # Swapping the two dicts is what the test asserts.  Exact: the
        # formula is symmetric in exact arithmetic and both orders
        # round through the same int/int divisions here.
        reverse = cfg_similarity(cfg2, cfg1)  # pylint: disable=arguments-out-of-order
        self.assertEqual(forward, reverse)

    def test_no_edges(self):
        """CFGs with blocks but no edges — edge ratio should be 1.0."""
        cfg1 = {"num_blocks": 3, "num_edges": 0, "block_sizes": [2, 2, 2], "adj": {}}
        cfg2 = {"num_blocks": 3, "num_edges": 0, "block_sizes": [2, 2, 2], "adj": {}}
        self.assertEqual(cfg_similarity(cfg1, cfg2), 1.0)

    def test_real_code_similarity(self):
        """Compare CFGs extracted from real code — same code = 1.0."""
        code = "MOV EAX, 1\nCMP EAX, 0\nJZ done\nMOV EBX, 2\ndone:\nRET"
        cfg1 = cfg_extract(code)
        cfg2 = cfg_extract(code)
        self.assertEqual(cfg_similarity(cfg1, cfg2), 1.0)

    def test_negative_block_size_rejected(self):
        """A negative block size raises instead of wrapping the histogram."""
        cfg1 = {"num_blocks": 1, "num_edges": 0, "block_sizes": [1], "adj": {}}
        cfg2 = {"num_blocks": 1, "num_edges": 0, "block_sizes": [-1], "adj": {}}
        with self.assertRaises(ValueError):
            cfg_similarity(cfg1, cfg2)

    def test_huge_block_size_no_dense_histogram(self):
        """One huge block does not allocate a histogram of that size."""
        cfg1 = {"num_blocks": 1, "num_edges": 0, "block_sizes": [1], "adj": {}}
        cfg2 = {"num_blocks": 1, "num_edges": 0, "block_sizes": [10**8], "adj": {}}
        # (1 + 1 + 0) / 3 is one correctly rounded int/int-style
        # division, so the result is bit-equal to 2.0 / 3.0.
        self.assertEqual(cfg_similarity(cfg1, cfg2), 2.0 / 3.0)

    def test_huge_counts_ratio_without_float_overflow(self):
        """Counts beyond float range still ratio exactly, never OverflowError.

        ``10**400`` overflows a float conversion, so a ``float(a) /
        float(b)`` ratio would raise; the integer ratio is correctly
        rounded instead: identical huge counts give 1.0, and 1 against
        ``10**400`` underflows to 0.0 (below the smallest subnormal)
        in both ratios, leaving ``(0 + 0 + 1) / 3`` bit-equal to
        ``1.0 / 3.0``.
        """
        huge = 10**400
        big = {"num_blocks": huge, "num_edges": huge, "block_sizes": [1], "adj": {}}
        one = {"num_blocks": 1, "num_edges": 1, "block_sizes": [1], "adj": {}}
        self.assertEqual(cfg_similarity(big, big), 1.0)
        self.assertEqual(cfg_similarity(big, one), 1.0 / 3.0)
        self.assertEqual(cfg_similarity(one, big), 1.0 / 3.0)

    def test_non_integer_counts_rejected(self):
        """NaN/inf/bool/float counts and sizes raise instead of yielding NaN."""
        good = {"num_blocks": 1, "num_edges": 1, "block_sizes": [1], "adj": {}}
        judged = 0
        for bad in (
            {"num_blocks": float("nan"), "num_edges": 1, "block_sizes": [1], "adj": {}},
            {"num_blocks": float("inf"), "num_edges": 1, "block_sizes": [1], "adj": {}},
            {"num_blocks": True, "num_edges": 1, "block_sizes": [1], "adj": {}},
            {"num_blocks": 1.5, "num_edges": 1, "block_sizes": [1], "adj": {}},
            {"num_blocks": 1, "num_edges": float("nan"), "block_sizes": [1], "adj": {}},
            {"num_blocks": 1, "num_edges": 1, "block_sizes": [float("nan")], "adj": {}},
            {"num_blocks": 1, "num_edges": 1, "block_sizes": [float("inf")], "adj": {}},
            {"num_blocks": 1, "num_edges": 1, "block_sizes": [True], "adj": {}},
        ):
            judged += 1
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    cfg_similarity(bad, good)
                with self.assertRaises(ValueError):
                    cfg_similarity(good, bad)
        self.assertEqual(judged, 8, f"judged {judged} bad-count cases, want 8 (table truncated?)")

    def test_identical_distinct_sizes_stays_in_range(self):
        """Identical CFGs with distinct block sizes score exactly 1.0.

        The cosine term is ``S/(sqrt(S)**2)`` for the squared-count sum
        ``S``; for ``S=2`` that is ``0.9999999999999998`` in float, and
        for ``S=3`` it is ``1.0000000000000002`` — both must still land
        in ``[0, 1]`` with a self-score of 1.0.
        """
        judged = 0
        for sizes in ([1, 2], [1, 2, 3], [1, 1, 2, 2, 3, 3]):
            judged += 1
            cfg = {"num_blocks": len(sizes), "num_edges": 1, "block_sizes": sizes, "adj": {}}
            self.assertEqual(cfg_similarity(cfg, cfg), 1.0)
        self.assertEqual(judged, 3, f"judged {judged} size shapes, want 3 (table truncated?)")


# Integration: snippet_compare with new metrics


class TestSnippetCompareNewMetrics(unittest.TestCase):
    """Integration test: snippet_compare should include hybrid_score and cfg_similarity."""

    def setUp(self):
        """Set up in-memory DB."""
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine

        self.engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()

    def test_compare_includes_hybrid_and_cfg(self):
        """snippet_compare returns the exact hybrid and CFG metrics.

        Bounds-only assertions passed all-zeros and all-max compares
        alike.  Both codes normalize identically (Jaccard 1.0, shared
        tokens 4, CFG 1.0); raw Levenshtein is 600/7, so hybrid is
        0.4*100 + 0.6*(600/7) = 640/7.
        """
        s1 = require_value(snippet_add(self.session, "func1", "MOV EAX, 1\nRET"))
        s2 = require_value(snippet_add(self.session, "func2", "MOV EBX, 2\nRET"))
        result = snippet_compare(self.session, s1.checksum, s2.checksum)

        self.assertIsNotNone(result)
        assert result is not None  # narrow for the type checker
        comp = result["comparison"]
        self.assertEqual(comp["jaccard_similarity"], 1.0)
        # levenshtein_score is fuzz.ratio, whose (len-dist)/len formula
        # rounds 1 ulp above the literal 600.0/7.0 int/int division;
        # hybrid_score nevertheless lands bit-exactly on 640.0/7.0.
        # Pin the hybrid exactly (drift fails) and the ratio against
        # the same fuzz.ratio oracle the production path calls.
        from rapidfuzz import fuzz

        self.assertEqual(
            comp["levenshtein_score"],
            float(fuzz.ratio("MOV EAX, 1\nRET", "MOV EBX, 2\nRET")),
        )
        self.assertEqual(comp["hybrid_score"], 640.0 / 7.0)
        self.assertEqual(comp["cfg_similarity"], 1.0)
        self.assertEqual(comp["shared_normalized_tokens"], 4)


class TestSnippetLex(unittest.TestCase):
    """``snippet_lex`` fuses one lexer pass; it must not drift from the helpers.

    ``snippet_lex`` is the fused tokenizer every write path goes through
    (``snippet_prepare`` and, through it, ``snippet_add``/``snippet_add_batch``
    and the alias lookup).  It is the only place a stored checksum is
    computed, so a divergence from ``string_checksum``/``code_tokenize``
    would silently orphan every row an earlier version wrote.
    """

    def _sample(self):
        return [
            "push ebx\nmov eax, dword [esp+0x10]\npop ebx\nret",
            "; only a comment\n",
            "label:\n    jmp label\n    ret",
        ]

    def test_matches_the_separate_helpers(self):
        """One fused pass must yield what the two helpers yield."""
        judged = 0
        for code in self._sample():
            judged += 1
            with self.subTest(code=code):
                lexed = snippet_lex(code)
                self.assertIsNotNone(lexed)
                assert lexed is not None  # narrow for the type checker
                checksum, tokens = lexed
                self.assertEqual(checksum, string_checksum(code))
                self.assertEqual(tokens, code_tokenize(code))
        # An emptied sample list would iterate zero times and pass
        # having judged no lexing parity.
        self.assertEqual(judged, 3, f"judged {judged} lex samples, want 3 (sample truncated?)")

    def test_lexed_helpers_match_the_string_forms(self):
        """The no-relexing helpers must agree with their string twins.

        ``code_tokenize_lexed``/``string_normalize_lexed`` are the import
        hot path's entry points: they take an already-lexed stream, so a
        divergence from ``code_tokenize``/``string_normalize`` (each of
        which lexes the same code) would fingerprint and key rows
        differently depending on which path stored them. Feed each
        helper a one-shot iterator — not the materialized list — so a
        helper that secretly required a re-iterable list would fail
        here rather than only in a worker. A comment-only sample keeps
        the empty-token branch honest: both outputs must be the empty
        token list and the empty normalized string, not a crash.
        """
        from resembl.scoring import (
            code_tokenize_lexed,
            get_lexer,
            string_normalize,
            string_normalize_lexed,
        )

        judged = 0
        for code in (*self._sample(), "; only a comment\n"):
            judged += 1
            with self.subTest(code=code):
                stream = list(get_lexer().get_tokens(code))
                self.assertEqual(code_tokenize_lexed(iter(stream)), code_tokenize(code))
                self.assertEqual(
                    code_tokenize_lexed(iter(stream), normalize=False),
                    code_tokenize(code, normalize=False),
                )
                self.assertEqual(string_normalize_lexed(iter(stream)), string_normalize(code))
        self.assertEqual(judged, 4, f"judged {judged} lexed samples, want 4")

    def test_pre4_checksum_preserves_whitespace_the_current_one_collapses(self):
        """``string_checksum_pre_4`` is the key 4.0.0 left on older rows.

        Merge recognises a source row keyed by this checksum and
        re-keys it (``db_merge``), so the pre-4.0.0 recipe must stay
        byte-exact: whitespace included as written, unlike
        ``string_checksum`` which collapses it. Pin both directions —
        the two recipes disagree on double-spaced code, and the
        pre-4.0.0 recipe disagrees with itself on spacing variants the
        current recipe identifies. A helper that silently delegated to
        ``string_checksum`` would re-key no legacy row and skip every
        such row as corrupt instead.
        """
        from resembl.scoring import string_checksum_pre_4

        double_spaced = "mov eax,  1"
        single_spaced = "mov eax, 1"
        self.assertNotEqual(
            string_checksum_pre_4(double_spaced),
            string_checksum_pre_4(single_spaced),
            "pre-4.0.0 checksum must keep written whitespace distinct",
        )
        self.assertNotEqual(
            string_checksum_pre_4(double_spaced),
            string_checksum(double_spaced),
            "pre-4.0.0 checksum must not collapse to the current recipe",
        )
        # The current recipe identifies both spellings (pinned beside
        # the divergence so the contrast cannot drift together).
        self.assertEqual(string_checksum(double_spaced), string_checksum(single_spaced))
        # Deterministic and key-shaped: 64 lowercase hex, stable across calls.
        pre4 = string_checksum_pre_4(double_spaced)
        self.assertEqual(pre4, string_checksum_pre_4(double_spaced))
        self.assertRegex(pre4, r"\A[0-9a-f]{64}\Z")

    def test_empty_code_has_no_lexed_form(self):
        """Blank and whitespace-only code has nothing to fingerprint."""
        judged = 0
        for code in ("", "   ", "\n\t\n"):
            judged += 1
            with self.subTest(code=code):
                self.assertIsNone(snippet_lex(code))
                self.assertIsNone(snippet_prepare("name", code, 3))
        self.assertEqual(judged, 3, f"judged {judged} blank inputs, want 3 (table truncated?)")

    def test_bom_only_code_has_no_lexed_form(self):
        """A leading BOM is not part of the code, so BOM-only code is empty.

        normalize_unicode strips a leading BOM, so a file holding
        only a BOM (and padding) is blank code and must have no lexed
        form, not a stored snippet with empty code.
        """
        judged = 0
        for code in ("\ufeff", "\ufeff   ", "\ufeff\n"):
            judged += 1
            with self.subTest(code=code):
                self.assertIsNone(snippet_lex(code))
                self.assertIsNone(snippet_prepare("name", code, 3))
        self.assertEqual(judged, 3, f"judged {judged} BOM inputs, want 3 (table truncated?)")

    def test_prepare_agrees_with_standalone_fingerprint(self):
        """The batch-import path must fingerprint what ``code_create_minhash`` does."""
        # Hoisted out of the 9-case loop: re-importing per case paid a
        # sys.modules lookup and binding nine times for one name.
        from resembl.models import minhash_unpack

        judged = 0
        for code in self._sample():
            # The checksum does not depend on ``ngram``: lex it once per
            # code instead of once per (ngram, code) pair.
            expected_checksum = string_checksum(code)
            for ngram in (2, 3, 5):
                judged += 1
                with self.subTest(ngram=ngram, code=code):
                    prepared = snippet_prepare("fn", code, ngram)
                    expected = code_create_minhash(code, ngram_size=ngram)
                    self.assertIsNotNone(prepared)
                    assert prepared is not None  # narrow for the type checker

                    self.assertEqual(prepared[0], expected_checksum)
                    # Same fingerprint, same positions: count/perm is
                    # perm/perm = 1.0 exactly, so places=6 would hide
                    # a one-position drift (127/128 = 0.9921875 would
                    # fail, but a wider signature rounding would not
                    # be caught either) -- pin exact identity.
                    self.assertEqual(minhash_unpack(prepared[3]).jaccard(expected), 1.0)
        # 3 samples x 3 ngrams: an emptied sample or ngram table would
        # pass having judged no fingerprint parity.
        self.assertEqual(judged, 9, f"judged {judged} prepare cases, want 9 (table truncated?)")


class TestSnippetMatchesPayload(unittest.TestCase):
    """``snippet_matches_payload`` is the one wire shape find, find-batch and serve share."""

    def test_keys_and_match_records(self):
        from sqlmodel import Session, SQLModel, create_engine

        from resembl.core import snippet_add

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            snippet_add(session, "a", "MOV EAX, 1\nRET")
            snippet_add(session, "b", "MOV EBX, 2\nRET")
            num_candidates, matches = snippet_find_matches(session, "MOV EAX, 1\nRET", top_n=5)
            payload = snippet_matches_payload(num_candidates, matches)
        engine.dispose()

        self.assertEqual(list(payload), ["lsh_candidates", "matches"])
        self.assertEqual(payload["lsh_candidates"], num_candidates)
        self.assertEqual(len(payload["matches"]), len(matches))
        for record, (snippet, score) in zip(payload["matches"], matches, strict=True):
            self.assertEqual(list(record), ["checksum", "names", "score"])
            self.assertEqual(record["checksum"], snippet.checksum)
            self.assertEqual(record["names"], snippet.name_list)
            self.assertIsInstance(record["score"], float)
            self.assertEqual(record["score"], score)
        # The exact query ranks first, so the payload is not just well shaped.
        self.assertEqual(payload["matches"][0]["names"], ["a"])

    def test_no_matches_is_still_a_document(self):
        """An empty result set keeps the keys, so clients can render it."""
        payload = snippet_matches_payload(0, [])
        self.assertEqual(payload, {"lsh_candidates": 0, "matches": []})


class TestBatchJaccardBitParity(unittest.TestCase):
    """Vectorized batch Jaccard keeps the scalar bits on every lane.

    The stored-fingerprint contract is exact (``minhash_jaccard_batch``
    documents bit-for-bit identity with repeated ``minhash_jaccard``),
    so a lane is compared as raw float64 bits, not ``==``: a signed
    zero or last-bit drift must fail, not hide behind a forgiving
    fraction.  Synthetic packed blobs give interior lanes at odd
    permutation widths the corpus rarely reaches; chunk sizes that do
    not divide the candidate count leave a short final batch, so a
    spare-lane store/append or a dropped tail row fails here.
    """

    def test_batch_matches_scalar_bits_across_widths_and_chunks(self):
        """Batch count/divide equals scalar per blob, bit for bit.

        Non-vacuity: the expected lanes must include an interior
        value, a zero and the self-match, so a collapsed candidate
        set cannot pass on identical sentinel blobs.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch
        from resembl.scoring import MINHASH_MAGIC

        def pack(values: list[int]) -> bytes:
            n_values = len(values)
            return (
                MINHASH_MAGIC
                + struct.pack(">I", n_values)
                + struct.pack(">" + "I" * n_values, *values)
            )

        rng = random.Random(20261211)
        judged_widths = 0
        judged_chunks = 0
        for num_perm in (3, 7, 127, 129):
            judged_widths += 1
            with self.subTest(num_perm=num_perm):
                query_values = [rng.randrange(1 << 32) for _ in range(num_perm)]
                query = pack(query_values)
                candidates = [query, pack([0xFFFFFFFF] * num_perm)]
                for flips in range(10):
                    values = list(query_values)
                    for _ in range(flips * 3):
                        values[rng.randrange(num_perm)] = rng.randrange(1 << 32)
                    candidates.append(pack(values))
                candidates.append(query)
                expected = [minhash_jaccard(query, blob) for blob in candidates]
                self.assertEqual(expected[0], 1.0)
                self.assertTrue(
                    any(0.0 < value < 1.0 for value in expected),
                    "no interior expected lane; batch parity would be vacuous",
                )
                self.assertTrue(
                    any(value == 0.0 for value in expected),
                    "no zero expected lane; the zero lane is untested",
                )
                expected_bits = [struct.pack(">d", value) for value in expected]
                for chunk_size in (1, 2, 3, 7, 50_000):
                    judged_chunks += 1
                    with self.subTest(num_perm=num_perm, chunk_size=chunk_size):
                        batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
                        self.assertEqual(len(batch), len(candidates))
                        self.assertEqual(
                            [struct.pack(">d", value) for value in batch], expected_bits
                        )
                self.assertEqual(minhash_jaccard_batch(query, []), [])
                # chunk_size is the range() step over candidates: 0
                # would raise a bare range-step ValueError, negative
                # would silently yield [], and bool/float/NaN would
                # step by a non-int -- all must raise the named guard
                # before any lane is scored, even for an empty batch.
                for bad_chunk in (0, -3, True, 1.5, float("nan"), float("inf")):
                    with self.subTest(num_perm=num_perm, chunk_size=bad_chunk):
                        with self.assertRaisesRegex(ValueError, "chunk_size must be at least 1"):
                            cast("Any", minhash_jaccard_batch)(
                                query, candidates, chunk_size=bad_chunk
                            )
                        with self.assertRaisesRegex(ValueError, "chunk_size must be at least 1"):
                            cast("Any", minhash_jaccard_batch)(query, [], chunk_size=bad_chunk)
                self.assertEqual(
                    [struct.pack(">d", value) for value in minhash_jaccard_batch(query, [query])],
                    [struct.pack(">d", 1.0)],
                )
        # Vacuity guards: emptied width/chunk tables would pass having
        # judged no lane (4 widths x 5 chunks = 20 batch comparisons).
        self.assertEqual(judged_widths, 4, f"judged {judged_widths} widths, want 4")
        self.assertEqual(judged_chunks, 20, f"judged {judged_chunks} chunk cases, want 20")

    def test_batch_matches_scalar_bits_at_width_edges_and_fallback(self):
        """Batch lanes equal scalar at width edges; non-packed hands back.

        Widths 2 (packed floor), 8/16 (register widths), 128 (default)
        and 4096 (cap) pin the int64 count/divide at every lane width
        the packed form accepts; chunk sizes at/above the candidate
        count and one leaving a short final batch pin the tail.  Raw
        float64 bits (sign of zero included) are compared, never ``==``.

        The scalar fallback branch (a non-packed blob in the list or
        as the query) must raise exactly what scalar
        ``minhash_jaccard`` raises for that pair -- never a lane from
        the vectorized pass, and never a different error type.  A
        mixed list proves the fallback is per-pair: the packed lane
        before the bad one still scores, the bad lane raises.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch
        from resembl.scoring import MINHASH_MAGIC, code_create_minhash_batch

        def pack(values: list[int]) -> bytes:
            n_values = len(values)
            return (
                MINHASH_MAGIC
                + struct.pack(">I", n_values)
                + struct.pack(">" + "I" * n_values, *values)
            )

        def bits(values: list[float]) -> list[bytes]:
            return [struct.pack(">d", value) for value in values]

        rng = random.Random(4096)
        judged_widths = 0
        judged_chunks = 0
        for num_perm in (2, 8, 16, 128, 4096):
            judged_widths += 1
            with self.subTest(num_perm=num_perm):
                query_values = [rng.randrange(1 << 32) for _ in range(num_perm)]
                query = pack(query_values)
                # Zero-match lane differs from the query in every lane;
                # the one-match lane differs in all but the last.
                zero = pack([(value + 1) % (1 << 32) for value in query_values])
                one_off = list(query_values)
                one_off[-1] = (one_off[-1] + 1) % (1 << 32)
                candidates = [query, zero, pack(one_off)]
                expected = [minhash_jaccard(query, blob) for blob in candidates]
                # Non-vacuity at every width: self, zero and interior lanes.
                self.assertEqual(expected[0], 1.0)
                self.assertEqual(expected[1], 0.0)
                self.assertTrue(any(0.0 < value < 1.0 for value in expected))
                for chunk_size in (1, 2, 3, 50_000):
                    judged_chunks += 1
                    with self.subTest(chunk_size=chunk_size):
                        batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
                        self.assertEqual(len(batch), len(candidates))
                        self.assertEqual(bits(batch), bits(expected))
                # The pooled worker's batch form (``_reindex_prepare``
                # folds it per band) must pack byte-identically to
                # scalar ``code_create_minhash`` lanes, in order, at
                # this width -- including the empty-code sentinel lane.
                codes = ["MOV EAX, 1\nRET", "CPUID\nRET", ""]
                batched = code_create_minhash_batch(codes, num_perm=num_perm)
                scalar = [code_create_minhash(code, num_perm=num_perm) for code in codes]
                self.assertEqual(len(batched), len(codes))
                for lane, (got, want) in enumerate(zip(batched, scalar, strict=True)):
                    self.assertEqual(
                        got.digest().tolist(),
                        want.digest().tolist(),
                        f"num_perm={num_perm} lane={lane}: batch digest diverged from scalar",
                    )
        # An emptied width table would judge no width and pass.
        self.assertEqual(
            judged_widths, 5, f"judged {judged_widths} widths, want 5 (table truncated?)"
        )
        self.assertEqual(judged_chunks, 20, f"judged {judged_chunks} chunk cases, want 20")

        # Scalar fallback: a non-packed candidate (legacy pickle bytes)
        # raises the scalar error, whether alone or after a packed lane.
        import pickle

        from resembl.models import minhash_new

        legacy_obj = minhash_new(4)
        legacy_obj.update(b"legacy")
        legacy = pickle.dumps(legacy_obj)
        query = pack([1, 2, 3, 4])
        good = pack([1, 2, 3, 5])
        with self.assertRaises(ValueError):
            minhash_jaccard(query, legacy)
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(query, [legacy])
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(query, [good, legacy])
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(legacy, [query])
        # The packed lane ahead of the bad one scores identically alone.
        self.assertEqual(
            bits(minhash_jaccard_batch(query, [good])),
            bits([minhash_jaccard(query, good)]),
        )


class TestConcurrentMinHashFolds(unittest.TestCase):
    """Banded folds on one shared instance keep the sequential lanes.

    ``MinHash`` documents one instance may be shared across threads:
    the fold (scalar ``update`` and batched ``update_batch``) is
    serialized by the instance lock while hashing runs outside it, so
    concurrent folds of disjoint sets must compose to exactly the
    one-thread digest, lane for lane -- the stored-fingerprint
    contract is exact, and a lost lane (the pre-lock read-modify-write
    discard) corrupts it silently.  The batch-only concurrent test in
    ``test_minhash_equivalence`` accepts a lost update; this pins the
    stronger shipped claim for both fold forms at odd widths, with
    empty and single-item bands and more workers than jobs.

    Non-vacuity: a counting wrapper proves every band ran (a worker
    skipped would leave its lanes at the sequential fold's, or at the
    sentinel, indistinguishably if its items never moved a lane), and
    each band's items must move the digest from the sentinel, so a
    skipped band cannot hide behind lanes another band already set.
    """

    def test_concurrent_scalar_and_batch_folds_match_sequential_lanes(self):
        """Every worker's fold lands once; digest equals sequential bits."""
        import threading

        from resembl.minhash import MinHash

        rng = random.Random(20261211)
        judged = 0
        for num_perm in (1, 3, 7):
            for workers in (2, 5):
                for per_worker in (0, 1, 7):
                    judged += 1
                    with self.subTest(num_perm=num_perm, workers=workers, per_worker=per_worker):
                        bands = [
                            [rng.randbytes(rng.randint(1, 24)) for _ in range(per_worker)]
                            for _worker in range(workers)
                        ]
                        # Non-vacuity: a band alone must move lanes off
                        # the all-max sentinel a skipped fold would
                        # leave, or the equality below cannot see it
                        # dropped.
                        for band in bands:
                            if not band:
                                continue
                            probe = MinHash(num_perm=num_perm)
                            probe.update_batch(band)
                            # ``any``, not ``all``: the purpose is that
                            # the band moved the digest off the all-max
                            # sentinel a skipped fold would leave.  A
                            # lane whose permuted hash lands on
                            # ``0xFFFFFFFF`` is a legitimate folded
                            # value (the hash is masked to 32 bits), so
                            # requiring every lane below the sentinel
                            # would false-fail a correct fold.
                            self.assertTrue(
                                any(int(value) < (1 << 32) - 1 for value in probe.digest()),
                                "band leaves a sentinel lane; a skipped fold would hide",
                            )
                        for use_batch in (False, True):
                            with self.subTest(use_batch=use_batch):
                                sequential = MinHash(num_perm=num_perm)
                                for band in bands:
                                    if use_batch:
                                        sequential.update_batch(band)
                                    else:
                                        for item in band:
                                            sequential.update(item)
                                shared = MinHash(num_perm=num_perm)
                                barrier = threading.Barrier(workers)
                                ran: list[int] = []
                                ran_lock = threading.Lock()
                                failures: list[BaseException] = []

                                def fold(
                                    band: list[bytes],
                                    target: MinHash,
                                    gate: threading.Barrier,
                                    use_batch: bool,
                                    ran: list[int],
                                    ran_lock: threading.Lock,
                                    failures: list[BaseException],
                                ) -> None:
                                    """Fold one band; bound per-subtest via partial below."""
                                    try:
                                        gate.wait(timeout=30)
                                        if use_batch:
                                            target.update_batch(band)
                                        else:
                                            for item in band:
                                                target.update(item)
                                        with ran_lock:
                                            ran.append(1)
                                    except BaseException as exc:
                                        with ran_lock:
                                            failures.append(exc)

                                _fold = partial(
                                    fold,
                                    use_batch=use_batch,
                                    ran=ran,
                                    ran_lock=ran_lock,
                                    failures=failures,
                                )
                                # Daemon workers: the join below bounds
                                # each worker at 60s and then asserts it
                                # finished, but a non-daemon worker that
                                # somehow survives that verdict (a lock
                                # regression deadlocking the fold) would
                                # keep folding the shared instance after
                                # this subtest moved on and block
                                # interpreter exit indefinitely, turning
                                # one failed subtest into a hung suite.
                                # Daemon threads still join normally on
                                # the happy path above; they only stop
                                # holding the process hostage on the
                                # failure path the assert exists for.
                                threads = [
                                    threading.Thread(
                                        target=_fold, args=(band, shared, barrier), daemon=True
                                    )
                                    for band in bands
                                ]
                                for thread in threads:
                                    thread.start()
                                # Join every worker before asserting:
                                # asserting inside the join loop would
                                # abort on the first stuck worker and
                                # leave its peers folding the shared
                                # instance after this subtest moved on.
                                for thread in threads:
                                    thread.join(timeout=60)
                                for thread in threads:
                                    self.assertFalse(
                                        thread.is_alive(), "concurrent fold worker did not finish"
                                    )
                                if failures:
                                    raise failures[0]
                                # Every job ran exactly once: a band that
                                # never folded (or folded twice under a
                                # retry) cannot be told from the digest
                                # alone when its lanes were already minima.
                                self.assertEqual(len(ran), workers)
                                self.assertEqual(
                                    shared.digest().tolist(), sequential.digest().tolist()
                                )
        self.assertEqual(judged, 18, f"judged {judged} fold shapes, want 18")


class TestFindCandidateJaccardsChunkAlignment(unittest.TestCase):
    """Normalized find lanes stay aligned when chunks drop candidates.

    ``_find_candidate_jaccards`` walks ``_FIND_CANDIDATE_CHUNK`` at a
    time and drops unscorable rows (missing, corrupt, stale-perm)
    inside ``_candidate_blobs_scorable`` per chunk.  The exact
    find contract is positional ``(keys, jaccards)`` alignment plus
    raw float64 bits per surviving lane (scalar ``minhash_jaccard``
    oracle); chunk-independence alone over all-good rows cannot see
    a chunk-boundary misalignment, because every chunk agrees on the
    same wrong pairing.  Here each chunk size must return exactly
    the scorable keys in input order, each lane bit-equal to its
    own candidate's scalar Jaccard -- a blob/key shift in any chunk
    pairs a lane with the wrong key and fails on bits, not order.
    """

    def test_dropped_candidates_do_not_shift_surviving_chunk_lanes(self):
        """Missing/corrupt/stale rows drop per chunk; survivors keep keys+bits."""
        from sqlmodel import Session, SQLModel, create_engine, select

        from resembl import core as core_module
        from resembl.core import _find_candidate_jaccards, snippet_add_batch, snippet_prepare
        from resembl.models import Snippet, minhash_jaccard, minhash_pack
        from resembl.scoring import code_create_minhash

        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
                + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
            )
            for i in range(23)
        ]
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            prepared = [
                require_value(snippet_prepare(f"align_{i}", code, 3))
                for i, code in enumerate(codes)
            ]
            snippet_add_batch(session, prepared)
            session.commit()
            # One unscorable row per chunk size 3, plus a missing key
            # standing in for a row deleted mid-find.
            corrupt_at = (4, 9, 16)
            checksums = [item[0] for item in prepared]
            dropped = {checksums[i] for i in corrupt_at}
            stale = minhash_pack(code_create_minhash("NOP", num_perm=2))
            # Only checksum+minhash are read or mutated below; fetching
            # full Snippet rows pulled each row's code column through the
            # ORM for nothing (the same over-fetch get_by_name avoids).
            blobs = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
            self.assertEqual(len(blobs), 23)
            blobs[checksums[4]] = b"garbage-not-packed"
            blobs[checksums[9]] = stale
            blobs[checksums[16]] = b"RMLH" + struct.pack(">I", 128) + b"short"
            # One IN fetch for all corrupt rows instead of a PK lookup
            # (SELECT) per row; the dict above already proved all 23
            # checksums exist, and the length check pins this fetch so
            # a dropped row cannot mutate silently fewer lanes.
            from sqlmodel import col

            corrupt = list(
                session.exec(
                    select(Snippet).where(
                        col(Snippet.checksum).in_([checksums[key] for key in corrupt_at])
                    )
                ).all()
            )
            self.assertEqual(len(corrupt), len(corrupt_at))
            for row in corrupt:
                row.minhash = blobs[row.checksum]
            session.commit()
            session.expire_all()

            candidates = [*checksums[:10], "0" * 64, *checksums[10:]]
            packed = minhash_pack(code_create_minhash(codes[0]))
            expected_keys = [key for key in candidates if key not in dropped and key != "0" * 64]
            expected_bits = [
                struct.pack(">d", minhash_jaccard(packed, blobs[key])) for key in expected_keys
            ]
            self.assertEqual(len(expected_keys), 20)
            self.assertTrue(
                any(0.0 < struct.unpack(">d", bits)[0] < 1.0 for bits in expected_bits),
                "no interior lane; alignment check would pin only endpoints",
            )
            # pylint: disable-next=protected-access  # chunk size is the knob under test
            original = core_module._FIND_CANDIDATE_CHUNK
            judged_chunks = 0
            try:
                for chunk_size in (1, 3, original):
                    judged_chunks += 1
                    with self.subTest(chunk_size=chunk_size):
                        # pylint: disable-next=protected-access
                        core_module._FIND_CANDIDATE_CHUNK = chunk_size
                        keys, jaccards = _find_candidate_jaccards(session, candidates, packed, 128)
                        self.assertEqual(keys, expected_keys)
                        self.assertEqual(
                            [struct.pack(">d", value) for value in jaccards], expected_bits
                        )
                self.assertEqual(judged_chunks, 3, f"judged {judged_chunks} chunk sizes, want 3")
            finally:
                # pylint: disable-next=protected-access
                core_module._FIND_CANDIDATE_CHUNK = original
        finally:
            session.close()
            engine.dispose()


class TestFindRankingAcrossChunkBands(unittest.TestCase):
    """Find ranking/pruning equal the one-pass order across chunk bands.

    ``snippet_find_matches`` walks candidates in ``_FIND_CANDIDATE_CHUNK``
    fetches, re-sorts lanes by descending Jaccard, then scores in
    64-wide batches behind a top-n heap whose bound prunes later
    batches.  The chunk-alignment pins above stop at the
    ``(keys, jaccards)`` lanes and the tie pin in ``test_scaling``
    ranks only six rows in one chunk/batch, so a heap that evicted
    the earliest tied candidate, a bound that pruned a genuine
    top-n row in a later batch, or a chunk seam that dropped a
    band\'s lanes would pass while shipped finds (20,000-wide
    chunks) drift.  Here 70 identically scoring rows (byte-identical
    fingerprints, one exact hybrid score, so every eviction is a
    tie) span several fetches at chunk size 3 (23 fetches plus a
    1-row tail) and several 64-wide scoring batches at the shipped
    chunk size; every truncated ``top_n`` must be the stable prefix
    of the full ranking, bit-identical across chunk sizes, and the
    candidate count must name every row once.  Ruled out: the
    all-tied fixture cannot distinguish score order, so the exact
    single-score pin and the stable-prefix checks are what bite --
    a fault that kept the wrong tied rows fails the prefix, a fault
    that dropped a band fails the count/length.
    """

    def test_tied_ranking_is_stable_prefix_across_chunks_and_batches(self):
        """Tied top-n is chunk-invariant stable prefix; no row lost/duplicated."""
        from sqlmodel import Session, SQLModel, create_engine

        from resembl import core as core_module
        from resembl.core import snippet_add_batch, snippet_find_matches, snippet_prepare

        labels = [f"aaa{i:02d}" for i in range(70)]
        self.assertEqual(len(labels), 70, f"judged {len(labels)} tied rows, want 70")
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            items = [snippet_prepare(lbl, f"{lbl}:\n    ret", 3) for lbl in labels]
            snippet_add_batch(session, [i for i in items if i])
            session.commit()
            query = "ggg:\n    ret"
            # pylint: disable-next=protected-access  # chunk size is the knob under test
            original = core_module._FIND_CANDIDATE_CHUNK
            judged_chunks = 0
            full_orders: list[list[str]] = []
            try:
                for chunk_size in (3, original):
                    judged_chunks += 1
                    with self.subTest(chunk_size=chunk_size):
                        # pylint: disable-next=protected-access
                        core_module._FIND_CANDIDATE_CHUNK = chunk_size
                        count, full = snippet_find_matches(session, query, top_n=len(labels))
                        self.assertEqual(count, len(labels), "candidate count lost rows")
                        self.assertEqual(len(full), len(labels))
                        checksums = [snippet.checksum for snippet, _score in full]
                        self.assertEqual(
                            len(set(checksums)),
                            len(labels),
                            "a tied row was duplicated or dropped across bands",
                        )
                        scores = [struct.pack(">d", score) for _snippet, score in full]
                        self.assertEqual(
                            len(set(scores)),
                            1,
                            "fixture scores diverged; tie eviction would be vacuous",
                        )
                        full_orders.append(checksums)
                        for top_n in (1, 2, 3, 64, 65):
                            _, matches = snippet_find_matches(session, query, top_n=top_n)
                            self.assertEqual(
                                [snippet.checksum for snippet, _score in matches],
                                checksums[:top_n],
                                f"top_n={top_n} at chunk={chunk_size} is not the stable "
                                "prefix of the full ranking",
                            )
                            self.assertEqual(
                                [struct.pack(">d", score) for _snippet, score in matches],
                                scores[:top_n],
                            )
                self.assertEqual(judged_chunks, 2, f"judged {judged_chunks} chunks, want 2")
            finally:
                # pylint: disable-next=protected-access
                core_module._FIND_CANDIDATE_CHUNK = original
            self.assertEqual(
                full_orders[0],
                full_orders[1],
                "full tied ranking diverged between chunk sizes 3 and shipped",
            )
        finally:
            session.close()
            engine.dispose()


class TestDbUrlMask(unittest.TestCase):
    """db_url_mask hides credentials before URLs reach output/messages."""

    def test_masks_password(self):
        from resembl.paths import db_url_mask

        self.assertEqual(
            db_url_mask("postgresql+pg8000://user:secret@db.example.com/resembl"),
            "postgresql+pg8000://user:***@db.example.com/resembl",
        )

    def test_leaves_clean_urls_unchanged(self):
        from resembl.paths import db_url_mask

        judged = 0
        for url in (
            "sqlite:///assembly.db",
            "sqlite:////absolute/path/db.sqlite",
            "duckdb:///file.db",
            "postgresql+pg8000://db.example.com/resembl",
            "postgresql+pg8000://user@host:5432/db",
        ):
            judged += 1
            self.assertEqual(db_url_mask(url), url)
        self.assertEqual(judged, 5, f"judged {judged} clean urls, want 5 (table truncated?)")

    def test_masks_password_and_query_values_and_keeps_path(self):
        from resembl.paths import db_url_mask

        masked = db_url_mask("mysql://bob:hunter2@host:3306/db?charset=utf8")
        self.assertEqual(masked, "mysql://bob:***@host:3306/db?charset=***")


class TestRawFindCandidateJaccardsChunkAlignment(unittest.TestCase):
    """Raw-token find lanes stay aligned and bit-exact per chunk.

    ``_find_candidate_raw_jaccards`` re-fingerprints each candidate from
    its stored code with normalization off and scores through the
    vectorized batch, keeping only lanes at threshold.  The exact
    contract is positional ``(keys, jaccards)`` alignment plus raw
    float64 bits per surviving lane (scalar ``minhash_jaccard`` over a
    scalar ``code_create_minhash(..., normalize=False)`` oracle); a
    normalized fingerprint leaking into a raw lane, a chunk-boundary
    drop/duplication, or a threshold cut applied before scoring is
    invisible to the normalized-twin test in this file but fails here.
    A vanished checksum (row deleted mid-find) must drop out without
    shifting its neighbours at every chunk size, including a short
    final batch.  Non-vacuity: an exact-text lane at 1.0, an interior
    lane and a below-threshold lane are all present, and ``perm=97``
    is non-dyadic so a float32/reassociated lane changes bits.
    """

    def test_raw_lanes_match_scalar_bits_across_chunks_and_threshold(self):
        """Raw lanes equal scalar bits; threshold keeps only >= lanes."""
        from sqlmodel import Session, SQLModel, create_engine, select

        from resembl import core as core_module
        from resembl.core import (
            _find_candidate_raw_jaccards,
            snippet_add_batch,
            snippet_prepare,
        )
        from resembl.models import Snippet, minhash_jaccard, minhash_pack

        query = "MOV EAX, 999\nMOV EBX, 2\nADD EAX, EBX\nVPXOR xmm0, xmm1\nRET"
        codes = [
            "\n".join(
                [
                    f"MOV EAX, {i}\nMOV EBX, {j % 7}\nADD EAX, EBX\nVPXOR xmm{j % 3}, xmm1"
                    for j in range(6)
                ]
            )
            + "\nRET"
            for i in range(22)
        ] + [query]
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            prepared = [
                require_value(snippet_prepare(f"raw_{i}", code, 3, 97))
                for i, code in enumerate(codes)
            ]
            snippet_add_batch(session, prepared)
            session.commit()
            # One column fetch (checksum, code) serves both the
            # candidate list and the oracle fingerprints: the old pair
            # of scans re-read every row, and the full-entity scan
            # materialized names/minhash/tags the oracle never reads.
            pairs = list(session.exec(select(Snippet.checksum, Snippet.code)).all())
            candidates = [checksum for checksum, _code in pairs]
            self.assertEqual(len(candidates), len(codes))
            query_packed = minhash_pack(
                code_create_minhash(query, False, ngram_size=3, num_perm=97)
            )
            expected_by_key = {}
            for checksum, code in pairs:
                stored = minhash_pack(code_create_minhash(code, False, ngram_size=3, num_perm=97))
                expected_by_key[checksum] = minhash_jaccard(query_packed, stored)
            expected = [expected_by_key[key] for key in candidates]
            self.assertIn(1.0, expected, "exact-text lane missing; check would be vacuous")
            self.assertTrue(
                any(0.0 < value < 1.0 for value in expected),
                "no interior raw lane; bit parity would be vacuous",
            )
            # ``expected`` is already ``expected_by_key`` projected over
            # ``candidates`` in the same order, so its distinct count is the
            # same set's count without a second dict-lookup pass.
            self.assertGreater(
                len(set(expected)),
                3,
                "raw lanes collapsed; bit parity would be vacuous",
            )
            vanished = "0" * 64
            self.assertNotIn(vanished, candidates)
            ordered = [*candidates[:5], vanished, *candidates[5:]]
            expected_keys = candidates
            expected_bits = [struct.pack(">d", value) for value in expected]
            # pylint: disable-next=protected-access  # chunk size is the knob under test
            original = core_module._FIND_RAW_CANDIDATE_CHUNK
            judged_chunks = 0
            try:
                for chunk_size in (1, 3, 5, original):
                    judged_chunks += 1
                    with self.subTest(chunk_size=chunk_size):
                        # pylint: disable-next=protected-access
                        core_module._FIND_RAW_CANDIDATE_CHUNK = chunk_size
                        keys, jaccards = _find_candidate_raw_jaccards(
                            session, ordered, query, 0.0, 3, 97
                        )
                        self.assertEqual(keys, expected_keys)
                        self.assertEqual(
                            [struct.pack(">d", value) for value in jaccards], expected_bits
                        )
                self.assertEqual(judged_chunks, 4, f"judged {judged_chunks} chunk sizes, want 4")
                # pylint: disable-next=protected-access
                core_module._FIND_RAW_CANDIDATE_CHUNK = 3
                keys, jaccards = _find_candidate_raw_jaccards(session, ordered, query, 1.0, 3, 97)
                self.assertEqual(len(keys), 1)
                self.assertEqual(expected_by_key[keys[0]], 1.0)
                self.assertEqual(
                    [struct.pack(">d", value) for value in jaccards],
                    [struct.pack(">d", 1.0)],
                )
                interior_threshold = sorted(expected)[len(expected) // 2]
                want = [value for value in expected if value >= interior_threshold]
                self.assertTrue(any(0.0 < value < 1.0 for value in want))
                self.assertLess(len(want), len(expected))
                keys, jaccards = _find_candidate_raw_jaccards(
                    session, ordered, query, interior_threshold, 3, 97
                )
                self.assertEqual(
                    keys,
                    [k for k in candidates if expected_by_key[k] >= interior_threshold],
                )
                self.assertEqual(
                    [struct.pack(">d", value) for value in jaccards],
                    [struct.pack(">d", value) for value in want],
                )
            finally:
                # pylint: disable-next=protected-access
                core_module._FIND_RAW_CANDIDATE_CHUNK = original
        finally:
            session.close()
            engine.dispose()


class TestNormalizeWhitespaceCollapse(unittest.TestCase):
    """Regression: string_normalize collapses whitespace (docs/api_reference.md)."""

    def test_spacing_variants_share_checksum(self):
        variants = [
            "mov eax, 1",
            "mov  eax,   1",
            "mov\teax,\t1",
            "  mov eax, 1  ",
        ]
        checksums = {string_checksum(v) for v in variants}
        self.assertEqual(len(checksums), 1, f"spacing variants diverged: {checksums}")


class TestDocumentedRegistersNormalize(unittest.TestCase):
    """Every register docs/api_reference.md names for code_tokenize becomes REG."""

    def test_each_named_register_tokenizes_as_reg(self):
        reference = os.path.join(os.path.dirname(__file__), "..", "docs", "api_reference.md")
        with open(reference, encoding="utf-8") as source:
            text = source.read()
        start = text.index("### `code_tokenize(")
        entry = text[start : text.index("\n### ", start + 1)]
        sentence = _SUPPORTS_RE.search(entry)
        assert sentence is not None
        supported = sentence.group()
        register_re = _REGISTER_RE
        names = {
            name
            for span in _BACKTICK_RE.findall(supported)
            for name in span.split("/")
            if register_re.fullmatch(name)
        }
        # The doc names most registers only as range endpoints
        # (``r0`` to ``r15``), so the literal spans above tested 29 of
        # the 209 promised names: a normalization table that dropped
        # an interior register (``r7``, ``x17``, ``ft5`` ...) passed
        # here.  Expand every en-dash range between backticked
        # endpoints to each register it names; a range whose prefix
        # changes or whose start exceeds its end fails instead of
        # silently testing fewer names than the doc promises.
        for lo_prefix, lo_text, hi_prefix, hi_text in _REGISTER_RANGE_RE.findall(supported):
            self.assertEqual(
                lo_prefix, hi_prefix, f"range {lo_prefix}{lo_text}..{hi_prefix}{hi_text}"
            )
            lo, hi = int(lo_text), int(hi_text)
            self.assertLessEqual(lo, hi, f"range {lo_prefix}{lo_text}..{hi_prefix}{hi_text}")
            names.update(f"{lo_prefix}{value}" for value in range(lo, hi + 1))
        self.assertIn("sp", names)
        # Endpoint-only extraction once found 29 names; the ranges the
        # doc actually promises cover far more.  Pin the exact count,
        # not a floor, and the judged count against that same literal:
        # a floor of 100 passed a rewording that shrank the set to
        # 101 names (dropping ~108 promised registers silently), and
        # ``judged == len(names)`` derived the expected count from the
        # extraction itself, so it could never fail.  A doc change
        # that adds registers must move this literal in the same
        # change, as every other judged-table pin in this suite does.
        self.assertEqual(len(names), 209, f"extracted {len(names)} registers, want 209")
        judged = 0
        for name in sorted(names):
            judged += 1
            with self.subTest(register=name):
                self.assertEqual(code_tokenize(f"mov {name}, r0"), ["MOV", "REG", "REG"])
        self.assertEqual(judged, 209, f"judged {judged} registers, want 209 (table truncated?)")


class TestCfgDuplicateEdge(unittest.TestCase):
    """Regression: conditional branch to the fallthrough block is one edge."""

    def test_branch_to_next_block_single_edge(self):
        cfg = cfg_extract("JZ foo\nfoo:\nMOV EBX, 2")
        self.assertEqual(cfg["adj"], {0: [1], 1: []})
        self.assertEqual(cfg["num_edges"], 1)


def _packed_lanes(values: list[int]) -> bytes:
    """Pack integer lanes in the compact ``RMLH`` format the batch reads."""
    n_values = len(values)
    return b"RMLH" + struct.pack(">I", n_values) + struct.pack(f">{n_values}I", *values)


class TestBandedReindexExactness(unittest.TestCase):
    """Banded ``db_reindex(jobs>1)`` bytes equal the one-thread bytes.

    The process-pool form must submit every batch exactly once, in row
    order, and write byte-identical fingerprints; destinations are
    pre-filled with noise over odd shapes (including fewer rows than
    batches), so an unwritten row, a band starting one row late, or a
    silent sequential fallback (no job submitted) fails instead of
    comparing the one-thread code with itself.
    """

    def test_banded_reindex_matches_one_thread_bytes_every_job_once(self):
        """Drive real ``db_reindex`` through a counting inline pool."""
        import concurrent.futures  # pylint: disable=import-outside-toplevel
        import json  # pylint: disable=import-outside-toplevel
        from unittest.mock import patch  # pylint: disable=import-outside-toplevel

        from sqlmodel import Session, SQLModel, create_engine, select

        from resembl.core import _reindex_prepare, db_reindex, snippet_prepare
        from resembl.models import Snippet

        class InlineCountingExecutor(concurrent.futures.ProcessPoolExecutor):
            """Pool stand-in: runs submits inline; records each job once."""

            # pylint: disable=arguments-differ,super-init-not-called,unused-argument
            def __init__(self, *args: object, **kwargs: object) -> None:
                self.submitted: list[object] = []

            def submit(self, fn, *args: object, **kwargs: object):  # type: ignore[override]
                self.submitted.append(args[0] if args else None)
                fut: concurrent.futures.Future = concurrent.futures.Future()
                try:
                    fut.set_result(fn(*args, **kwargs))
                except BaseException as exc:  # pylint: disable=broad-exception-caught
                    fut.set_exception(exc)
                return fut

            def shutdown(self, wait: bool = True, **kwargs: object) -> None:
                return None

            # pylint: enable=arguments-differ,super-init-not-called,unused-argument

        judged = 0
        for num_rows, batch_size, jobs in ((11, 5, 2), (3, 2, 8)):
            judged += 1
            with self.subTest(num_rows=num_rows, batch_size=batch_size, jobs=jobs):
                codes = [
                    "\n".join(
                        [f"mov eax, {j % (i % 7 + 3)}" for j in range(12)]
                        + [f"op_{i % 11} reg{j}" for j in range(i % 13)]
                        + [f"extra_{i} eax"]
                    )
                    for i in range(num_rows)
                ]
                engine = create_engine("sqlite:///:memory:")
                SQLModel.metadata.create_all(engine)
                with Session(engine) as session:
                    noise = b"noise-not-a-fingerprint"
                    expected: dict[str, bytes] = {}
                    for index, code in enumerate(codes):
                        item = snippet_prepare(f"band_{index}", code, 3)
                        if item is None:
                            self.fail("snippet_prepare rejected a fixture code")
                        checksum, name, stored_code = item[0], item[1], item[2]
                        session.add(
                            Snippet(
                                checksum=checksum,
                                names=json.dumps([name]),
                                code=stored_code,
                                minhash=noise,
                                tags="[]",
                                collection=None,
                            )
                        )
                        # ``item[3]`` is the packed fingerprint from the
                        # one lex ``snippet_prepare`` already paid;
                        # re-deriving it via ``code_create_minhash``
                        # re-lexed and re-hashed every code for the same
                        # bytes (``_reindex_prepare``'s batch path is
                        # still cross-checked against this scalar one).
                        expected[checksum] = item[3]
                    self.assertEqual(len(set(expected.values())), num_rows)
                    session.commit()
                    # Only checksum+code are read below; fetching full
                    # Snippet rows pulled each row's minhash/names/tags
                    # through the ORM for nothing.
                    ordered_rows = list(
                        session.exec(
                            select(Snippet.checksum, Snippet.code).order_by(Snippet.checksum)
                        ).all()
                    )
                    seq_codes = [code for _checksum, code in ordered_rows]
                    seq_blobs = _reindex_prepare((seq_codes, 3, 128))
                    self.assertEqual(
                        seq_blobs, [expected[checksum] for checksum, _code in ordered_rows]
                    )
                    counting = InlineCountingExecutor()
                    with patch(
                        "concurrent.futures.ProcessPoolExecutor",
                        lambda *a, _c=counting, **k: _c,
                    ):
                        result = db_reindex(session, batch_size=batch_size, jobs=jobs)
                    self.assertIsNone(result.get("error"), result)
                    self.assertEqual(result["num_reindexed"], num_rows)
                    expected_batches = -(-num_rows // batch_size)
                    self.assertEqual(len(counting.submitted), expected_batches)
                    submitted_codes: list[str] = []
                    for job in counting.submitted:
                        if not isinstance(job, tuple) or len(job) != 3:
                            self.fail(f"malformed band job: {job!r}")
                        submitted_codes.extend(job[0])
                    self.assertEqual(submitted_codes, seq_codes)
                    session.expire_all()
                    stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
                    self.assertEqual(stored, expected)
                    self.assertNotIn(noise, stored.values())
                engine.dispose()
        self.assertEqual(judged, 2, f"judged {judged} band shapes, want 2 (table truncated?)")


class TestBandedReindexAtCapExactness(unittest.TestCase):
    """Bands at the in-flight cap apply in submission order, not completion.

    ``db_reindex(jobs>1)`` keeps ``jobs * 2`` bands in flight; a sibling
    pin completes every band at submit time in order, so a consumer
    that applied completions instead of the oldest band cannot be
    caught there.  This pin holds each band pending and finishes the
    newest first (reverse completion within each window) while running
    the real ``_reindex_prepare`` worker, over more bands than the cap
    (13 rows / batch 2 / jobs 2 = 7 bands, cap 4) so refills run too.
    Destinations start as noise over distinct expected blobs, every
    band must be submitted exactly once in keyset order, and the pool
    must be built at ``jobs`` -- a silent sequential fallback compares
    the one-thread code with itself and fails the submission count.
    """

    def test_banded_reindex_at_cap_applies_bands_in_submission_order(self):
        """Drive real ``db_reindex`` at cap through a reverse-completion pool."""
        import concurrent.futures  # pylint: disable=import-outside-toplevel
        import json  # pylint: disable=import-outside-toplevel
        from collections.abc import Callable  # pylint: disable=import-outside-toplevel
        from unittest.mock import patch  # pylint: disable=import-outside-toplevel

        from sqlmodel import Session, SQLModel, create_engine, select

        from resembl.core import _reindex_prepare, db_reindex, snippet_prepare
        from resembl.models import Snippet

        class _ReverseCompletionFuture(concurrent.futures.Future):
            """Future that finishes later siblings before answering its own result."""

            def __init__(self, pool: object, index: int) -> None:
                super().__init__()
                self._pool = cast("_ReverseCompletionPool", pool)
                self._index = index

            def result(self, timeout: float | None = None) -> object:  # type: ignore[override]
                self._pool.finish_through(self._index)
                return super().result(timeout)

        class _ReverseCompletionPool(concurrent.futures.ProcessPoolExecutor):
            """Pool stand-in: work runs lazily, newest pending band first."""

            # pylint: disable=arguments-differ,super-init-not-called,unused-argument
            def __init__(self, *args: object, **kwargs: object) -> None:
                self.requested_workers: object = kwargs.get("max_workers")
                self.pending: list[
                    tuple[_ReverseCompletionFuture, Callable[..., object], tuple[object, ...]]
                ] = []
                self.submitted: list[object] = []
                self.finished: list[int] = []

            def submit(
                self, fn: Callable[..., object], *args: object, **kwargs: object
            ) -> concurrent.futures.Future:
                self.submitted.append(args[0] if args else None)
                future = _ReverseCompletionFuture(self, len(self.pending))
                self.pending.append((future, fn, args))
                return future

            def finish_one(self, entry: int) -> None:
                future, fn, args = self.pending[entry]
                if future.done():
                    return
                self.finished.append(entry)
                try:
                    value = fn(*args)
                except BaseException as exc:  # pylint: disable=broad-exception-caught
                    future.set_exception(exc)
                else:
                    future.set_result(value)  # type: ignore[arg-type]

            def finish_through(self, index: int) -> None:
                """Finish every band up to *index*, newest first (reverse order)."""
                for entry in range(len(self.pending) - 1, index - 1, -1):
                    self.finish_one(entry)

            def shutdown(self, wait: bool = True, **kwargs: object) -> None:
                return None

            # pylint: enable=arguments-differ,super-init-not-called,unused-argument

        num_rows, batch_size, jobs = 13, 2, 2
        self.assertGreaterEqual(
            -(-num_rows // batch_size),
            2 * jobs,
            "fixture never reaches the in-flight cap; cap path untested",
        )
        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 7 + 3)}" for j in range(12)]
                + [f"op_{i % 11} reg{j}" for j in range(i % 13)]
                + [f"extra_{i} eax"]
            )
            for i in range(num_rows)
        ]
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            noise = b"noise-not-a-fingerprint"
            expected: dict[str, bytes] = {}
            for index, code in enumerate(codes):
                item = snippet_prepare(f"cap_{index}", code, 3)
                self.assertIsNotNone(item, "snippet_prepare rejected a fixture code")
                assert item is not None
                checksum, name, stored_code = item[0], item[1], item[2]
                session.add(
                    Snippet(
                        checksum=checksum,
                        names=json.dumps([name]),
                        code=stored_code,
                        minhash=noise,
                        tags="[]",
                        collection=None,
                    )
                )
                # Reuse the packed fingerprint from the one lex
                # ``snippet_prepare`` already paid (see the banded
                # sibling above); a second ``code_create_minhash``
                # pass re-lexed every code for identical bytes.
                expected[checksum] = item[3]
            self.assertEqual(
                len(set(expected.values())),
                num_rows,
                "distinctness collapsed; byte compare would be vacuous",
            )
            session.commit()
            # Only checksum+code are read below; fetching full Snippet
            # rows pulled names/minhash/tags through the ORM for nothing.
            ordered_rows = list(
                session.exec(
                    select(Snippet.checksum, Snippet.code).order_by(Snippet.checksum)
                ).all()
            )
            seq_codes = [code for _checksum, code in ordered_rows]
            self.assertEqual(
                _reindex_prepare((seq_codes, 3, 128)),
                [expected[checksum] for checksum, _code in ordered_rows],
                "sequential worker already diverges; cap check would be vacuous",
            )
            pool = _ReverseCompletionPool(max_workers=jobs)
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, **k: pool,
            ):
                result = db_reindex(session, batch_size=batch_size, jobs=jobs)
            self.assertIsNone(result.get("error"), result)
            self.assertEqual(pool.requested_workers, jobs, "banded shape named here never ran")
            self.assertEqual(len(pool.submitted), 7, "every band must submit exactly once")
            submitted_codes: list[str] = []
            for job in pool.submitted:
                self.assertIsInstance(job, tuple)
                assert isinstance(job, tuple) and len(job) == 3, f"malformed band job: {job!r}"
                submitted_codes.extend(job[0])
            self.assertEqual(submitted_codes, seq_codes)
            self.assertTrue(pool.finished, "fake pool never finished a job")
            self.assertNotEqual(
                pool.finished,
                sorted(pool.finished),
                "fake pool never reordered completions; ordering check vacuous",
            )
            self.assertEqual(result["num_reindexed"], num_rows)
            session.expire_all()
            stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
            self.assertEqual(
                stored,
                expected,
                "cap-shaped reindex bytes diverged from one-thread order",
            )
            self.assertNotIn(noise, stored.values())
        engine.dispose()


class TestSimilarityEstimateLanes(unittest.TestCase):
    """Pairwise NumPy lanes equal the exact rational mean, bit-for-bit.

    ``_similarity_estimate`` counts equal lanes per pair in lanes and
    divides once; the reference sums integer counts and divides via
    ``Fraction``, so a lane summing per-pair floats (blocked
    reduction, last bit build-dependent) fails at non-dyadic 100 perms.
    The naive float mean is asserted to differ, so the check is not
    vacuous; interior and zero pairs keep it off the endpoints.
    """

    def test_similarity_estimate_lanes_match_exact_rational_mean(self):
        """Drive real ``_similarity_estimate`` over hand-built lanes."""
        import json  # pylint: disable=import-outside-toplevel
        from fractions import Fraction  # pylint: disable=import-outside-toplevel

        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import _similarity_estimate
        from resembl.models import Snippet

        perm = 100
        rows = [
            [0] * perm,
            [1] * perm,
            [0] * 50 + [1] * 50,
            [0] * 25 + [1] * 75,
            [1] * 25 + [0] * 75,
            [2] * perm,
            [0] * 10 + [2] * 90,
            [3] * perm,
            [0] * 33 + [3] * 67,
            [1] * 17 + [2] * 83,
        ]
        # Literal pins: ``sampled == len(rows)`` and the rational
        # reference below both derive from this table, so a truncated
        # table would still pass by construction.  Pin the judged
        # units themselves, as every other table in this suite does.
        self.assertEqual(len(rows), 10, f"judged {len(rows)} lane rows, want 10 (table truncated?)")
        n_rows = len(rows)
        pair_counts = [
            sum(1 for a, b in zip(rows[i], rows[j], strict=True) if a == b)
            for i in range(n_rows)
            for j in range(i + 1, n_rows)
        ]
        n_pairs = len(pair_counts)
        self.assertEqual(n_pairs, 45, f"judged {n_pairs} lane pairs, want 45 (table truncated?)")
        self.assertTrue(any(0 < count < perm for count in pair_counts))
        self.assertTrue(any(count == 0 for count in pair_counts))
        expected = float(Fraction(sum(pair_counts), perm * n_pairs))
        self.assertTrue(0.0 < expected < 1.0)
        naive = sum(count / perm for count in pair_counts) / n_pairs
        self.assertNotEqual(struct.pack(">d", naive), struct.pack(">d", expected))
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for index, values in enumerate(rows):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([f"row_{index}"]),
                        code=f"MOV EAX, {index}",
                        minhash=_packed_lanes(values),
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            result, sampled = _similarity_estimate(session, sample_size=1000)
        self.assertEqual(sampled, len(rows))
        self.assertIsNotNone(result)
        self.assertEqual(struct.pack(">d", result), struct.pack(">d", expected))

    def test_mixed_sample_skips_corrupt_and_stale_lanes(self):
        """Survivors beside corrupt/stale rows keep the exact rational mean.

        The clean-sample pin above cannot see a drop fault: admitting a
        stale-perm or trailing-bytes row, or scoring a skipped lane
        against the wrong survivor, moves the sampled count and the
        mean's denominator while every well-formed pair stays exact.
        Bad rows sit between survivors in checksum order so a shift
        pairs lanes with the wrong row; the oracle is an independent
        ``Fraction`` mean over exactly the genuine lanes at a
        non-dyadic perm (97), compared as raw float64 bits.
        """
        import json  # pylint: disable=import-outside-toplevel
        from fractions import Fraction  # pylint: disable=import-outside-toplevel

        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import _similarity_estimate
        from resembl.models import Snippet

        perm = 97
        survivor_rows = [
            [7] * perm,
            [7] * 50 + [8] * 47,
            [9] * perm,
            [7] + [9] * 96,
        ]
        self.assertEqual(len(survivor_rows), 4, "judged survivor lanes, want 4")
        total = 0
        interior_pair = False
        for index, left in enumerate(survivor_rows):
            for right in survivor_rows[index + 1 :]:
                pair_equal = sum(1 for a, b in zip(left, right, strict=True) if a == b)
                total += pair_equal
                interior_pair = interior_pair or 0 < pair_equal < perm
        pairs = len(survivor_rows) * (len(survivor_rows) - 1) // 2
        self.assertEqual(pairs, 6, f"judged survivor pairs {pairs}, want 6")
        expected = float(Fraction(total, perm * pairs))
        self.assertTrue(0.0 < expected < 1.0, "mean not interior; bits check vacuous")
        self.assertTrue(interior_pair, "no interior survivor pair; skipped-lane shift would hide")
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            stored = [
                _packed_lanes(survivor_rows[0]),
                _packed_lanes([7] * 4),
                b"garbage-not-packed",
                _packed_lanes(survivor_rows[1]),
                _packed_lanes(survivor_rows[2]) + b"XX",
                _packed_lanes(survivor_rows[2]),
                _packed_lanes(survivor_rows[3]),
            ]
            self.assertEqual(len(stored), 7, "judged stored rows, want 7")
            for index, blob in enumerate(stored):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([f"mix_{index}"]),
                        code=f"MOV EAX, {index}",
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            result, sampled = _similarity_estimate(session, sample_size=1000)
        self.assertEqual(sampled, len(survivor_rows))
        self.assertIsNotNone(result)
        self.assertEqual(struct.pack(">d", result), struct.pack(">d", expected))


class TestBandedImportExactness(unittest.TestCase):
    """Banded ``import --jobs > 0`` bytes equal ``--jobs 0``, every job once.

    The process-pool form prepares files in workers and must consume
    results in submission order (never completion order), submit
    every file exactly once, and store byte-identical rows to the
    one-thread run -- row order drives later score ties and the
    alias merge of a duplicate pair.  A recording fake pool finishes
    the latest pending future first (completion order reversed in
    each window, refills included) while running the real
    ``_import_prepare_file`` worker, so consuming completions, a
    refill that skipped/repeated a file, or a silent sequential
    fallback (nothing submitted) fails instead of comparing the
    one-thread code with itself.  The duplicate pair straddles the
    in-flight window (``max(jobs * 4, 16)`` = 16 at jobs=4): the twin
    of file 0 sits at index 16, so a reversed consumer would record
    the merged names twin-first.
    """

    def test_banded_import_matches_one_thread_bytes_every_job_once(self):
        """Drive real ``import_cmd`` at jobs=0 vs jobs=4 through a fake pool."""
        import json  # pylint: disable=import-outside-toplevel
        import os as _os
        import tempfile  # pylint: disable=import-outside-toplevel
        from collections import deque  # pylint: disable=import-outside-toplevel
        from concurrent.futures import FIRST_COMPLETED, Future
        from typing import Self
        from unittest.mock import patch  # pylint: disable=import-outside-toplevel

        from sqlalchemy.orm import Session as _OrmSession  # pylint: disable=import-outside-toplevel
        from sqlmodel import Session as _Session  # pylint: disable=import-outside-toplevel
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text  # pylint: disable=import-outside-toplevel

        from resembl import cli as cli_module  # pylint: disable=import-outside-toplevel
        from resembl import database as database_module  # pylint: disable=import-outside-toplevel

        class _LatestFirstPool:
            """Holds work pending; the patched ``wait`` finishes newest first."""

            def __init__(self) -> None:
                self.pending: deque = deque()
                self.by_future: dict = {}
                self.slot_of: dict = {}
                self.submitted: list = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(self, fn, arg):  # type: ignore[no-untyped-def]
                future: Future = Future()
                entry = (future, fn, arg)
                self.slot_of[future] = len(self.pending)
                self.pending.append(entry)
                self.by_future[future] = entry
                self.submitted.append(arg)
                return future

        pools: list[_LatestFirstPool] = []
        finished: list[str] = []

        def make_pool(*_args: object, **_kwargs: object) -> _LatestFirstPool:
            pools.append(_LatestFirstPool())
            return pools[-1]

        def wait_latest(futures, return_when):  # type: ignore[no-untyped-def]
            self.assertEqual(return_when, FIRST_COMPLETED)
            self.assertEqual(len(pools), 1, "import must open exactly one pool")
            # ``pending`` never shrinks, but ``by_future`` indexes every
            # entry at submit, so this judges only the in-flight
            # ``futures`` window -- O(window) lookups, one ``done()``
            # per future -- instead of rescanning every submission so
            # far per call (O(n^2) over a large corpus, as fixed in
            # ``tests/test_main.py::_reversed_completion_wait``).
            pool = pools[0]
            done = set()
            not_done = set()
            latest = None
            latest_slot = -1
            for fut in futures:
                if fut.done():
                    done.add(fut)
                else:
                    not_done.add(fut)
                    if pool.slot_of[fut] > latest_slot:
                        latest_slot = pool.slot_of[fut]
                        latest = pool.by_future[fut]
            self.assertIsNotNone(latest, "import waited with nothing in flight")
            future, fn, arg = require_value(latest)
            future.set_result(fn(arg))
            finished.append(_os.path.basename(arg[0]))
            done.add(future)
            not_done.discard(future)
            return done, not_done

        def snapshot(db_path: str) -> list:
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = _OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], tuple(json.loads(r[1])), r[2], bytes(r[3])) for r in rows]

        def run_import(db_path: str, jobs: int, src: str, *, parallel: bool) -> None:
            patches = [
                patch.object(database_module, "_engine", None),
                patch.object(cli_module, "state", cli_module.State()),
                patch.object(cli_module, "_active_session", None),
            ]
            if parallel:
                patches.extend(
                    [
                        patch.object(cli_module, "ProcessPoolExecutor", make_pool),
                        patch.object(cli_module, "wait", wait_latest),
                    ]
                )
            else:

                def forbidden_pool(*_args: object, **_kwargs: object) -> object:
                    raise AssertionError("sequential import must not open a pool")

                patches.append(patch.object(cli_module, "ProcessPoolExecutor", forbidden_pool))
            for patcher in patches:
                patcher.start()
            try:
                with patch.dict(_os.environ, {"DATABASE_URL": f"sqlite:///{db_path}"}):
                    cli_module._db_open()  # pylint: disable=protected-access
                    cli_module.import_cmd(src, force=True, jobs=jobs)
            finally:
                cli_module._close_active_session()  # pylint: disable=protected-access
                engine = database_module._engine  # pylint: disable=protected-access
                if engine is not None:
                    engine.dispose()
                    database_module._engine = None  # pylint: disable=protected-access
                for patcher in reversed(patches):
                    patcher.stop()

        with tempfile.TemporaryDirectory() as tmp:
            src = _os.path.join(tmp, "src")
            _os.makedirs(src)
            num_files = 21  # window is 16 at jobs=4: forces refills
            bodies = [
                f"MOV EAX, {i}\nPUSH EBX\nADD EAX, EBX\nMOV ECX, {i % 5}\nRET\n"
                for i in range(num_files)
            ]
            bodies[0] = "MOV EAX, 700001\nPUSH EBX\nADD EAX, 1\nRET\n"
            bodies[16] = bodies[0] + "; pad\n" * 64
            paths: list[str] = []
            for index, body in enumerate(bodies):
                path = _os.path.join(src, f"s{index:02d}.asm")
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(body)
                paths.append(path)
            # Bodies are already in memory: prepare them directly
            # instead of re-reading + re-lexing every file through
            # the worker just to learn its checksum (same ngram/perm).
            prepared = [
                snippet_prepare(os.path.splitext(os.path.basename(path))[0], body, 3, 128)
                for path, body in zip(paths, bodies, strict=True)
            ]
            self.assertTrue(all(item is not None for item in prepared), "fixture rejected")
            checksums = [item[0] for item in prepared if item is not None]
            self.assertEqual(checksums[16], checksums[0], "twin must alias file 0")
            self.assertEqual(len(set(checksums)), num_files - 1, "checksums collapsed")

            seq_db = _os.path.join(tmp, "seq.db")
            run_import(seq_db, 0, src, parallel=False)
            expected = snapshot(seq_db)
            self.assertEqual(len(expected), num_files - 1)

            par_db = _os.path.join(tmp, "par.db")
            run_import(par_db, 4, src, parallel=True)

            self.assertEqual(len(pools), 1, "banded import must open exactly one pool")
            submitted_paths = [arg[0] for arg in pools[0].submitted]
            self.assertEqual(
                submitted_paths,
                sorted(paths),
                "banded import submitted files other than exactly once in order",
            )
            self.assertTrue(finished, "fake pool never finished a job")
            self.assertNotEqual(
                finished,
                sorted(_os.path.basename(p) for p in paths),
                "fake pool never reordered completions; ordering check vacuous",
            )
            stored = snapshot(par_db)
            self.assertEqual(stored, expected, "banded import bytes diverged from one-thread run")
            twin_names = next(names for _c, names, _code, _mh in stored if "s00" in names)
            self.assertEqual(twin_names, ("s00", "s16"), "alias merge order flipped")


class TestObjectJaccardLaneBits(unittest.TestCase):
    """``MinHash.jaccard`` count lanes equal scalar bits, signed zero included.

    The object form counts equal lanes with ``count_nonzero`` lanes and
    divides in float64; the scalar oracle is ``minhash_jaccard`` over the
    packed blobs.  Small-domain lanes (0..3) at a non-dyadic width (97)
    force interior counts where a float32 or reassociated count lane
    changes the bits -- endpoints (1.0 self, +0.0 disjoint) alone cannot.
    A float32 division is asserted to differ on this fixture, and the
    zero lane is compared as raw bits so a flipped sign of zero fails.
    """

    def test_object_jaccard_matches_scalar_bits_on_tied_lanes(self):
        """Object count lanes equal scalar packed bits on tied/interior lanes."""
        import numpy as np  # pylint: disable=import-outside-toplevel

        from resembl.minhash import MinHash
        from resembl.scoring import minhash_jaccard

        perm = 97
        rng = random.Random(29)
        lane_rows = [[rng.randrange(4) for _ in range(perm)] for _ in range(6)]
        lane_rows.append([(value % 4 + 1) % 4 for value in lane_rows[0]])
        objects = [MinHash(num_perm=perm, seed=1, hashvalues=row) for row in lane_rows]
        packed = [_packed_lanes(row) for row in lane_rows]
        self.assertEqual(len(set(packed)), len(packed), "lane rows collapsed; vacuous")
        counts = [
            sum(1 for a, b in zip(lane_rows[0], row, strict=True) if a == b) for row in lane_rows
        ]
        self.assertEqual(counts[0], perm)
        self.assertEqual(counts[-1], 0)
        self.assertTrue(any(0 < count < perm for count in counts), "no interior lane; vacuous")
        float32_lane = float(np.float32(counts[1]) / np.float32(perm))
        self.assertNotEqual(
            struct.pack(">d", float32_lane),
            struct.pack(">d", counts[1] / perm),
            "float32 lane already matches scalar bits; bit check would be vacuous",
        )
        # Pin the lane count against a literal, not len(objects): a
        # truncated lane_rows table judged fewer lanes and passed,
        # since every assert below keys off the same shortened list.
        self.assertEqual(len(objects), 7, f"judged {len(objects)} lanes, want 7")
        judged = 0
        for index, (obj, blob) in enumerate(zip(objects, packed, strict=True)):
            judged += 1
            self.assertEqual(
                struct.pack(">d", objects[0].jaccard(obj)),
                struct.pack(">d", minhash_jaccard(packed[0], blob)),
                f"lane {index}: object jaccard bits diverged from scalar bits",
            )
        self.assertEqual(judged, 7, f"judged {judged} lanes, want 7 (table truncated?)")
        self.assertEqual(
            struct.pack(">d", objects[0].jaccard(objects[-1])),
            struct.pack(">d", 0.0),
            "zero-match lane must be +0.0 on the object path",
        )


class TestBatchJaccardMalformedRefusal(unittest.TestCase):
    """Batch lanes refuse the same malformed candidate as the scalar path.

    The vectorized pass validates each chunk blob's length/header before
    the strided reshape, falling back to the full header parse for a
    mismatch; a bare NumPy reshape error or a silently scored spare lane
    would ship a wrong or cryptic verdict.  Long, short and
    wrong-permutation-count candidates must raise the scalar
    ``ValueError`` verbatim (type and message) from the batch too, the
    genuine lane beside each refusal must stay exact, and a non-packed
    candidate must hand the whole list to the scalar path.
    """

    def test_batch_refuses_malformed_candidates_like_scalar(self):
        """Long/short/wrong-perm/non-packed refusals match scalar verbatim."""
        from resembl.scoring import minhash_jaccard, minhash_jaccard_batch

        query = _packed_lanes([10, 20, 30, 40])
        genuine = _packed_lanes([10, 99, 99, 99])
        malformed = (genuine + b"XX", genuine[:-4], _packed_lanes([10, 20, 30]))

        def refusal(run):  # type: ignore[no-untyped-def]
            try:
                run()
            except ValueError as exc:
                return (type(exc).__name__, str(exc))
            return self.fail("malformed candidate was scored instead of refused")

        judged = 0
        for blob in malformed:
            judged += 1
            with self.subTest(blob_len=len(blob)):
                want = refusal(lambda blob=blob: minhash_jaccard(query, blob))
                got = refusal(lambda blob=blob: minhash_jaccard_batch(query, [blob]))
                self.assertEqual(got, want)
                self.assertEqual(
                    struct.pack(">d", minhash_jaccard_batch(query, [genuine])[0]),
                    struct.pack(">d", 0.25),
                    "genuine lane beside the refusal must stay exact",
                )
        self.assertEqual(judged, 3, f"judged {judged} malformed blobs, want 3")
        want = refusal(lambda: minhash_jaccard(query, b"not-packed"))
        got = refusal(lambda: minhash_jaccard_batch(query, [genuine, b"not-packed"]))
        self.assertEqual(got, want)
        self.assertEqual(minhash_jaccard_batch(query, []), [])

    def test_batch_refuses_malformed_in_later_chunk_like_scalar(self):
        """A malformed lane past chunk 1 refuses verbatim; no partial scores.

        The sole-lane cases above judge one chunk.  Production chunks
        at ``chunk_size`` candidates: a fault that scored and kept the
        first chunk, then raised (or returned the scored prefix) on a
        bad lane in the next chunk would pass those cases while
        shipping partial scores.  Genuine lanes fill chunk 1
        (``chunk_size=2``); the long blob opens chunk 2; the scalar
        ``(type, message)`` must match verbatim, and the genuine
        first-chunk lanes alone must stay exact beside the refusal.
        """
        from resembl.scoring import minhash_jaccard, minhash_jaccard_batch

        query = _packed_lanes([10, 20, 30, 40])
        genuine = _packed_lanes([10, 99, 99, 99])
        long_blob = genuine + b"XX"

        def refusal(run):  # type: ignore[no-untyped-def]
            try:
                run()
            except ValueError as exc:
                return (type(exc).__name__, str(exc))
            return self.fail("malformed candidate in a later chunk was scored instead of refused")

        candidates = [genuine, genuine, long_blob, genuine]
        # Non-vacuity: the bad lane is genuinely in chunk 2, and the
        # genuine lanes are interior (0.25, neither 0.0 nor 1.0).  The
        # chunk boundary is ``chunk_size`` (2) itself: deriving it as
        # ``len(candidates) // 2`` coincides only for this 4-lane
        # shape -- at ``chunk_size=3`` the guard still passes while
        # the bad lane sits in chunk 1, and at 6 lanes it fails while
        # the bad lane is still in chunk 2.
        self.assertEqual(candidates.index(long_blob), 2, "bad lane does not open chunk 2; vacuous")
        self.assertEqual(
            struct.pack(">d", minhash_jaccard(query, genuine)),
            struct.pack(">d", 0.25),
            "genuine lane is an endpoint; refusal fixture would be vacuous",
        )
        want = refusal(lambda: minhash_jaccard(query, long_blob))
        got = refusal(lambda: minhash_jaccard_batch(query, candidates, chunk_size=2))
        self.assertEqual(got, want)
        self.assertEqual(
            [
                struct.pack(">d", value)
                for value in minhash_jaccard_batch(query, [genuine, genuine], chunk_size=2)
            ],
            [struct.pack(">d", 0.25), struct.pack(">d", 0.25)],
            "genuine first-chunk lanes beside the refusal must stay exact",
        )


class TestBandBucketsLaneSlicing(unittest.TestCase):
    """``band_buckets`` keys equal independent re-packing of the lanes.

    Shapes keep an ignored tail (``b * r < num_perm``) so a stride/base
    fault in the slicing -- or tail lanes leaking into the last band --
    cannot hide; the reference re-packs each band big-endian from the
    unpacked uint32 lanes.  Distinct blobs and distinct full key lists
    at every shape keep a replayed band's keys from passing.
    """

    def test_band_buckets_slice_lanes_exactly_including_tail(self):
        """Band keys equal re-packed lanes at default, odd and wide shapes."""
        from resembl.lsh import band_buckets, banding_params
        from resembl.minhash import MinHash
        from resembl.scoring import minhash_pack

        rng = random.Random(23)
        blobs_by_perm: dict[int, list[bytes]] = {}
        lanes_by_perm: dict[int, list[tuple[int, ...]]] = {}
        judged_perms = 0
        for num_perm in (128, 97):
            judged_perms += 1
            blobs: list[bytes] = []
            for index in range(12):
                m = MinHash(num_perm=num_perm, seed=1)
                for j in range(20):
                    m.update(f"band-compact-{index}-{j}-{rng.randrange(1000)}".encode())
                blobs.append(minhash_pack(m))
            self.assertEqual(len(set(blobs)), len(blobs), "blobs collapsed; vacuous")
            blobs_by_perm[num_perm] = blobs

        self.assertEqual(judged_perms, 2, f"judged {judged_perms} perms, want 2")
        judged_shapes = 0
        for threshold, num_perm, want_banding in (
            (0.5, 128, (25, 5)),
            (0.5, 97, (19, 5)),
            (0.8, 128, (9, 13)),
        ):
            judged_shapes += 1
            with self.subTest(num_perm=num_perm, want_banding=want_banding):
                bands, rows = banding_params(threshold, num_perm)
                self.assertEqual((bands, rows), want_banding)
                self.assertLess(bands * rows, num_perm, "pinned shape lost its tail lanes")
                blobs = blobs_by_perm[num_perm]
                # num_perm 128 appears in two shapes; unpack each blob's
                # lanes once per width instead of once per shape.  The
                # tuples are read-only below, so reuse cannot alter the
                # re-packed reference keys.
                lanes = lanes_by_perm.get(num_perm)
                if lanes is None:
                    lanes = [
                        struct.unpack(f">{num_perm}I", blob[8 : 8 + 4 * num_perm]) for blob in blobs
                    ]
                    lanes_by_perm[num_perm] = lanes
                band_format = f">{rows}I"
                expected = [
                    [
                        struct.pack(band_format, *band).hex()
                        for band in (lane[i * rows : (i + 1) * rows] for i in range(bands))
                    ]
                    for lane in lanes
                ]
                self.assertEqual(
                    len({tuple(keys) for keys in expected}), len(expected), "keys collapsed"
                )
                for blob, want in zip(blobs, expected, strict=True):
                    self.assertEqual(band_buckets(blob, num_perm, bands, rows), want)
        self.assertEqual(judged_shapes, 3, f"judged {judged_shapes} shapes, want 3")


class TestOptimalParamLaneWinner(unittest.TestCase):
    """Quadrature-lane banding winner equals the scalar ``fsum`` winner.

    ``optimal_param`` builds every candidate's FP/FN terms in NumPy lanes
    and reduces each with ``math.fsum`` (not a BLAS matmul reassociation);
    the reference recomputes the same terms with a plain-Python scalar
    loop over the cached nodes/weights and keeps the first minimum in
    ``(b`` ascending, ``r`` ascending) order.  Cases include the near-tie
    flip at thresholds 9e-7 apart and the all-zero-weight tie; swapping
    FP/FN weights must move the winner or the pairing check is vacuous.
    """

    def test_optimal_param_matches_scalar_fsum_reference(self):
        """Lane winner equals scalar fsum winner, near-tie flip included."""
        import math  # pylint: disable=import-outside-toplevel

        from resembl.minhash import _quad_nodes_weights, optimal_param

        nodes, weights = _quad_nodes_weights()
        node_list = nodes.tolist()
        weight_list = weights.tolist()

        # ``(fsum(fp_terms), fsum(fn_terms))`` per ``(threshold,
        # num_perm, b, r)`` depends only on threshold/num_perm -- the
        # weights enter after the sums, in ``scalar_best``.  Five of
        # the ten cases share ``(0.5, 128)`` with different weights, so
        # the term lists (and their ``fsum``s) are built once per
        # distinct pair and reused bit-identically: same terms, same
        # order, same sums -- only the weight application repeats.
        lane_sums_cache: dict[tuple[float, int], list[tuple[int, int, float, float]]] = {}

        def lane_sums(threshold: float, num_perm: int) -> list[tuple[int, int, float, float]]:
            key = (threshold, num_perm)
            cached = lane_sums_cache.get(key)
            if cached is not None:
                return cached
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
            # Hoist the node count out of the (b, r) scan: ``len(node_list)``
            # is loop-invariant, and the range iterator re-derives it per
            # candidate.  Verbatim hoist -- same terms, same order.
            n_nodes = len(node_list)
            lanes: list[tuple[int, int, float, float]] = []
            for b in range(1, num_perm + 1):
                for r in range(1, num_perm // b + 1):
                    fp_inner, fn_inner = inners[r]
                    fp_terms = [fp_factor[i] * (1.0 - fp_inner[i] ** b) for i in range(n_nodes)]
                    fn_terms = [
                        fn_factor[i] * (1.0 - (1.0 - fn_inner[i] ** b)) for i in range(n_nodes)
                    ]
                    lanes.append((b, r, math.fsum(fp_terms), math.fsum(fn_terms)))
            lane_sums_cache[key] = lanes
            return lanes

        def scalar_best(threshold: float, num_perm: int, w_fp: float, w_fn: float):
            # Mirror production's weight normalization: dividing both
            # weights by their maximum is scale-invariant for the argmin
            # and keeps subnormal weights (5e-324) from underflowing
            # every candidate error to 0.0, which would collapse the
            # search to the first candidate (1, 1) regardless of terms.
            weight_scale = max(w_fp, w_fn)
            if weight_scale > 0.0:
                w_fp = w_fp / weight_scale
                w_fn = w_fn / weight_scale
            else:
                w_fp = 0.0
                w_fn = 0.0
            best_pair = None
            best_err = None
            for b, r, fp_sum, fn_sum in lane_sums(threshold, num_perm):
                err = fp_sum * w_fp + fn_sum * w_fn
                if best_err is None or err < best_err:
                    best_err = err
                    best_pair = (b, r)
            assert best_pair is not None
            return best_pair

        cases = (
            (0.5, 128, 0.5, 0.5),
            (0.1406, 128, 0.5, 0.5),
            (0.1406009, 128, 0.5, 0.5),
            (0.05, 64, 0.2, 0.8),
            (0.37, 32, 0.9, 0.1),
            (0.8, 16, 1.0, 0.0),
            (0.5, 128, 0.0, 0.0),
            # Subnormal weights: raw ``fsum * 5e-324`` underflows every
            # error to 0.0 and the unnormalized oracle returns (1, 1),
            # while production's normalization finds the true argmin.
            (0.5, 128, 5e-324, 5e-324),
            (0.5, 128, 5e-324, 0.0),
            (0.5, 128, 0.0, 5e-324),
        )
        judged = 0
        for threshold, num_perm, w_fp, w_fn in cases:
            judged += 1
            with self.subTest(threshold=threshold, num_perm=num_perm, weights=(w_fp, w_fn)):
                self.assertEqual(
                    optimal_param(threshold, num_perm, w_fp, w_fn),
                    scalar_best(threshold, num_perm, w_fp, w_fn),
                )
        self.assertEqual(judged, 10, f"judged {judged} optimal-param cases, want 10")
        self.assertEqual(optimal_param(0.1406, 128, 0.5, 0.5), (59, 2))
        self.assertEqual(optimal_param(0.1406009, 128, 0.5, 0.5), (58, 2))
        self.assertEqual(optimal_param(0.5, 128, 0.0, 0.0), (1, 1))
        # Normalized subnormal search: equal subnormal weights keep the
        # equal-weight winner, not the (1, 1) collapsed tie.
        self.assertEqual(optimal_param(0.5, 128, 5e-324, 5e-324), (25, 5))
        self.assertNotEqual(
            scalar_best(0.37, 32, 0.9, 0.1),
            scalar_best(0.37, 32, 0.1, 0.9),
            "swapped weights keep the winner; FP/FN pairing check would be vacuous",
        )


class TestUpdateBatchMultipassLanes(unittest.TestCase):
    """Multipass ``update_batch`` equals repeated scalar ``update``.

    Folds ``_BATCH_PASS + tail`` items (one full pass plus a short final
    batch) through the batched NumPy lanes and through scalar ``update``
    at odd and default widths, comparing digests lane-for-lane as
    integers.  The tail is drawn until it beats the first pass's minima
    at every lane, so dropping the tail -- a pass-boundary or
    short-final-batch fault -- changes every lane and fails here.
    """

    def test_update_batch_multipass_matches_scalar_update_bits(self):
        """Batched multipass digest equals scalar bits; tail moves every lane."""
        from resembl.minhash import _BATCH_PASS, _MAX_HASH, _MERSENNE_PRIME, MinHash, sha1_hash32

        first_pass = [b"alpha"] * _BATCH_PASS
        tails: dict[int, list[bytes]] = {}
        judged_widths = 0
        for num_perm in (97, 128):
            judged_widths += 1
            pool_start = MinHash(num_perm=num_perm, seed=1)
            for item in first_pass:
                pool_start.update(item)
            baseline = pool_start.digest().tolist()
            tail: list[bytes] = []
            beaten = [False] * num_perm
            # ``beaten`` only flips False -> True, so the un-beaten count
            # reaches zero exactly when ``all(beaten)`` first holds; the
            # count tracks that without rescanning every lane per probe.
            unbeaten = num_perm
            candidate_index = 0
            # Hoist the probe's permutations out of the search loop: a
            # fresh ``MinHash`` per candidate paid construction, SHA1
            # folding and ``digest()`` copies for ~100-200 probes whose
            # seed-1 permutations never change.  ``update`` computes
            # ``((a*hv+b) % prime) & max_hash`` lanes; computing that
            # directly from the hoisted arrays yields the same probe
            # digest without allocating a MinHash per candidate.
            probe = MinHash(num_perm=num_perm, seed=1)
            perm_a, perm_b = probe.permutations
            while unbeaten:
                item = f"tail-marker-{candidate_index}".encode()
                candidate_index += 1
                hv = sha1_hash32(item)
                probe_digest = ((perm_a * hv + perm_b) % _MERSENNE_PRIME & _MAX_HASH).tolist()
                for lane, value in enumerate(probe_digest):
                    if value < baseline[lane] and not beaten[lane]:
                        beaten[lane] = True
                        unbeaten -= 1
                tail.append(item)
                self.assertLess(candidate_index, 100_000, "tail search exhausted; vacuous")
            tails[num_perm] = tail
        self.assertEqual(
            judged_widths,
            2,
            f"judged {judged_widths} tail-search widths, want 2 (table truncated?)",
        )
        digests: list[list[int]] = []
        judged_widths = 0
        for num_perm in (97, 128):
            judged_widths += 1
            with self.subTest(num_perm=num_perm):
                items = first_pass + tails[num_perm]
                self.assertGreater(len(items), _BATCH_PASS, "fixture fits one pass; vacuous")
                batched = MinHash(num_perm=num_perm, seed=1)
                batched.update_batch(iter(items))
                scalar = MinHash(num_perm=num_perm, seed=1)
                for item in items:
                    scalar.update(item)
                partial = MinHash(num_perm=num_perm, seed=1)
                partial.update_batch(iter(first_pass))
                # ``scalar`` is not mutated between these checks (only
                # read), so one digest list serves all four comparisons.
                scalar_digest = scalar.digest().tolist()
                self.assertNotEqual(
                    scalar_digest,
                    partial.digest().tolist(),
                    "tail moves no lane; dropping the tail would pass undetected",
                )
                self.assertEqual(batched.digest().tolist(), scalar_digest)
                self.assertNotEqual(
                    scalar_digest, [2**32 - 1] * num_perm, "empty sentinel; vacuous"
                )
                digests.append(scalar_digest)
        self.assertEqual(
            judged_widths, 2, f"judged {judged_widths} batched widths, want 2 (table truncated?)"
        )
        self.assertNotEqual(digests[0], digests[1], "widths collapsed; vacuous")


class TestInsertBatchChunkExactness(unittest.TestCase):
    """Chunked ``insert_batch`` rows equal the per-item band reference.

    ``insert_batch`` folds every item's bands in lanes and writes them
    in ``_INSERT_CHUNK``-row chunks; an off-by-one at the chunk seam
    (dropped, duplicated, or re-keyed rows past the boundary), or a
    foreign-permutation item leaking rows, changes the stored
    ``(band, bucket, checksum)`` set.  The fixture crosses the seam
    by a short tail and the reference is rebuilt independently from
    ``band_buckets``, so a tail chunk that writes nothing or repeats
    the head chunk fails by set inequality and row count.
    """

    def test_insert_batch_crossing_chunk_matches_band_reference_every_row_once(self):
        """Stored rows equal ``band_buckets`` reference across the seam."""
        from sqlmodel import Session, SQLModel, create_engine, select

        from resembl.lsh import _INSERT_CHUNK, ResemblLSH, band_buckets, banding_params
        from resembl.minhash import MinHash
        from resembl.models import LSHBucket, minhash_new, minhash_unpack
        from resembl.scoring import minhash_pack

        bands, rows = banding_params(0.5, 128)
        self.assertEqual((bands, rows), (25, 5))
        # Items needed to cross one full chunk plus a short tail chunk.
        item_count = _INSERT_CHUNK // bands + 2
        self.assertGreater(item_count * bands, _INSERT_CHUNK, "fixture fits one chunk; vacuous")

        def _blob(index: int) -> bytes:
            minhash = MinHash(num_perm=128, seed=1)
            for j in range(5):
                minhash.update(f"chunk-item-{index}-{j}".encode())
            return minhash_pack(minhash)

        items = [(f"k{i}", _blob(i)) for i in range(item_count)]
        self.assertEqual(
            len({blob for _key, blob in items}), item_count, "blobs collapsed; vacuous"
        )
        reference = {
            (band, bucket, key)
            for key, blob in items
            for band, bucket in enumerate(band_buckets(blob, 128, bands, rows))
        }
        self.assertEqual(len(reference), item_count * bands, "reference rows collapsed")
        # Tail guard: the last item's rows live only in the tail chunk;
        # a seam that never writes it leaves its checksum absent.
        tail_key = items[-1][0]
        self.assertTrue(any(key == tail_key for _b, _bucket, key in reference))

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        judged = 0
        with Session(engine) as session:
            lsh = ResemblLSH(session, 0.5, 128)
            foreign = minhash_pack(minhash_new(64))
            with self.assertLogs("resembl.lsh", level="WARNING"):
                inserted = lsh.insert_batch([*items, ("foreign", foreign)])
            judged += 1
            self.assertEqual(inserted, item_count * bands, "foreign item leaked rows")
            session.commit()
            stored = {
                (row.band, row.bucket, row.checksum)
                for row in session.exec(select(LSHBucket)).all()
            }
            self.assertEqual(stored, reference, "chunked rows diverge from band reference")
            self.assertEqual(
                session.exec(
                    select(LSHBucket.checksum).where(LSHBucket.checksum == "foreign")
                ).all(),
                [],
                "foreign-permutation item stored rows",
            )
            # Query from the tail item must find itself: the tail chunk
            # was written under its real keys, not dropped or re-keyed.
            # Reuse the tail blob already built for ``items`` instead of
            # re-hashing its five shingles to rebuild the same MinHash.
            self.assertIn(tail_key, lsh.query(minhash_unpack(items[-1][1])))
        self.assertEqual(judged, 1, f"judged {judged} batches, want 1")


class TestWorkerBandSizing(unittest.TestCase):
    """Worker-band sizing caps at affinity CPUs, never below 1.

    Every pooled form sizes its pool from ``available_cpu_count``;
    a machine-wide ``cpu_count`` sizing would pass the banded-byte
    pins (which inject their own job counts) while a pinned process
    (``taskset -c 0-1``) spawned far more bands than cores.
    """

    def test_available_cpu_count_fallback_chain_and_adaptive_cap(self):
        """Affinity first, None/raising/empty fall through, floor at 1."""
        from unittest.mock import patch  # pylint: disable=import-outside-toplevel

        from resembl.core import adaptive_worker_count, available_cpu_count

        with patch("resembl.core.os.process_cpu_count", return_value=0, create=True):
            self.assertEqual(available_cpu_count(), 1)
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(available_cpu_count(), 3)
        with (
            patch("resembl.core.os.process_cpu_count", return_value=None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2, 3}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(available_cpu_count(), 4)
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
        self.assertEqual(adaptive_worker_count(10_000, 3), 3)
        self.assertEqual(adaptive_worker_count(99, 8), 1)
        self.assertEqual(adaptive_worker_count(100, 8), 2)
        self.assertEqual(adaptive_worker_count(0, 8), 1)
        self.assertEqual(adaptive_worker_count(10_000, 0), 1)
        # Negative floor division must not underflow into a negative pool
        # size: -1 // 100 == -1 and -101 // 100 == -2 (floor, not
        # truncation toward zero), and a negative CPU count likewise
        # floors at 1 via max(1, min(...)) rather than reaching the
        # executor as 0 or negative.
        self.assertEqual(adaptive_worker_count(-1, 8), 1)
        self.assertEqual(adaptive_worker_count(-101, 8), 1)
        self.assertEqual(adaptive_worker_count(100, -1), 1)
        self.assertEqual(adaptive_worker_count(-5, -5), 1)


class TestGoldenFingerprintLanes(unittest.TestCase):
    """Fingerprint constants pinned to golden lanes, not only parity.

    Every parity pin compares two forms sharing ``_MERSENNE_PRIME``,
    ``_MAX_HASH`` and the seed-1 draw, so a one-lane change to any
    shared constant passes parity while silently changing every
    stored fingerprint.  Golden literals (the datasketch-legacy
    bytes) catch that drift here, in the collected suite.
    """

    def test_fingerprint_constants_match_golden_lanes(self):
        """sha1 lanes, permutation endpoints and packed bytes are golden."""
        from resembl.minhash import MinHash, sha1_hash32
        from resembl.scoring import (
            code_create_minhash,
            minhash_pack,
        )

        self.assertEqual(sha1_hash32(b""), 0xEEA339DA)
        self.assertEqual(sha1_hash32(b"MOV EAX, 1"), 0xB02AC19F)
        # Each tuple is seed, width, then first/last permutation lanes.
        golden_perms = [
            (
                1,
                128,
                775_169_054_918_279_404,
                1_758_426_461_858_698_312,
                1_931_671_111_240_692_334,
                1_454_448_473_341_514_576,
            ),
            (
                1,
                2,
                775_169_054_918_279_404,
                1_758_426_461_858_698_312,
                2_109_959_069_025_162,
                965_365_488_286_768_773,
            ),
            (
                42,
                3,
                2_297_359_619_001_564_596,
                1_396_682_528_897_996_046,
                572_192_888_165_898_362,
                571_748_048_327_668_950,
            ),
            (
                0,
                3,
                900_450_186_894_289_456,
                1_663_700_137_427_455_168,
                897_522_586_993_417_940,
                385_428_395_403_958_002,
            ),
        ]
        for seed, num_perm, a_first, b_first, a_last, b_last in golden_perms:
            with self.subTest(seed=seed, num_perm=num_perm):
                perm_a, perm_b = MinHash(num_perm=num_perm, seed=seed).permutations
                self.assertEqual(
                    (int(perm_a[0]), int(perm_b[0]), int(perm_a[-1]), int(perm_b[-1])),
                    (a_first, b_first, a_last, b_last),
                )
        self.assertEqual(
            minhash_pack(code_create_minhash("MOV EAX, 1", num_perm=4)).hex(),
            "524d4c4800000004893f1dbecb0c35cd018ba10e5cf50ff5",
        )
        # The 97-perm endpoint differs from the 128-perm tail: a draw
        # truncated or extended by lane count must not reuse it.
        perm_a, perm_b = MinHash(num_perm=97, seed=1).permutations
        self.assertEqual(
            (int(perm_a[-1]), int(perm_b[-1])),
            (2_030_358_702_377_275_717, 409_112_435_725_675_790),
        )

    def test_quad_nodes_weights_lanes_match_golden_bits(self):
        """Quadrature lanes equal golden float64 bits, cached once.

        ``optimal_param`` reduces these 128 lanes to a banding winner;
        a drifted node/weight lane passes the scalar-reference pin
        (which recomputes from the same cached lanes) while silently
        moving bandings.  Raw-bit compares on pinned lanes plus
        structural symmetry/positivity/sum pins cover the rest.
        """
        import math

        from resembl.minhash import (
            _quad_nodes_weights,
            optimal_param,
        )

        nodes, weights = _quad_nodes_weights()
        self.assertEqual((nodes.shape, weights.shape), ((128,), (128,)))
        again_nodes, again_weights = _quad_nodes_weights()
        self.assertIs(again_nodes, nodes)
        self.assertIs(again_weights, weights)

        def bits(value: float) -> bytes:
            return struct.pack(">d", value)

        golden = {
            0: (-0.9998248879471319, 0.00044938096029840415),
            1: (-0.999077459977376, 0.001045812679339503),
            63: (-0.012223698960615766, 0.024446180196262345),
            64: (0.012223698960615766, 0.024446180196262345),
            126: (0.999077459977376, 0.001045812679339503),
            127: (0.9998248879471319, 0.00044938096029840415),
        }
        # Accelerate and OpenBLAS round the eigensolve differently. Check
        # every cached lane bit for bit against the native rule on macOS,
        # and bound its distance from the pinned reference below.
        if sys.platform == "darwin":
            import numpy as np

            native_nodes, native_weights = np.polynomial.legendre.leggauss(128)
            self.assertEqual(nodes.tobytes(), native_nodes.tobytes())
            self.assertEqual(weights.tobytes(), native_weights.tobytes())
            for index, (node, weight) in golden.items():
                self.assertAlmostEqual(nodes[index], node, delta=math.ulp(node))
                self.assertAlmostEqual(weights[index], weight, delta=1e-14)
            golden = {i: (float(native_nodes[i]), float(native_weights[i])) for i in golden}
        for index, (want_node, want_weight) in golden.items():
            with self.subTest(index=index):
                self.assertEqual(bits(float(nodes[index])), bits(want_node))
                self.assertEqual(bits(float(weights[index])), bits(want_weight))
                # Non-vacuity: a one-ulp drift must differ on this lane.
                self.assertNotEqual(
                    bits(math.nextafter(want_node, math.inf)), bits(float(nodes[index]))
                )
        node_list = nodes.tolist()
        weight_list = weights.tolist()
        self.assertTrue(all(node_list[i] < node_list[i + 1] for i in range(127)))
        self.assertTrue(all(weight > 0.0 for weight in weight_list))
        self.assertEqual(node_list, [-value for value in reversed(node_list)])
        self.assertEqual(weight_list, list(reversed(weight_list)))
        self.assertAlmostEqual(math.fsum(weight_list), 2.0, delta=math.ulp(2.0))
        self.assertEqual(optimal_param(0.5, 128, 0.5, 0.5), (25, 5))

    def test_candidate_blobs_scorable_refuses_unusable_counts(self):
        """Unusable permutation counts drop every candidate, never raise.

        The fast header path decides most candidates by one length
        plus header compare; outside the accepted count range (0, 1,
        above 4096) every candidate is stale/corrupt and dropped,
        and a non-integer count (bool, float, str, None) must drop
        every candidate the same way instead of leaking a bare
        ``TypeError``/``AttributeError``.  A genuine int at the
        query width, and a numpy integer naming the same width,
        keep their one lane exactly.
        """
        import numpy as np

        from resembl.core import (
            _candidate_blobs_scorable,
        )

        def packed(values: list[int]) -> bytes:
            return (
                b"RMLH"
                + len(values).to_bytes(4, "big")
                + b"".join(value.to_bytes(4, "big") for value in values)
            )

        genuine = packed(list(range(128)))
        stale = packed([7] * 64)
        bad_header = genuine[:4] + (9999).to_bytes(4, "big") + genuine[8:]
        blobs = {"g": genuine, "s": stale, "b": bad_header, "m": None}
        keys = ["g", "s", "b", "m", "missing"]
        kept, kept_keys = _candidate_blobs_scorable(keys, blobs, 128)
        self.assertEqual(kept_keys, ["g"])
        self.assertEqual(kept, [genuine])
        self.assertEqual(
            _candidate_blobs_scorable(keys, blobs, np.int64(128)),
            ([genuine], ["g"]),
        )
        for unusable in (0, 1, 4097, True, False, 128.0, "128", None):
            with self.subTest(unusable=repr(unusable)):
                self.assertEqual(_candidate_blobs_scorable(keys, blobs, unusable), ([], []))

    def test_packed_lane_forms_match_scalar_bits_at_uint32_extremes(self):
        """uint32 extreme lanes score bit-equal in scalar and batch forms.

        Lanes at 0, 1, 2**31-1, 2**31, 2**32-2 and the 2**32-1 empty
        sentinel exercise signed-overflow and mask edges in both the
        scalar and vector Jaccard forms at odd width 97, so a signed
        reinterpretation or off-by-one mask in either form fails on
        bits, not on a reducing checksum that would hide the lane.
        """
        from resembl.scoring import (
            minhash_jaccard,
            minhash_jaccard_batch,
        )

        def packed(values: list[int]) -> bytes:
            return (
                b"RMLH"
                + len(values).to_bytes(4, "big")
                + b"".join(value.to_bytes(4, "big") for value in values)
            )

        def bits(value: float) -> bytes:
            return struct.pack(">d", value)

        extremes = [0, 1, 2**31 - 1, 2**31, 2**32 - 2, 2**32 - 1]
        query_lanes = [extremes[i % len(extremes)] for i in range(97)]
        query = packed(query_lanes)
        candidate_lanes = [[extremes[(i + k) % len(extremes)] for i in range(97)] for k in range(6)]
        candidates = [packed(lanes) for lanes in candidate_lanes]
        batch = minhash_jaccard_batch(query, candidates, chunk_size=4)
        self.assertEqual(len(batch), len(candidates))
        for index, lanes in enumerate(candidate_lanes):
            with self.subTest(index=index):
                scalar = minhash_jaccard(query, candidates[index])
                self.assertEqual(bits(batch[index]), bits(scalar))
                # Independent integer oracle: equality count / width.
                hits = sum(1 for a, b in zip(query_lanes, lanes, strict=True) if a == b)
                self.assertEqual(bits(batch[index]), bits(hits / 97))


if __name__ == "__main__":
    unittest.main()
