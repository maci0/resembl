"""Property-based tests for resembl core functions using hypothesis.

All ``@settings`` here use ``deadline=None``: a per-example wall-clock
deadline flakes under CI load (a 200 ms default already failed a DuckDB
round-trip at 396 ms — see test_duckdb_integration), and correctness of
these properties does not depend on speed.  A genuinely hung example is
bounded by the CI job timeout, not by an in-test deadline.
"""

import hashlib
import re
import struct
import threading
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from resembl.core import (
    code_create_minhash,
    code_tokenize,
    snippet_lex,
    string_checksum,
    string_normalize,
)
from resembl.minhash import MinHash
from resembl.scoring import (
    MINHASH_MAGIC,
    MINHASH_SEED,
    code_tokenize_normalize_lexed,
    get_lexer,
    minhash_from_tokens,
    normalize_unicode,
)

# The empty-code fingerprint: identical for every invocation (the max
# sentinel in every lane), and ``MinHash.jaccard`` does not mutate its
# operands, so one shared instance replaces a fresh empty lex+hash per
# example.
_EMPTY_MINHASH = code_create_minhash("")

# Strategy for generating random assembly-like strings.
asm_text = st.text(
    alphabet=st.sampled_from(
        list("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ,;[]\n\t+-*")
    ),
    min_size=0,
    max_size=500,
)

_SHARED_MEMORY_ENGINE = None
_SHARED_MEMORY_ENGINE_LOCK = threading.Lock()
# Serializes whole use of the shared engine: StaticPool puts every
# session on one connection, so two threads' sessions share one
# transaction -- one's commit publishes the other's uncommitted rows,
# one's rollback discards them.  The lazy-init lock cannot say that
# (it is released before any caller runs a query).  Held across a
# caller's delete/add/read sequence in the one consumer below.
_SHARED_MEMORY_USE_LOCK = threading.Lock()

#: Go-driving workflow detector, compiled once at import: a raw
#: ``re.compile`` per test call paid pattern compilation on every run of
#: ``test_go_workflows_name_shipped_level_literally`` (the same hoist
#: ``test_http_api_doc`` already applies to its patterns).
_GO_DRIVING_RE = re.compile(
    r"(?<![\w-])go\s+(?:test|build|vet|run|install|generate)\b"
    r"|make\s+(?:-\S+\s+)*service-"
    r"|make\s+(?:-\S+\s+)*coverage\b"
)


def _packed(values: list[int]) -> bytes:
    """Build a packed fingerprint blob from lane *values* (RMLH header + uint32 lanes)."""
    return b"RMLH" + struct.pack(">I", len(values)) + struct.pack(f">{len(values)}I", *values)


def _float_bits(values: list[float]) -> list[bytes]:
    """Raw float64 bits of *values*, so ``-0.0`` and ``+0.0`` compare unequal."""
    return [struct.pack(">d", v) for v in values]


def _shared_memory_engine():
    """Return one process-wide in-memory engine, tables created once.

    Callers that need per-example isolation clear their tables; the
    engine itself (pool, dialect) is immutable setup worth building
    once instead of per hypothesis example.

    Thread-safe lazy init: concurrent first callers (e.g. threaded
    hypothesis/example runners) must not each build an engine and
    publish over one another.  ``StaticPool`` + ``check_same_thread=False``
    keep every thread on the one connection, hence the one in-memory
    database: the default ``SingletonThreadPool`` would give each
    thread its own empty database ("no such table: snippet").

    The shared ``StaticPool`` engine serializes every thread onto one
    SQLite connection, so concurrent *use* of the returned engine is
    not safe either: SQLAlchemy sessions on it interleave on that one
    connection (a second thread's commit publishes the first thread's
    uncommitted rows; its rollback discards them).  Callers must
    serialize use of the shared engine, or build their own engine.
    This helper is safe only for the lazy publication above; it does
    not make the shared engine thread-safe.
    """
    global _SHARED_MEMORY_ENGINE
    # The read stays under the lock too: an unlocked ``is None`` check
    # races the locked publication below on a free-threaded build.
    with _SHARED_MEMORY_ENGINE_LOCK:
        if _SHARED_MEMORY_ENGINE is None:
            from sqlalchemy.pool import StaticPool
            from sqlmodel import SQLModel, create_engine

            engine = create_engine(
                "sqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            SQLModel.metadata.create_all(engine)
            _SHARED_MEMORY_ENGINE = engine
        return _SHARED_MEMORY_ENGINE


class TestPropertyTokenize(unittest.TestCase):
    """Property-based tests for the tokenizer."""

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_tokenize_never_crashes(self, code: str) -> None:
        """code_tokenize must never raise for any input string.

        Tokens must be non-empty strings: an empty-string token
        passed the old ``isinstance`` loop (and a tokenize of
        whitespace/comment-only code vacuously looped over ``[]``)
        while poisoning downstream checksum/MinHash folds that
        assume every token carries text.
        """
        result = code_tokenize(code)
        self.assertIsInstance(result, list)
        for token in result:
            self.assertIsInstance(token, str)
            self.assertTrue(token, f"empty token from {code!r}")

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_tokenize_no_normalize_never_crashes(self, code: str) -> None:
        """code_tokenize(normalize=False) must never raise."""
        result = code_tokenize(code, normalize=False)
        self.assertIsInstance(result, list)
        for token in result:
            self.assertIsInstance(token, str)
            self.assertTrue(token, f"empty token from {code!r}")


class TestPropertyChecksum(unittest.TestCase):
    """Property-based tests for checksum determinism."""

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_checksum_deterministic(self, code: str) -> None:
        """The same input must always produce the same checksum.

        Pinned to an independent oracle, not c1 == c2: a constant or
        input-blind checksum is trivially deterministic and would pass
        a self-equality while every stored row key is wrong. The oracle
        recomputes the documented recipe (sha256 of the normalized
        text, utf-8/surrogatepass) from string_normalize, so a fault in
        the hashing or encoding step fails here even when repeatable.
        """
        expected = hashlib.sha256(
            string_normalize(code).encode("utf-8", errors="surrogatepass")
        ).hexdigest()
        # One call, judged against the oracle: a second identical call
        # re-lexes the snippet to re-prove a value the oracle equality
        # already pins (see docstring: not ``c1 == c2``).
        self.assertEqual(string_checksum(code), expected)

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_checksum_is_hex_string(self, code: str) -> None:
        """Checksums must be valid hex strings of length 64 (SHA-256)."""
        c = string_checksum(code)
        self.assertEqual(len(c), 64)
        # Must parse as hex AND be canonical lowercase: ``int(c, 16)``
        # alone accepts uppercase, a leading ``+``/whitespace, and
        # ``0x`` spellings, so a formatter emitting ``AB…`` or
        # ``  ab…`` (same length by truncation) passed while stored
        # checksums stopped matching lookups keyed on the other form.
        self.assertEqual(c, format(int(c, 16), "064x"))


class TestPropertyNormalize(unittest.TestCase):
    """Property-based tests for string normalization."""

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_normalize_never_crashes(self, code: str) -> None:
        """string_normalize must never raise for any input string."""
        result = string_normalize(code)
        self.assertIsInstance(result, str)
        # ``isinstance`` alone passes a normalizer that returns ""
        # for everything (distinct snippets then collide on one
        # checksum) or mangles its own output (a second pass would
        # change the key a stored row was written under).  Pin
        # idempotence: normalizing an already-normalized string is
        # a no-op.  Canonicalization itself (case/register folding)
        # is pinned by test_tokenize_idempotent below.
        self.assertEqual(string_normalize(result), result)

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_tokenize_idempotent(self, code: str) -> None:
        """Tokenizing the normalized output should be stable.

        Note: string_normalize is lossy (numbers→IMM, registers→REG)
        so raw string idempotency is not expected. But tokenizing the
        normalized output twice should yield the same token list.
        """
        # One lexed stream yields both sides from a single pass: the
        # fused pass returns the token list and the normalized string
        # together, so only the second tokenize (of the normalized
        # output, which is the property under test) lexes again --
        # instead of lexing *code* twice (once per helper).
        tokens_once, normalized = code_tokenize_normalize_lexed(
            get_lexer().get_tokens(normalize_unicode(code)), True
        )
        tokens_twice = code_tokenize(normalized, normalize=True)
        # Both sides empty passes having judged no token stream --
        # unless the normalized text itself is blank (the hypothesis
        # generator's empty case), where [] is the correct verdict.
        if normalized.strip():
            self.assertTrue(
                tokens_once, "normalized code lexed to no tokens; check would be vacuous"
            )
        self.assertEqual(tokens_once, tokens_twice)


class TestPropertyMinHash(unittest.TestCase):
    """Property-based tests for MinHash creation."""

    @given(code=asm_text)
    @settings(max_examples=200, deadline=None)
    def test_minhash_always_returns_valid_object(self, code: str) -> None:
        """code_create_minhash must return a MinHash for any input.

        The empty-code comparison is exact, not a bounds check: an
        empty token stream fingerprints to the max sentinel in every
        lane, so a non-empty code shares no lane with it (0.0) and an
        empty/whitespace/comment-only code is identical to it (1.0).
        A bounds assertion also passed a degenerate all-constant
        fingerprint.
        """
        # Lex once: the token list decides the empty-vs-empty verdict
        # and builds the fingerprint, instead of a second full
        # ``code_tokenize`` lex to ask the same question, plus a fresh
        # empty-code fingerprint per example.
        lexed = snippet_lex(code)
        tokens = lexed[1] if lexed is not None else []
        m = minhash_from_tokens(tokens, 3)
        self.assertIsInstance(m, MinHash)
        # Bit-exact, not ``==``: a -0.0 zero-match lane compares equal
        # to the expected +0.0 (``-0.0 == 0.0``), so the empty-code pin
        # would pass a signed-zero regression the batch guards in this
        # file already refuse.
        self.assertEqual(_float_bits([m.jaccard(m)]), _float_bits([1.0]))
        expected_vs_empty = 0.0 if tokens else 1.0
        self.assertEqual(_float_bits([m.jaccard(_EMPTY_MINHASH)]), _float_bits([expected_vs_empty]))

    @given(code=asm_text)
    @settings(max_examples=100, deadline=None)
    def test_minhash_deterministic(self, code: str) -> None:
        """The same input must produce equivalent MinHash objects.

        Pinned on the digest integers, not jaccard == 1.0: a constant
        fingerprint (every lane the same sentinel) is identical to
        itself and scores 1.0 against itself, so a self-Jaccard passes
        while every distinct input collides. Digest equality fails on
        that fault; the jaccard self-check stays as the cheap form.
        """
        m1 = code_create_minhash(code)
        m2 = code_create_minhash(code)
        self.assertEqual(m1.digest().tolist(), m2.digest().tolist())
        self.assertEqual(_float_bits([m1.jaccard(m2)]), _float_bits([1.0]))


class TestPropertyMinHashTemplate(unittest.TestCase):
    """Template-cloned ``minhash_new`` lanes equal a fresh ``MinHash``.

    ``minhash_new`` clones a cached template instead of drawing
    permutations per call; the contract is byte-identical lanes to a
    fresh ``MinHash(seed=MINHASH_SEED)`` through both the scalar
    ``update`` and the batched ``update_batch`` lanes, at odd and
    boundary widths.  A shared ``hashvalues`` array, a wrong-seed
    redraw, or a truncated copy survives one fold but fails here:
    the pristine-sentinel and in-place-write checks run on a fresh
    clone before any fold (a fold rebinds ``hashvalues``, hiding
    aliasing), and the permutation arrays must be distinct objects
    with non-collapsed lanes so the compare cannot pass vacuously.
    """

    def test_minhash_new_template_lanes_match_fresh_draw(self) -> None:
        """Cloned lanes, batched lanes and template isolation match fresh."""
        import threading

        from resembl.minhash import MinHash
        from resembl.scoring import MINHASH_SEED, minhash_new

        items = [b"", b"\xff" * 32, b"MOV EAX, 1", b"cpuid", b"MOV EAX, 1"]
        judged = 0
        for num_perm in (2, 3, 97, 128, 4096):
            judged += 1
            with self.subTest(num_perm=num_perm):
                template_clone = minhash_new(num_perm)
                fresh = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
                # ``permutations`` is drawn at construction and never
                # mutated by ``update``, so these lists serve both the
                # non-vacuity check here and the parity compares below
                # instead of converting the same lanes twice.
                clone_perm_a = template_clone.permutations[0].tolist()
                clone_perm_b = template_clone.permutations[1].tolist()
                self.assertNotEqual(
                    clone_perm_a,
                    clone_perm_b,
                    f"num_perm={num_perm}: permutation lanes collapsed; check vacuous",
                )
                batched = minhash_new(num_perm)
                for item in items:
                    template_clone.update(item)
                    fresh.update(item)
                batched.update_batch(items)
                # ``fresh`` is not mutated below, so one conversion of each
                # lane set serves all four compares instead of re-listing
                # the same digests/permutations per assert.
                fresh_lanes = fresh.digest().tolist()
                fresh_perm_a = fresh.permutations[0].tolist()
                fresh_perm_b = fresh.permutations[1].tolist()
                self.assertEqual(
                    template_clone.digest().tolist(),
                    fresh_lanes,
                    f"num_perm={num_perm}: minhash_new scalar fold diverged from fresh",
                )
                self.assertEqual(
                    batched.digest().tolist(),
                    fresh_lanes,
                    f"num_perm={num_perm}: minhash_new batch fold diverged from fresh",
                )
                self.assertEqual(
                    clone_perm_a,
                    fresh_perm_a,
                    f"num_perm={num_perm}: permutation-a lanes diverged",
                )
                self.assertEqual(
                    clone_perm_b,
                    fresh_perm_b,
                    f"num_perm={num_perm}: permutation-b lanes diverged",
                )
                # Template isolation, checked before any fold on the
                # pristine clone: an aliased clone folds by rebinding
                # ``hashvalues``, so identity after a fold would hide
                # the sharing.  The in-place write must not move the
                # template or any later clone.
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
                after_write = minhash_new(num_perm)
                self.assertEqual(
                    after_write.digest().tolist(),
                    [2**32 - 1] * num_perm,
                    f"num_perm={num_perm}: in-place write through a clone moved template",
                )
                # Concurrent folds on one clone must compose to the
                # sequential digest: the per-lane minimum is
                # commutative, so a lost update (snapshot straddle)
                # shows as a diverged lane, never as a reordering.
                shared = minhash_new(num_perm)
                sequential = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
                disjoint: list[list[bytes]] = [
                    [f"lane{lane}-{i}".encode() for i in range(40)] for lane in range(4)
                ]
                for group in disjoint:
                    for value in group:
                        sequential.update(value)

                failures: list[BaseException] = []
                failures_lock = threading.Lock()
                ran: list[int] = []

                def _fold(
                    group: list[bytes],
                    target: MinHash,
                    errors: list[BaseException],
                    errors_lock: threading.Lock,
                    completed: list[int],
                ) -> None:
                    try:
                        for value in group:
                            target.update(value)
                        with errors_lock:
                            completed.append(1)
                    except BaseException as exc:  # pylint: disable=broad-exception-caught
                        with errors_lock:
                            errors.append(exc)

                # Daemon workers: a wedged fold fails the bounded join +
                # assertFalse below, but a non-daemon worker would then
                # block interpreter exit forever, turning the failure
                # into a hung suite (bounded join alone does not fix exit).
                threads = [
                    threading.Thread(
                        target=_fold,
                        args=(group, shared, failures, failures_lock, ran),
                        daemon=True,
                    )
                    for group in disjoint
                ]
                for thread in threads:
                    thread.start()
                # Bounded joins, as in the sibling concurrent-fold tests:
                # an unbounded join waits forever on a deadlocked worker
                # (no verdict, suite hung to the job timeout), and a worker
                # exception only prints -- asserting the digest afterwards
                # could pass over a band that never folded when its lanes
                # were already minima from a peer.
                for thread in threads:
                    thread.join(timeout=60)
                for thread in threads:
                    self.assertFalse(thread.is_alive(), "concurrent fold worker did not finish")
                if failures:
                    raise failures[0]
                # Completion count beside the digest: a worker whose
                # group never ran (thread never started, empty group
                # after a strategy change) leaves no failure, and the
                # digest alone passes when its lanes were already
                # minima from a peer. Every group must fold exactly once.
                self.assertEqual(len(ran), len(disjoint), "every lane group must fold exactly once")
                self.assertEqual(
                    shared.digest().tolist(),
                    sequential.digest().tolist(),
                    f"num_perm={num_perm}: concurrent folds diverged from sequential",
                )
        self.assertEqual(judged, 5, f"judged {judged} num_perm values, want 5 (table truncated?)")


class TestPropertyUpdateBatch(unittest.TestCase):
    """Randomized parity: NumPy ``update_batch`` lanes equal scalar ``update``.

    ``update_batch`` folds ``_BATCH_PASS`` elements per pass and takes the
    per-lane minimum; the docstring states its result is identical to
    repeated ``update``.  Nothing in the normal suite drives it (the pin
    lives in :mod:`resembl._lane_contract_selftest`, which the suite does
    not collect), so a pass-boundary fault -- a short final pass dropped,
    a spare lane folded, the wrong row read -- would ship green here.
    """

    def test_update_batch_matches_scalar_across_pass_boundaries(self) -> None:
        """Every lane (digest integers) equals scalar, incl. short final pass.

        Fillers are one repeated element, so the first-pass minimum is
        that element's permuted hash in every lane: a tail element that
        wins a lane (``b"y"``/``b"b"`` below beats the filler in dozens
        of lanes, asserted non-vacuous) shows if the short final pass
        is dropped or a spare/duplicated lane is folded instead.  Random
        distinct fillers would hide that fault -- with thousands of
        elements the minimum saturates and losing one element changes
        no lane.  Widths are the template-clone widths (128) and an odd
        width (97); the permutation tables must also stay untouched.
        """
        from resembl.minhash import _BATCH_PASS

        judged = 0
        for perm in (128, 97):
            judged += 1
            with self.subTest(perm=perm):
                scalar = MinHash(num_perm=perm, seed=1)
                batched = MinHash(num_perm=perm, seed=1)
                # _BATCH_PASS fillers + a 2-element short final pass.
                # The scalar oracle folds the deduped set: ``update`` is
                # a per-lane minimum, already idempotent for the repeated
                # ``b"x"`` filler (verified: N repeats digest identically
                # to one fold before the tail), so folding 4098 copies
                # re-hashed the same element 4096 times for no added
                # coverage while the batched side still crosses the pass.
                items = [b"x"] * _BATCH_PASS + [b"y", b"b"]
                for item in (b"x", b"y", b"b"):
                    scalar.update(item)
                batched.update_batch(items)
                # ``scalar`` is not mutated below, so one lane list serves
                # the parity and both non-vacuity compares.
                scalar_lanes = scalar.digest().tolist()
                self.assertEqual(batched.digest().tolist(), scalar_lanes)
                self.assertEqual(batched.permutations[0].tolist(), scalar.permutations[0].tolist())
                self.assertEqual(batched.permutations[1].tolist(), scalar.permutations[1].tolist())
                # Non-vacuity: dropping the short final pass changes lanes,
                # so a dropped-pass fault cannot pass the parity above.
                dropped = MinHash(num_perm=perm, seed=1)
                dropped.update_batch([b"x"] * _BATCH_PASS)
                self.assertNotEqual(dropped.digest().tolist(), scalar_lanes)
                # A one-pass-short batch (_BATCH_PASS - 1 fillers + tail)
                # leaves its tail in a 2-element final pass as well.
                tail_items = [b"x"] * (_BATCH_PASS - 1) + [b"y", b"z"]
                scalar2 = MinHash(num_perm=perm, seed=1)
                batched2 = MinHash(num_perm=perm, seed=1)
                # Same deduped oracle by the same idempotence proof.
                for item in (b"x", b"y", b"z"):
                    scalar2.update(item)
                batched2.update_batch(iter(tail_items))
                scalar2_lanes = scalar2.digest().tolist()
                self.assertEqual(batched2.digest().tolist(), scalar2_lanes)
                dropped2 = MinHash(num_perm=perm, seed=1)
                dropped2.update_batch(tail_items[:-1])
                self.assertNotEqual(dropped2.digest().tolist(), scalar2_lanes)
        self.assertEqual(judged, 2, f"judged {judged} perm widths, want 2 (table truncated?)")

    @given(
        n=st.integers(min_value=0, max_value=200),
        perm=st.sampled_from([32, 128]),
        seed=st.integers(min_value=0, max_value=2**32 - 1),
    )
    @settings(max_examples=20, deadline=None)
    def test_update_batch_matches_scalar_random(self, n: int, perm: int, seed: int) -> None:
        """Random short batches (incl. empty) fold lane-for-lane as scalar."""
        import random

        rng = random.Random(seed)
        items = [rng.randbytes(rng.randint(0, 16)) for _ in range(n)]
        scalar = MinHash(num_perm=perm, seed=1)
        batched = MinHash(num_perm=perm, seed=1)
        for item in items:
            scalar.update(item)
        batched.update_batch(items)
        self.assertEqual(batched.digest().tolist(), scalar.digest().tolist())


class TestPropertyBandBuckets(unittest.TestCase):
    """Randomized parity: bucket keys match a reference reconstruction.

    ``band_buckets`` derives the LSH band keys straight from the packed
    fingerprint bytes (bytes slicing + hex) — it drives recall in both the
    index build and the query path, so the fast slicing must agree with an
    independent reconstruction from the unpacked uint32 hash values.
    """

    @given(
        perm=st.sampled_from([64, 128]),
        seed=st.integers(min_value=0, max_value=2**32 - 1),
        # Splits whose bands fit inside the smaller of the two permutation
        # counts; a split wider than the fingerprint is refused outright
        # (see ``test_banding_past_the_fingerprint_raises``).
        br=st.sampled_from([(8, 4), (8, 8), (16, 4), (25, 2), (32, 2), (64, 1)]),
    )
    @settings(max_examples=40, deadline=None)
    def test_bucket_keys_match_reference(self, perm: int, seed: int, br: tuple[int, int]) -> None:
        import random
        import struct

        from resembl.lsh import band_buckets
        from resembl.models import minhash_new, minhash_pack

        b, r = br
        rng = random.Random(seed)
        m = minhash_new(perm)
        for token in rng.sample(range(10_000), rng.randint(1, 60)):
            m.update(str(token).encode("utf-8"))
        packed = minhash_pack(m)

        # Reference: unpack the uint32 digest, group into b bands of r
        # values, and hex-encode each band's big-endian bytes.
        values = struct.unpack(f">{perm}I", packed[8 : 8 + 4 * perm])
        expected = [
            b"".join(v.to_bytes(4, "big") for v in values[i * r : (i + 1) * r]).hex()
            for i in range(b)
        ]

        buckets = band_buckets(packed, perm, b, r)
        self.assertEqual(buckets, expected)
        self.assertEqual(len(buckets), b)

    def test_malformed_blob_raises(self) -> None:
        """Corrupt payloads raise ValueError, never crash the caller."""
        from resembl.lsh import band_buckets

        with self.assertRaises(ValueError):
            band_buckets(b"not-a-blob", 128, 25, 5)
        with self.assertRaises(ValueError):
            band_buckets(b"RMLH" + b"\x00" * 4, 128, 25, 5)  # bad perm count

    def test_banding_past_the_fingerprint_raises(self) -> None:
        """A banding needing more values than the blob holds is refused.

        Slicing past the end of the blob would return a short, or empty,
        slice, and every over-long band would share the empty bucket key, so
        the index would answer every query with every snippet.
        """
        from resembl.lsh import band_buckets
        from resembl.models import minhash_new, minhash_pack

        packed = minhash_pack(minhash_new(128))
        with self.assertRaises(ValueError):
            band_buckets(packed, 128, 100, 64)  # 6400 values out of 128
        with self.assertRaises(ValueError):
            band_buckets(packed, 128, 0, 5)
        with self.assertRaises(ValueError):
            band_buckets(packed, 128, 25, 0)


class TestPropertyJaccardBatch(unittest.TestCase):
    """Randomized parity: the vectorized batch Jaccard equals per-blob scoring.

    ``minhash_jaccard_batch`` is the find hot path (SIMD over the whole
    candidate set), so its values must be bit-identical to the per-blob
    ``minhash_jaccard`` for arbitrary fingerprints, permutation counts, and
    duplicate/legacy blobs.
    """

    @given(
        n=st.integers(min_value=1, max_value=120),
        perm=st.sampled_from([32, 64, 128]),
        seed=st.integers(min_value=0, max_value=2**32 - 1),
    )
    @settings(max_examples=40, deadline=None)
    def test_batch_matches_per_blob(self, n: int, perm: int, seed: int) -> None:
        import random

        from resembl.models import (
            minhash_jaccard,
            minhash_jaccard_batch,
            minhash_new,
            minhash_pack,
        )

        rng = random.Random(seed)
        blobs = []
        for _ in range(n):
            m = minhash_new(perm)
            # One ``update_batch`` per blob instead of a scalar ``update``
            # per token: both fold the same items to the same digest
            # (pinned in TestPropertyUpdateBatch), and these blobs are
            # fixtures for the batch-vs-scalar Jaccard parity below, not
            # a second scalar-update oracle. Same ``rng`` draws in the
            # same order, so the fixtures are byte-identical.
            m.update_batch(
                [
                    str(token).encode("utf-8")
                    for token in rng.sample(range(10_000), rng.randint(1, 60))
                ]
            )
            blobs.append(minhash_pack(m))
        # A byte-identical duplicate exercises the memcmp fast path.
        blobs.append(blobs[0])

        query = blobs[0]
        batch = minhash_jaccard_batch(query, blobs)
        per_blob = [minhash_jaccard(query, b) for b in blobs]

        # Bit-identical, not ``==``: list equality cannot tell ``-0.0``
        # from ``+0.0`` (the signed-zero lane this class guards below),
        # so a batch lane with the wrong sign bit would pass here.
        # ``per_blob`` is not mutated between the two comparisons, so its
        # packed bits are built once instead of per comparison.
        per_blob_bits = _float_bits(per_blob)
        self.assertEqual(_float_bits(batch), per_blob_bits)
        # The batch-vs-scalar parity above would pass a shared -0.0/+0.0
        # or 1-ulp-off lane; pin the endpoints bit-exact too. The
        # duplicate blob exercises the memcmp fast path.
        self.assertEqual(_float_bits([batch[0]]), _float_bits([1.0]))
        self.assertEqual(_float_bits([batch[-1]]), _float_bits([1.0]))

        # Chunking must not change results (exercises the 50k boundary).
        chunked = minhash_jaccard_batch(query, blobs, chunk_size=16)
        self.assertEqual(_float_bits(chunked), per_blob_bits)

    def test_short_last_batch_and_extreme_hashvalues(self):
        """Short final chunk + 0 / max lanes stay bit-identical to scalar.

        The vectorized pass reshapes a joined chunk; a short last batch
        must not read past the end or append spare lanes, and hash
        values at the uint32 extremes must count exactly as scalar does.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        query = _packed([0, 2**32 - 1, 7, 7])
        blobs = [
            _packed([0, 2**32 - 1, 7, 7]),
            _packed([0, 0, 0, 0]),
            _packed([2**32 - 1] * 4),
            _packed([1, 2, 3, 4]),
            _packed([0, 2**32 - 1, 7, 8]),
        ]
        expected = [minhash_jaccard(query, b) for b in blobs]
        # Independent lane counts, not just scalar parity: matching
        # lanes are lane 0 (0), lane 1 (2**32-1), and both 7s, so the
        # blobs match 4/4, 1/4, 1/4, 0/4, and 3/4 lanes.  Scalar and
        # batch agreeing on a wrong shared denominator would pass a
        # parity-only check.
        self.assertEqual(_float_bits(expected), _float_bits([1.0, 0.25, 0.25, 0.0, 0.75]))
        # Raw float64 bits, not ``==``: the 0.0 lane above must not
        # hide a ``-0.0`` batch lane (``0.0 == -0.0``).
        expected_bits = _float_bits(expected)
        judged = 0
        for chunk_size in (1, 2, 3, 50_000):
            judged += 1
            self.assertEqual(
                _float_bits(minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)),
                expected_bits,
                f"chunk_size={chunk_size}",
            )
        self.assertEqual(judged, 4, f"judged {judged} chunk sizes, want 4 (table truncated?)")

    def test_batch_bit_identical_at_permutation_extremes(self):
        """Bit-identical at the smallest and largest accepted perm counts.

        ``minhash_jaccard_batch`` counts in int64 and divides in float64;
        at 4096 permutations a count fits exactly either way, but a
        float32 intermediate or a narrower accumulator would show first
        at the extremes.  Compare every lane as raw float64 bits
        (``struct.pack`` -- ``assertEqual`` on floats cannot tell
        ``-0.0`` from ``+0.0``) against scalar ``minhash_jaccard``
        at perm 3 (smallest non-degenerate odd) and 4096 (MAX_NUM_PERM),
        with a chunk size that leaves a short final batch each time.
        """
        import random as _random

        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        judged = 0
        for perm in (3, 4096):
            judged += 1
            rng = _random.Random(perm)
            query = _packed([rng.randrange(2**32) for _ in range(perm)])
            blobs = [_packed([rng.randrange(2**32) for _ in range(perm)]) for _ in range(9)]
            blobs[0] = query
            expected = [minhash_jaccard(query, b) for b in blobs]
            self.assertEqual(
                _float_bits(minhash_jaccard_batch(query, blobs, chunk_size=4)),
                _float_bits(expected),
                f"perm={perm}",
            )
        self.assertEqual(judged, 2, f"judged {judged} perm widths, want 2 (table truncated?)")

    def test_batch_bit_parity_at_odd_perm_counts(self):
        """Bit-identical at odd perm counts (5, 7, 33, 127, 129).

        The other parity guards here use even or round widths (2, 3,
        32/64/128, 4096, 4-lane hand packs), so a lane form whose
        reshape or strided header drop assumed an even row width --
        dropping or duplicating the last lane of every row -- would
        pass them all while mis-scoring every odd-width fingerprint
        in production.  Candidates cover every lane matching (1.0),
        exactly one matching (``1/perm``, a non-terminating binary
        fraction at these widths, so the float64 division must land
        on the scalar's correctly-rounded bits), none matching
        (0.0), and a short final batch (``chunk_size=2`` over 3
        blobs).  Every lane is compared as raw float64 bits.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        judged = 0
        for perm in (5, 7, 33, 127, 129):
            judged += 1
            with self.subTest(perm=perm):
                query = _packed(list(range(perm)))
                blobs = [
                    query,  # every lane matches: 1.0
                    _packed([999] * perm),  # no lane matches: 0.0
                    _packed([0] + [999] * (perm - 1)),  # first lane only: 1/perm
                ]
                expected = [minhash_jaccard(query, b) for b in blobs]
                # Bit-compare, not ``==``: ``0.0 == -0.0`` and a 1-ulp-off
                # ``1.0/perm`` must not pass as the exact expected lane.
                self.assertEqual(_float_bits(expected), _float_bits([1.0, 0.0, 1.0 / perm]))
                # ``expected`` never changes across chunk sizes; pack its
                # bits once instead of once per chunk comparison (the
                # signed-zero/short-batch guards below do the same).
                expected_bits = _float_bits(expected)
                for chunk_size in (2, 50_000):
                    batch = minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)
                    self.assertEqual(len(batch), len(blobs), f"chunk_size={chunk_size}")
                    self.assertEqual(_float_bits(batch), expected_bits, f"chunk_size={chunk_size}")
        self.assertEqual(judged, 5, f"judged {judged} odd perm counts, want 5 (table truncated?)")

    def test_batch_bit_identical_at_packed_minimum_perm(self):
        """Bit-identical at perm 2, the smallest count the packed form accepts.

        ``test_batch_bit_identical_at_permutation_extremes`` guards perm
        3 and 4096; perm 2 is the packed header's own floor
        (``minhash_num_perm`` refuses counts below 2), where a lane
        form that dropped its last lane, or refused the floor count
        as corrupt, would surface only here.  Candidates cover both
        lanes matching (1.0), one matching (0.5 -- a lane the
        perm-3/4096 guards never produce at this width), none
        matching (the signed-zero lane), and the short final batch
        a ``chunk_size`` of 3 over 4 blobs leaves.  Every lane is
        compared as raw float64 bits against the scalar path.
        """
        import random as _random

        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        rng = _random.Random(2)
        query = _packed([rng.randrange(2**32) for _ in range(2)])
        q0, q1 = struct.unpack(">2I", query[8:])
        # One-lane matches differ from the query in exactly one lane, and
        # the zero-match blob differs in both: ``+1 mod 2**32`` always
        # differs from its lane (including the 2**32-1 -> 0 wrap), whereas
        # a fixed [0, 0] blob matches any zero lane and scores 0.5, not
        # the claimed zero-match lane.
        blobs = [
            query,  # both lanes match: 1.0
            _packed([q0, (q1 + 1) % (2**32)]),  # first lane only: 0.5
            _packed([(q0 + 1) % (2**32), q1]),  # second lane only: 0.5
            _packed([(q0 + 1) % (2**32), (q1 + 1) % (2**32)]),  # none: 0.0
        ]
        expected = [minhash_jaccard(query, b) for b in blobs]
        # Independent values, not just scalar parity (see the extreme-
        # hashvalues guard): both lanes, exactly one lane, the other
        # lane, then neither.
        self.assertEqual(_float_bits(expected), _float_bits([1.0, 0.5, 0.5, 0.0]))
        # ``expected`` never changes across chunk sizes; pack its bits
        # once instead of once per chunk comparison (the signed-zero/
        # short-batch guards below do the same).
        expected_bits = _float_bits(expected)
        judged = 0
        for chunk_size in (3, 50_000):
            judged += 1
            batch = minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)
            self.assertEqual(len(batch), len(blobs), f"chunk_size={chunk_size}")
            self.assertEqual(_float_bits(batch), expected_bits, f"chunk_size={chunk_size}")
        self.assertEqual(judged, 2, f"judged {judged} chunk sizes, want 2 (table truncated?)")

    def test_batch_bit_parity_signed_zero_and_short_batch(self):
        """Every lane bit-identical to scalar, including a -0.0 lane.

        ``assertEqual`` on floats cannot tell ``0.0`` from ``-0.0``
        (``0.0 == -0.0``), so a vector pass that produced ``-0.0`` where
        the scalar produces ``+0.0`` (the sign of a zero count divided
        by ``num_perm``) would pass every other batch test here.  Compare
        the raw float64 bits of each lane, sign included, against the
        scalar path — over a zero-match candidate (the only lane that
        can be signed zero), the all-equal lane, and a short final
        chunk (``chunk_size=2`` over 3 blobs leaves a 1-lane batch whose
        spare lanes must not be stored or appended).
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        query = _packed([10, 20, 30, 40])
        blobs = [
            _packed([1, 2, 3, 4]),  # zero matches: the signed-zero lane
            _packed([10, 20, 30, 40]),  # every lane matches: 1.0
            _packed([10, 99, 99, 99]),  # one match in a short final batch
        ]
        expected = [minhash_jaccard(query, b) for b in blobs]
        # Bits, not ``==``: -0.0 would pass an equality assert (0.0 == -0.0).
        self.assertEqual(_float_bits([expected[0]]), _float_bits([0.0]))
        # ``expected`` never changes across chunk sizes; pack its bits
        # once instead of once per chunk comparison.
        expected_bits = _float_bits(expected)
        judged = 0
        for chunk_size in (2, 50_000):
            judged += 1
            batch = minhash_jaccard_batch(query, blobs, chunk_size=chunk_size)
            self.assertEqual(len(batch), len(blobs), f"chunk_size={chunk_size}")
            self.assertEqual(_float_bits(batch), expected_bits, f"chunk_size={chunk_size}")
        self.assertEqual(judged, 2, f"judged {judged} chunk sizes, want 2 (table truncated?)")

    def test_batch_default_chunk_boundary_keeps_short_tail_lane(self):
        """Default 50_000 chunk: 50_001st lane kept, bit-identical to scalar.

        Every other batch parity test passes an explicit ``chunk_size``
        (1, 2, 3, 4, 16) or relies on a corpus far below the default, so
        a fault in the shipped default's ``range`` step (an off-by-one
        stride, a ``<`` instead of ``<=``, a dropped short final batch)
        would leave the last candidate unscored while all explicit-chunk
        tests stay green.  50_001 perm-4 blobs at the *default* chunk
        size leaves a 1-lane second batch whose spare lanes must not be
        stored; that tail lane (one match in four) and an interior
        exact lane are compared as raw float64 bits against scalar,
        with length pinned so a dropped tail cannot hide behind a
        matching prefix.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        query = _packed([10, 20, 30, 40])
        # 50_001 = default chunk (50_000) + a 1-lane tail.  Interior
        # lanes rotate so no lane is a trivial repeat of its neighbour.
        # Precompiled 4-lane packer: ``_packed`` rebuilt the ``">4I"``
        # format (and the 8-byte header) per blob; hoisting both cuts
        # the fixture build (measured ~19 ms over 50_001 blobs) with
        # byte-identical output.
        lane_header = b"RMLH" + struct.pack(">I", 4)
        lane_pack = struct.Struct(">4I").pack
        blobs = [
            lane_header
            + lane_pack((10 + i) % 97 + 1, (20 + i) % 89 + 3, (30 + i) % 83 + 5, (40 + i) % 79 + 7)
            for i in range(50_001)
        ]
        blobs[40_000] = query  # exact lane: 1.0
        blobs[-1] = _packed([10, 99, 99, 99])  # tail lane: exactly one match
        batch = minhash_jaccard_batch(query, blobs)  # default chunk_size
        self.assertEqual(len(batch), len(blobs))
        expected = [minhash_jaccard(query, blobs[i]) for i in (0, 40_000, 50_000)]
        self.assertEqual(_float_bits(expected), _float_bits([0.0, 1.0, 0.25]))
        self.assertEqual(
            _float_bits([batch[i] for i in (0, 40_000, 50_000)]), _float_bits(expected)
        )

    def test_batch_rejects_non_positive_or_non_integer_chunk_size(self) -> None:
        """An invalid chunk band is refused before any lane is scored.

        The batched pass documents ``ValueError`` for a ``chunk_size`` that is
        not a positive integer: ``True`` would otherwise be read as 1 (one
        candidate per lane batch) and a float would leak a bare ``TypeError``
        from ``range``, so a caller probing with ``except ValueError`` would
        treat the guard itself as a crash.  The refusal must hold even for an
        empty candidate list, where no lane ever runs.
        """
        from typing import Any, cast

        from resembl.models import minhash_jaccard_batch

        query = _packed([10, 20, 30, 40])
        blobs = [_packed([10, 20, 30, 40])]
        # Integral and non-finite floats included: ``int(chunk_size)``
        # truncation/round-trip would silently accept 2.0 (and a float
        # ``range`` step would leak ``TypeError`` for NaN/Inf instead
        # of the documented ``ValueError``).
        judged = 0
        for chunk_size in (0, -1, True, False, 1.5, 2.0, float("nan"), float("inf"), "2", None):
            judged += 1
            with self.subTest(chunk_size=chunk_size):
                with self.assertRaises(ValueError):
                    minhash_jaccard_batch(query, blobs, chunk_size=cast("Any", chunk_size))
                with self.assertRaises(ValueError):
                    minhash_jaccard_batch(query, [], chunk_size=cast("Any", chunk_size))
        self.assertEqual(judged, 10, f"judged {judged} chunk sizes, want 10 (table truncated?)")

    @given(seed=st.integers(min_value=0, max_value=2**32 - 1))
    @settings(max_examples=10, deadline=None)
    def test_permutation_mismatch_raises(self, seed: int) -> None:
        import random

        from resembl.models import (
            minhash_jaccard_batch,
            minhash_new,
            minhash_pack,
        )

        rng = random.Random(seed)
        a = minhash_new(128)
        b = minhash_new(64)
        for _ in range(10):
            a.update(str(rng.random()).encode("utf-8"))
            b.update(str(rng.random()).encode("utf-8"))
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(minhash_pack(a), [minhash_pack(b)])

    def test_corrupt_packed_headers_raise_in_scalar_and_batch(self) -> None:
        """A correct magic and length do not make an invalid header valid."""
        from resembl.models import minhash_jaccard, minhash_jaccard_batch, minhash_new, minhash_pack

        valid = minhash_pack(minhash_new(32))
        corrupt = valid[:4] + (31).to_bytes(4, "big") + valid[8:]
        with self.assertRaises(ValueError):
            minhash_jaccard(corrupt, corrupt)
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(valid, [corrupt])

    def test_batch_refuses_wrong_length_candidates_like_scalar(self) -> None:
        """Wrong-length/header candidates: batch refusal equals scalar verbatim.

        ``test_corrupt_packed_headers_raise_in_scalar_and_batch`` pins a
        header claiming 31 against a 32-perm payload, and
        :mod:`resembl._lane_contract_selftest` pins long/short/wrong-perm
        refusals from an installed wheel -- but nothing in the normal
        suite runs those through the NumPy lanes, so a reshape that
        scored a spare lane (or raised a bare NumPy error) in place of
        the scalar ``ValueError`` would ship green here.  Each malformed
        candidate is driven as the sole lane, as the tail lane of its
        own one-candidate chunk, and mid-chunk beside genuine lanes;
        the ``(type, message)`` pair must equal scalar
        ``minhash_jaccard``'s exactly.  The genuine lane alone stays
        exact (0.25) beside every refusal, so the check cannot pass by
        refusing everything.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        def refusal(run):
            try:
                run()
            except ValueError as exc:
                return (type(exc).__name__, str(exc))
            raise AssertionError("malformed candidate was scored instead of refused")

        query = _packed([10, 20, 30, 40])
        genuine = _packed([10, 99, 99, 99])
        malformed = (
            genuine + b"XX",  # valid header, trailing bytes
            genuine[:-4],  # truncated payload
            b"RMLH" + struct.pack(">I", 4),  # header only, no lanes
            b"RMLH",  # shorter than the 8-byte header
            _packed([10, 20, 30]),  # wrong permutation count
            b"RMLH" + struct.pack(">I", 1) + struct.pack(">I", 10),  # below floor
            b"RMLH" + struct.pack(">I", 4097) + b"x" * 8,  # above cap
        )
        judged = 0
        for blob in malformed:
            judged += 1
            with self.subTest(blob=blob[:12]):
                want = refusal(lambda blob=blob: minhash_jaccard(query, blob))
                self.assertEqual(
                    refusal(lambda blob=blob: minhash_jaccard_batch(query, [blob])), want
                )
                self.assertEqual(
                    refusal(
                        lambda blob=blob: minhash_jaccard_batch(
                            query, [genuine, blob, genuine], chunk_size=1
                        )
                    ),
                    want,
                )
                self.assertEqual(
                    refusal(
                        lambda blob=blob: minhash_jaccard_batch(
                            query, [genuine, blob, genuine], chunk_size=3
                        )
                    ),
                    want,
                )
                # Bits, not ``==``: the genuine lane is exactly one
                # match in four (0.25), and the lane must carry those
                # bits, not merely a float that compares equal to it.
                self.assertEqual(
                    _float_bits(minhash_jaccard_batch(query, [genuine])),
                    _float_bits([0.25]),
                )
        self.assertEqual(judged, 7, f"judged {judged} malformed blobs, want 7 (table truncated?)")

    def test_non_packed_blob_raises_value_error_everywhere(self) -> None:
        """A blob in any non-packed format is rejected, never deserialized.

        Pickle blobs from hostile ``merge`` sources or corrupted databases
        are executable content: both the single-blob and batch scoring paths
        must raise ``ValueError`` instead of unpickling.
        """
        import pickle

        from resembl.models import (
            minhash_jaccard,
            minhash_jaccard_batch,
            minhash_new,
            minhash_pack,
        )

        m = minhash_new(128)
        m.update(b"query")
        query = minhash_pack(m)
        other = minhash_new(128)
        other.update(b"candidate")
        legacy = pickle.dumps(other)

        with self.assertRaises(ValueError):
            minhash_jaccard(query, legacy)
        with self.assertRaises(ValueError):
            minhash_jaccard_batch(query, [legacy])

    def test_batch_non_packed_lane_refuses_after_good_chunks(self) -> None:
        """A non-packed lane in a later chunk refuses like scalar, bits intact.

        The lane above judges a lone non-packed blob and
        ``test_batch_refuses_wrong_length_candidates_like_scalar`` judges
        malformed packed lanes, but neither drives a non-packed lane
        *after* a chunk the NumPy pass has already scored: the batched
        pass discards earlier results and falls back to the scalar path
        for the whole list, so a chunk-crossing fault -- earlier lanes
        returned beside the refusal, lanes scored past the bad lane, a
        bare NumPy error in place of the scalar ``ValueError`` -- would
        ship green here.  Genuine lanes before and after the bad lane
        are distinct (1.0 / 0.25 / 0.0), so a truncated, reordered or
        completion-ordered result cannot hide behind equal lanes, and
        the all-packed list stays bit-identical to scalar beside it.
        """
        from resembl.models import minhash_jaccard, minhash_jaccard_batch

        def refusal(run):
            try:
                run()
            except ValueError as exc:
                return (type(exc).__name__, str(exc))
            raise AssertionError("non-packed lane was scored instead of refused")

        query = _packed([10, 20, 30, 40])
        genuine = [
            _packed([10, 20, 30, 40]),  # 1.0
            _packed([10, 99, 99, 99]),  # 0.25
            _packed([9, 9, 9, 9]),  # 0.0
        ]
        self.assertEqual(
            _float_bits([minhash_jaccard(query, blob) for blob in genuine]),
            _float_bits([1.0, 0.25, 0.0]),
        )
        legacy = b"not-a-packed-blob"
        want = refusal(lambda: minhash_jaccard(query, legacy))
        judged = 0
        for chunk_size in (1, 2, 50_000):
            for blobs in (
                [genuine[0], legacy, genuine[1]],
                [legacy, genuine[0], genuine[1]],
                [genuine[0], genuine[1], legacy],
            ):
                judged += 1
                with self.subTest(chunk_size=chunk_size, blobs=blobs):
                    self.assertEqual(
                        refusal(
                            lambda blobs=blobs, chunk_size=chunk_size: minhash_jaccard_batch(
                                query, blobs, chunk_size=chunk_size
                            )
                        ),
                        want,
                    )
                    self.assertEqual(
                        _float_bits(minhash_jaccard_batch(query, genuine, chunk_size=chunk_size)),
                        _float_bits([1.0, 0.25, 0.0]),
                    )
        self.assertEqual(judged, 9, f"judged {judged} chunk shapes, want 9 (table truncated?)")
        # A non-packed query falls back the same way over a multi-lane list.
        self.assertEqual(
            refusal(lambda: minhash_jaccard_batch(legacy, genuine, chunk_size=2)),
            refusal(lambda: minhash_jaccard(legacy, genuine[0])),
        )


class TestPropertyHybridBound(unittest.TestCase):
    """Interior ``_hybrid_upper_bound`` lanes equal scalar ``score_hybrid`` bits.

    The find ranking loop prunes and ranks with this bound (and its
    inlined twin in ``snippet_find_matches``); the contract is
    bit-identity with ``score_hybrid(jaccard, 100.0, weight)`` term for
    term, sign of zero included.  Nothing in the normal suite drove
    the interior lanes (the pin lived in
    :mod:`resembl._lane_contract_selftest`, which the suite does not
    collect), so a reassociated product (``jaccard * (100 * weight)``)
    would prune against a bound a few ulps off while every endpoint
    still snaps.  The regrouped form is asserted to differ on this
    fixture, so the bit compare cannot pass vacuously; the hoisted
    ``_lev_term`` the ranking loop passes must not move a bit either.
    """

    def test_hybrid_bound_interior_lanes_match_scalar_bits(self) -> None:
        """Every interior lane matches ``score_hybrid`` as raw float64 bits."""
        import random

        from resembl.core import _hybrid_upper_bound
        from resembl.scoring import score_hybrid

        def regrouped(jaccard: float, weight: float) -> float:
            return min(100.0, max(0.0, (jaccard * (100 * weight)) + (100.0 * (1 - weight))))

        jaccards = [0.0, 0.1, 1 / 3, 0.5, 0.9, 0.999999, 1.0]
        weights = [0.0, 0.00011, 0.1, 0.4, 1 / 3, 0.9, 1.0]
        judged = 0
        reassociated_differs = False
        for weight in weights:
            hoisted = 100.0 * (1 - weight)
            for jaccard in jaccards:
                want = score_hybrid(jaccard, 100.0, weight)
                self.assertEqual(
                    _float_bits([_hybrid_upper_bound(jaccard, weight)]),
                    _float_bits([want]),
                    f"bound bits diverged: jaccard={jaccard!r} weight={weight!r}",
                )
                self.assertEqual(
                    _float_bits([_hybrid_upper_bound(jaccard, weight, hoisted)]),
                    _float_bits([want]),
                    f"hoisted-term bound bits diverged: jaccard={jaccard!r} weight={weight!r}",
                )
                judged += 1
                if jaccard not in (0.0, 1.0) and _float_bits(
                    [regrouped(jaccard, weight)]
                ) != _float_bits([want]):
                    reassociated_differs = True
        rng = random.Random(7)
        for _ in range(512):
            jaccard = rng.random()
            weight = rng.random()
            want = score_hybrid(jaccard, 100.0, weight)
            self.assertEqual(
                _float_bits([_hybrid_upper_bound(jaccard, weight)]),
                _float_bits([want]),
                f"random bound lane diverged: jaccard={jaccard!r} weight={weight!r}",
            )
            judged += 1
            if _float_bits([regrouped(jaccard, weight)]) != _float_bits([want]):
                reassociated_differs = True
        self.assertTrue(
            reassociated_differs,
            "regrouped bound already matches on this fixture; bit check would be vacuous",
        )
        self.assertEqual(
            _float_bits([_hybrid_upper_bound(-0.0, 0.4)]),
            _float_bits([score_hybrid(-0.0, 100.0, 0.4)]),
        )
        self.assertEqual(judged, 7 * 7 + 512, f"judged {judged} bound lanes, want {7 * 7 + 512}")


class TestPropertyWorkerBands(unittest.TestCase):
    """Worker band counts respect the affinity cap, never machine CPUs.

    ``available_cpu_count`` sizes every pooled form (reindex, import,
    serve reindex); a pinned process (``taskset``, cgroup mask) must
    get bands from the CPUs it may run on, not ``os.cpu_count()``.
    The pin lived only in :mod:`resembl._lane_contract_selftest`,
    which the suite does not collect, so a fallback to ``cpu_count``
    ahead of the affinity mask would ship green here.
    """

    def test_worker_band_count_respects_affinity_cap(self) -> None:
        """Affinity mask wins; indeterminable counts fall through; never below 1."""
        from unittest.mock import patch

        from resembl.core import adaptive_worker_count, available_cpu_count

        judged = 0
        # Zero from the preferred source floors at 1, never a 0-band pool.
        with patch("resembl.core.os.process_cpu_count", return_value=0, create=True):
            self.assertEqual(available_cpu_count(), 1)
            judged += 1
        # Missing process_cpu_count: the affinity mask wins over cpu_count.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(available_cpu_count(), 3)
            judged += 1
        # Indeterminable (None) preferred count falls through to the mask.
        with (
            patch("resembl.core.os.process_cpu_count", return_value=None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2, 3}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(available_cpu_count(), 4)
            judged += 1
        # Raising/empty mask falls through to cpu_count; zero floors at 1.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch(
                "resembl.core.os.sched_getaffinity",
                side_effect=OSError("no affinity"),
                create=True,
            ),
            patch("resembl.core.os.cpu_count", return_value=9),
        ):
            self.assertEqual(available_cpu_count(), 9)
            judged += 1
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value=set(), create=True),
            patch("resembl.core.os.cpu_count", return_value=0),
        ):
            self.assertEqual(available_cpu_count(), 1)
            judged += 1
        # Threshold and cap: ~100 items per band, capped, floored.
        self.assertEqual(adaptive_worker_count(10_000, 3), 3)
        judged += 1
        self.assertEqual(adaptive_worker_count(99, 8), 1)
        judged += 1
        self.assertEqual(adaptive_worker_count(100, 8), 2)
        judged += 1
        self.assertEqual(adaptive_worker_count(0, 8), 1)
        judged += 1
        self.assertEqual(adaptive_worker_count(10_000, 0), 1)
        judged += 1
        self.assertEqual(judged, 10, f"judged {judged} band cases, want 10")


class TestPropertyShippedIsaPins(unittest.TestCase):
    """Every workflow driving Go code names the shipped ISA level literally.

    Section 3 of the lane review: release, benchmark and test builds
    must name one level (``GOAMD64=v1`` / ``GOARM64=v8.0`` /
    ``GOEXPERIMENT=`` empty), never the build machine's level. The
    not-wide scan in ``test_ci_images`` refuses a wide spelling, but
    a dropped pin passes it: the runner's ambient env then decides
    the level, and a gain measured there is not a gain at the shipped
    level. Pin each Go-driving workflow by literal presence, so a
    dropped or widened pin fails here. ``build.yml`` drives no Go
    build (``make dist-verify`` is the Python sdist/wheel check), so
    it carries no pin and is not judged.

    The judged set is detected, not named: a workflow joins it the
    moment it installs Go (``actions/setup-go@``), extracts Go
    (``github/codeql-action/`` -- the CodeQL Go leg compiles
    ``service/``), or runs a Go-driving target (``make service-*``,
    ``make coverage``, or a literal ``go test|build|vet|run|install|
    generate``). Naming the four current workflows would pass
    vacuously for a fifth that drives Go without ever being added to
    the list, running at whatever level the runner exports.
    """

    def test_go_workflows_name_shipped_level_literally(self) -> None:
        workflows = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        go_driving_re = _GO_DRIVING_RE
        checked = 0
        judged_names: list[str] = []
        for workflow in sorted(workflows.iterdir()):
            if workflow.suffix != ".yml":
                continue
            text = workflow.read_text(encoding="utf-8")
            if not (
                "actions/setup-go@" in text
                or "github/codeql-action/" in text
                or go_driving_re.search(text)
            ):
                continue
            checked += 1
            judged_names.append(workflow.name)
            with self.subTest(workflow=workflow.name):
                self.assertIn(
                    "GOAMD64: v1",
                    text,
                    f"{workflow.name}: shipped GOAMD64 pin dropped or widened",
                )
                self.assertIn(
                    "GOARM64: v8.0",
                    text,
                    f"{workflow.name}: shipped GOARM64 pin dropped or widened",
                )
                self.assertIn(
                    'GOEXPERIMENT: ""', text, f"{workflow.name}: shipped GOEXPERIMENT pin dropped"
                )
        self.assertEqual(
            sorted(judged_names),
            ["codeql.yml", "coverage.yml", "service.yml", "tests.yml"],
            f"judged Go-driving workflows {sorted(judged_names)}; a new one must carry the pins",
        )
        self.assertEqual(checked, 4, f"judged {checked} workflow pins, want 4")


class TestPropertyPackedStorage(unittest.TestCase):
    """Property-based tests for the packed fingerprint format."""

    @given(code=asm_text)
    @settings(max_examples=100, deadline=None)
    def test_pack_unpack_roundtrip(self, code: str) -> None:
        """minhash_pack -> minhash_unpack must round-trip any fingerprint.

        Pinned on the header, the exact lane bytes and the restored
        digest integers, not on jaccard == 1.0 twice: a pack that
        zero-filled every lane (or an unpack that discarded the lanes)
        restores a constant fingerprint that is 1.0 against itself on
        both checks below, so the self-equalities passed while the
        stored bytes carried no fingerprint at all. The header and
        lane-bytes pins fail on that fault, and the digest pin fails
        on any lane permutation the pack/unpack pair shares.
        """
        from resembl.models import minhash_pack, minhash_unpack

        m = code_create_minhash(code)
        raw = minhash_pack(m)
        # One digest copy for the three pins below instead of three:
        # ``m`` is not mutated between them, so the lanes are identical.
        digest = m.digest()
        self.assertTrue(raw.startswith(MINHASH_MAGIC))
        num_perm = digest.shape[0]
        self.assertEqual(raw[4:8], struct.pack(">I", num_perm))
        self.assertEqual(len(raw), 8 + 4 * num_perm)
        self.assertEqual(raw[8:], digest.astype(">u4").tobytes())
        restored = minhash_unpack(raw)
        self.assertEqual(restored.num_perm, num_perm)
        self.assertEqual(restored.seed, MINHASH_SEED)
        self.assertEqual(restored.digest().tolist(), digest.tolist())
        self.assertEqual(_float_bits([m.jaccard(restored)]), _float_bits([1.0]))
        # Packed Jaccard agrees with the object-based Jaccard.
        from resembl.models import minhash_jaccard

        self.assertEqual(_float_bits([minhash_jaccard(raw, raw)]), _float_bits([1.0]))

    @given(code=asm_text.filter(lambda c: c.strip()))
    @settings(max_examples=100, deadline=None)
    def test_checksum_matches_stored_minhash(self, code: str) -> None:
        """The checksum identifies the exact code; equal minhash for equal checksum."""
        from sqlmodel import Session, delete

        from resembl.core import snippet_add, snippet_get
        from resembl.models import Snippet

        # A fresh in-memory engine per example paid create_all + pool
        # teardown 100 times. One shared engine with the
        # snippet table cleared per example exercises the same stored
        # row with less setup; engines are per-example isolated by
        # the clear, not by identity. No figure is claimed for the
        # sharing: it was never recorded with a base, rounds or noise
        # floor, so it decides nothing.
        engine = _shared_memory_engine()
        # Whole clear/add/read sequence under the use lock: every session
        # on this StaticPool engine shares one connection/transaction,
        # so a concurrent example's commit would publish (or rollback
        # discard) this example's pending delete/add.
        # One lex for the expected values: ``snippet_prepare`` derives the
        # checksum and the packed fingerprint from a single token stream,
        # instead of lexing *code* three more times here (lookup key,
        # checksum assertion, fingerprint assertion) on top of the lex
        # ``snippet_add`` itself performs. The strategy filters to
        # non-whitespace code, so prepare never returns ``None`` here.
        from resembl.core import snippet_prepare

        prepared = snippet_prepare("prop", code)
        assert prepared is not None  # narrow for the type checker
        expected_checksum, _name, _stored_code, expected_minhash = prepared
        with _SHARED_MEMORY_USE_LOCK, Session(engine) as session:
            session.exec(delete(Snippet))
            session.commit()
            snippet_add(session, "prop", code)
            snippet = snippet_get(session, expected_checksum)
            self.assertIsNotNone(snippet)
            assert snippet is not None  # narrow for the type checker
            self.assertTrue(snippet.minhash.startswith(b"RMLH"))
            # The docstring's property, not just the header: the row is
            # keyed by the exact checksum of *code*, and its stored
            # minhash is the minhash of *code* -- a ``RMLH`` header over
            # zeros (or another snippet's sketch) passes startswith yet
            # breaks every later find/jaccard against this row.
            self.assertEqual(snippet.checksum, expected_checksum)
            self.assertEqual(snippet.minhash, expected_minhash)

    @given(data=st.binary(max_size=128))
    @settings(max_examples=200, deadline=None)
    def test_malformed_packed_blobs_raise_value_error(self, data: bytes) -> None:
        """Hostile blobs always fail with a controlled ``ValueError``.

        Random bytes (corrupted databases, malicious ``merge`` sources) must
        never reach a deserializer: unpacking raises ``ValueError`` for every
        non-``RMLH`` input — no pickle execution, no ``struct.error``, no
        ``MemoryError``, no huge allocation.
        """
        from resembl.lsh import band_buckets
        from resembl.models import minhash_ensure_packed, minhash_unpack

        if data.startswith(b"RMLH"):
            with self.assertRaises(ValueError):
                minhash_unpack(data)
            with self.assertRaises(ValueError):
                minhash_ensure_packed(data)
            with self.assertRaises(ValueError):
                band_buckets(data, 128, 25, 5)
        else:
            # Non-packed bytes are rejected outright: ValueError is the only
            # possible outcome.
            with self.assertRaises(ValueError):
                minhash_unpack(data)
            with self.assertRaises(ValueError):
                minhash_ensure_packed(data)


if __name__ == "__main__":
    unittest.main()
