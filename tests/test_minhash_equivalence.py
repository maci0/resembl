"""Bit-compatibility tests: resembl.minhash against the datasketch oracle.

``resembl.minhash`` vendors a minimal MinHash and LSH banding search so the
runtime tree does not need ``datasketch`` (and its heavy ``scipy``
dependency).  These tests are the contract that keeps the vendored code
byte-for-byte compatible with datasketch's ``legacy`` scheme (the 1.x
behavior our ``FINGERPRINT_VERSION`` was computed under): fingerprints,
permutation tables, Jaccard values and chosen ``(b, r)`` banding parameters
must all match exactly.  The oracle side always passes
``scheme="legacy"`` — datasketch 2.0's default (``affine32``) is a
different hash family by design, and matching it here would mean rewriting
every stored fingerprint.  If the legacy scheme ever changes, this suite
fails and forces a deliberate compatibility decision (and a
``FINGERPRINT_VERSION`` bump if fingerprints change).
"""

import random
import struct
import unittest
from typing import Any, cast

import numpy as np

from resembl.minhash import MinHash, optimal_param, sha1_hash32

#: The permutation scheme resembl implements; kept in one place so every
#: oracle construction below pins the same family datasketch 1.x used.
LEGACY_SCHEME = "legacy"


class TestSha1Hash32(unittest.TestCase):
    """The element hash must be datasketch's little-endian SHA1 prefix."""

    def test_matches_datasketch_hashfunc(self):
        from datasketch.hashfunc import sha1_hash32 as ds_sha1_hash32

        rng = random.Random(11)
        for _ in range(50):
            data = rng.randbytes(rng.randint(0, 64))
            self.assertEqual(sha1_hash32(data), ds_sha1_hash32(data))

    def test_known_vector(self):
        # SHA1("") = da39a3ee...; first 4 bytes little-endian.
        self.assertEqual(sha1_hash32(b""), 0xEEA339DA)


class TestPermutationsMatchDatasketch(unittest.TestCase):
    """Permutation tables must be identical to datasketch's (seed-1 stream)."""

    def test_permutations_identical(self):
        from datasketch import MinHash as DSMinHash

        judged = 0
        for num_perm in (2, 16, 64, 128, 256):
            judged += 1
            ours = MinHash(num_perm=num_perm)
            theirs = DSMinHash(num_perm=num_perm, scheme=LEGACY_SCHEME)
            np.testing.assert_array_equal(ours.permutations[0], theirs.permutations[0])
            np.testing.assert_array_equal(ours.permutations[1], theirs.permutations[1])
        self.assertEqual(judged, 5, f"judged {judged} num_perm values, want 5 (table truncated?)")


class TestDigestsMatchDatasketch(unittest.TestCase):
    """Fingerprints must be byte-for-byte identical across update paths."""

    def test_random_workloads_produce_identical_digests(self):
        from datasketch import MinHash as DSMinHash

        rng = random.Random(7)
        for _ in range(25):
            num_perm = rng.choice([2, 16, 64, 128])
            ours = MinHash(num_perm=num_perm)
            theirs = DSMinHash(num_perm=num_perm, scheme=LEGACY_SCHEME)
            for _ in range(rng.randint(0, 6)):
                batch = [rng.randbytes(rng.randint(0, 30)) for _ in range(rng.randint(1, 40))]
                if rng.random() < 0.5:
                    for item in batch:
                        ours.update(item)
                        theirs.update(item)
                else:
                    ours.update_batch(batch)
                    theirs.update_batch(batch)
                np.testing.assert_array_equal(ours.digest(), theirs.digest())

    def test_batch_spanning_several_passes_matches_datasketch(self):
        from datasketch import MinHash as DSMinHash

        items = [f"tok{i}".encode() for i in range(10_000)]
        ours = MinHash(num_perm=128)
        theirs = DSMinHash(num_perm=128, scheme=LEGACY_SCHEME)
        ours.update_batch(iter(items))
        theirs.update_batch(items)
        np.testing.assert_array_equal(ours.digest(), theirs.digest())

    def test_update_and_update_batch_agree(self):
        single = MinHash(num_perm=64)
        batched = MinHash(num_perm=64)
        items = [f"tok{i}".encode() for i in range(10)]
        for item in items:
            single.update(item)
        batched.update_batch(items)
        np.testing.assert_array_equal(single.digest(), batched.digest())

    def test_empty_batch_is_a_noop(self):
        m = MinHash(num_perm=64)
        before = m.digest()
        m.update_batch([])
        np.testing.assert_array_equal(before, m.digest())

    def test_concurrent_update_batch_on_one_instance_matches_sequential(self):
        """Banded folds on one shared instance compose to sequential bits.

        ``MinHash`` documents one instance may be shared across threads:
        each pass fold is taken under the instance lock while hashing
        runs outside it, so concurrent ``update_batch`` bands compose
        to exactly the one-thread digest, lane for lane -- the
        stored-fingerprint contract is exact, and a lost lane (the
        pre-lock read-modify-write discard) corrupts it silently.  One
        band spans more than one pass, so pass-level composition is
        covered too.  A counting wrapper proves every band ran exactly
        once, and each non-empty band alone must move the digest off
        the empty sentinel, or a skipped band could hide behind lanes
        another band already set.
        """
        import threading

        from resembl.minhash import _BATCH_PASS

        rng = random.Random(20261211)
        num_perm = 128
        batches = [
            [rng.randbytes(rng.randint(1, 24)) for _ in range(_BATCH_PASS + 17)],
            [rng.randbytes(rng.randint(1, 24)) for _ in range(257)],
            [rng.randbytes(8)],
            [],
        ]
        empty_digest = MinHash(num_perm=num_perm).digest()
        judged_bands = 0
        for band in batches:
            if not band:
                continue
            judged_bands += 1
            probe = MinHash(num_perm=num_perm)
            probe.update_batch(band)
            self.assertTrue(
                bool(np.any(probe.digest() != empty_digest)),
                "band leaves the empty sentinel; a skipped fold would hide",
            )
        # The empty band is skipped above by design; require the
        # remaining three bands were each probed, or a truncated
        # batches list passes with no band proven to move a digest.
        self.assertEqual(judged_bands, 3, f"judged {judged_bands} non-empty bands, want 3")
        sequential = MinHash(num_perm=num_perm)
        for batch in batches:
            sequential.update_batch(batch)
        expected = sequential.digest()
        for _trial in range(2):
            shared = MinHash(num_perm=num_perm)
            barrier = threading.Barrier(len(batches))
            failures: list[BaseException] = []
            failures_lock = threading.Lock()
            ran: list[int] = []

            def fold(
                items: list[bytes],
                target: MinHash,
                gate: threading.Barrier,
                errors: list[BaseException],
                errors_lock: threading.Lock,
                completed: list[int],
            ) -> None:
                try:
                    # Bounded wait: a worker that dies before the barrier
                    # must fail the trial, not hang the survivors (and the
                    # suite) at an unbounded wait.
                    gate.wait(timeout=30)
                    target.update_batch(items)
                    with errors_lock:
                        completed.append(1)
                except BaseException as exc:
                    with errors_lock:
                        errors.append(exc)

            # Daemon workers: a wedged fold fails the bounded join +
            # assertFalse below, but a non-daemon worker would then
            # block interpreter exit forever, turning the failure into
            # a hung suite (bounded join alone does not fix exit).
            threads = [
                threading.Thread(
                    target=fold,
                    args=(batch, shared, barrier, failures, failures_lock, ran),
                    daemon=True,
                )
                for batch in batches
            ]
            for thread in threads:
                thread.start()
            # Join every worker before asserting: asserting inside the
            # join loop would abort on the first stuck worker and leave
            # its peers folding the shared instance after this trial
            # moved on.
            for thread in threads:
                thread.join(timeout=60)
            for thread in threads:
                self.assertFalse(thread.is_alive(), "concurrent fold worker did not finish")
            # ``join`` does not propagate a worker exception (it only prints
            # it), so a lost-update verdict over a worker that raised --
            # e.g. a future synchronized fold refusing concurrent use --
            # would assert about a digest the raising thread never folded.
            if failures:
                raise failures[0]
            self.assertEqual(len(ran), len(batches), "every band must fold exactly once")
            np.testing.assert_array_equal(shared.digest(), expected)

    def test_update_batch_odd_widths_and_mixed_folds_match_scalar(self):
        """Vector/batch lanes keep scalar bits at every lane width and fold mix.

        ``update_batch`` is the NumPy-lane form of ``update``: hv is a
        (perm, elements) uint64 matrix, ``(hv * a + b) % p & max_hash`` runs
        lane-wise, and ``phv.min(axis=0)`` reduces the lanes. MinHash output
        is contractually exact (stored fingerprints must be byte-identical
        to scalar / datasketch), so a truncated, transposed or off-by-one
        lane store in a short batch, an odd permutation width, or when a
        batch fold follows scalar updates would corrupt stored fingerprints
        while the 64-perm, 10-element and multipass tests still pass.
        Every lane is compared, not a checksum or Jaccard: the per-lane
        minimum is the shipped output.
        """
        rng = random.Random(20261211)
        odd_widths = (1, 2, 3, 7, 31, 63, 127, 129, 255)
        for num_perm in odd_widths:
            items = [rng.randbytes(rng.randint(0, 40)) for _ in range(rng.randint(1, 9))]
            # Edge elements: empty (hash of ""), maximal bytes, duplicates
            # (min is idempotent, but a lane must not drop or double-count).
            items.extend([b"", b"\xff" * 64, items[0], items[0]])
            scalar = MinHash(num_perm=num_perm)
            batched = MinHash(num_perm=num_perm)
            # Mixed folds: scalar updates before, between and after the
            # batch fold, so a batch path that reset or ignored lanes
            # written by update() (or vice versa) diverges.
            for item in items[:2]:
                scalar.update(item)
            batched.update_batch(items[2:])
            for item in items[:2]:
                batched.update(item)
            for item in items[2:]:
                scalar.update(item)
            batched.update_batch(items[2:])
            scalar.update(b"tail")
            batched.update(b"tail")
            np.testing.assert_array_equal(
                scalar.digest(), batched.digest(), err_msg=f"num_perm={num_perm}"
            )

    def test_non_default_seed_lanes_match_scalar_and_oracle(self):
        """Scalar/batch lanes keep seed-drawn bits at non-default seeds.

        Every other lane test constructs ``MinHash`` at the default
        seed 1 (``MINHASH_SEED`` in production), where the permutation
        tables are also pinned against datasketch.  The lane arithmetic
        ``(hv * a + b) % p & max_hash`` is seed-independent, but the
        ``a``/``b`` lanes it multiplies are drawn per seed: a batch
        path that cached the seed-1 table, or drew ``a``/``b`` in the
        wrong order, would still pass every seed-1 comparison while
        corrupting fingerprints for any other seed.  Pin scalar vs
        batch vs the datasketch oracle lane-for-lane at seeds 0, 2
        and 7, including a mixed-fold ordering, so the drawn table
        itself is contractually exact, not only the arithmetic on
        the seed-1 table.
        """
        from datasketch import MinHash as DSMinHash

        rng = random.Random(20261211)
        items = [rng.randbytes(rng.randint(0, 40)) for _ in range(6)]
        items.extend([b"", b"\xff" * 32, items[0]])
        judged = 0
        for seed in (0, 2, 7):
            for num_perm in (3, 128):
                judged += 1
                with self.subTest(seed=seed, num_perm=num_perm):
                    scalar = MinHash(num_perm=num_perm, seed=seed)
                    batched = MinHash(num_perm=num_perm, seed=seed)
                    oracle = DSMinHash(num_perm=num_perm, seed=seed, scheme=LEGACY_SCHEME)
                    # Mixed folds: scalar before, batch across, scalar after.
                    for item in items[:2]:
                        scalar.update(item)
                        oracle.update(item)
                    batched.update_batch(items[2:])
                    for item in items[2:]:
                        scalar.update(item)
                        oracle.update(item)
                    for item in items[:2]:
                        batched.update(item)
                    batched.update_batch(items[2:])
                    # ``scalar`` is unchanged between the two compares, so
                    # one digest serves both instead of copying it twice.
                    scalar_digest = scalar.digest()
                    np.testing.assert_array_equal(
                        scalar_digest, batched.digest(), err_msg=f"seed={seed} perm={num_perm}"
                    )
                    np.testing.assert_array_equal(
                        scalar_digest,
                        oracle.digest(),
                        err_msg=f"seed={seed} perm={num_perm} oracle",
                    )
                    # The drawn tables themselves must match, lane for lane:
                    # identical digests on this batch could hide a table
                    # whose undrawn lanes differ.
                    np.testing.assert_array_equal(scalar.permutations[0], oracle.permutations[0])
                    np.testing.assert_array_equal(scalar.permutations[1], oracle.permutations[1])
        self.assertEqual(judged, 6, f"judged {judged} seed/perm cases, want 6 (table truncated?)")

    def test_optimal_param_edges_match_datasketch(self):
        """Vectorized banding search keeps exact (b, r) at threshold edges.

        ``optimal_param`` evaluates the FP/FN integrals as NumPy lane
        arrays (``s_pos[:, None] ** rf``) and picks ``argmin`` over every
        candidate pair; production uses threshold 0.5 but callers pass the
        edges 0.0 / 1.0 and tiny permutation counts. At an edge one
        integrand's weights are all zero, so a lane reduction that
        reassociated or a candidate table built off-by-one would surface
        only there. Exact tuple equality against the scalar scipy oracle
        pins the chosen banding, not just a plausible one.
        """
        from datasketch.lsh import _optimal_param

        judged = 0
        for threshold in (0.0, 0.01, 0.99, 1.0):
            for num_perm in (1, 2, 3, 16, 127, 128, 256):
                judged += 1
                with self.subTest(threshold=threshold, num_perm=num_perm):
                    self.assertEqual(
                        optimal_param(threshold, num_perm, 0.5, 0.5),
                        _optimal_param(threshold, num_perm, 0.5, 0.5),
                    )
        self.assertEqual(judged, 28, f"judged {judged} edge cases, want 28 (table truncated?)")

    def test_update_batch_multipass_matches_scalar_update(self):
        """Batched folds spanning _BATCH_PASS passes equal repeated update.

        ``update_batch`` folds 4096 elements per pass and takes the
        per-position minimum across passes.  Counts straddling the pass
        boundary (4096/4097, and >2 passes) must match the scalar fold
        bit-for-bit; the existing 10-element test never crosses a pass.
        """
        from resembl.minhash import _BATCH_PASS

        judged = 0
        for count in (_BATCH_PASS - 1, _BATCH_PASS, _BATCH_PASS + 1, 2 * _BATCH_PASS + 3):
            judged += 1
            items = [f"tok{i}".encode() for i in range(count)]
            single = MinHash(num_perm=64)
            batched = MinHash(num_perm=64)
            for item in items:
                single.update(item)
            batched.update_batch(items)
            np.testing.assert_array_equal(
                single.digest(), batched.digest(), err_msg=f"count={count}"
            )
        self.assertEqual(judged, 4, f"judged {judged} pass counts, want 4 (table truncated?)")


class TestJaccardMatchesDatasketch(unittest.TestCase):
    """Jaccard values and rejection errors must match datasketch's method."""

    def test_jaccard_parity_on_shared_elements(self):
        from datasketch import MinHash as DSMinHash

        shared = [f"common_{i}".encode() for i in range(30)]
        extra = [f"x_{i}".encode() for i in range(10)]
        ours_a, ours_b = MinHash(128), MinHash(128)
        theirs_a, theirs_b = (
            DSMinHash(128, scheme=LEGACY_SCHEME),
            DSMinHash(128, scheme=LEGACY_SCHEME),
        )
        # Feed set A through batch updates and set B through per-item updates,
        # exercising both code paths against the oracle on identical inputs.
        ours_a.update_batch(shared)
        theirs_a.update_batch(shared)
        for item in shared + extra:
            ours_b.update(item)
            theirs_b.update(item)
        expected = theirs_b.jaccard(theirs_a)
        self.assertGreater(expected, 0.0)
        self.assertLess(expected, 1.0)
        # Bit-exact, not ``==``: the value is interior (asserted above),
        # so this pins the last bit of the shared-element count rather
        # than a float that merely rounds to the same neighbourhood --
        # the same discipline the packed-lane pins below apply.
        self.assertEqual(
            struct.pack(">d", ours_b.jaccard(ours_a)),
            struct.pack(">d", expected),
        )

    def test_object_jaccard_lanes_match_packed_scalar_bits(self):
        """Vector jaccard lanes keep packed scalar float bits, sign of zero included.

        ``MinHash.jaccard`` counts equal lanes with a vectorized
        reduction; ``minhash_jaccard`` counts them with a scalar sum.
        At non-dyadic widths (3, 7, 127) a lane form that divided or
        accumulated in float32, or summed ``count / num_perm`` floats,
        would reassociate to a different last bit -- the packed scalar
        path is the exact reference both production scorers must
        agree with bit-for-bit, including the zero-match case (+0.0,
        never -0.0) and the full-match case (1.0).
        """
        import struct

        from resembl.scoring import minhash_jaccard, minhash_pack

        def bits(value: float) -> bytes:
            return struct.pack(">d", value)

        rng = random.Random(20261211)
        judged = 0
        for num_perm in (3, 7, 127):
            judged += 1
            with self.subTest(num_perm=num_perm):
                ours_a = MinHash(hashvalues=[rng.randrange(1 << 32) for _ in range(num_perm)])
                ours_b = MinHash(hashvalues=[rng.randrange(1 << 32) for _ in range(num_perm)])
                overlap = max(1, num_perm // 3)
                ours_b.hashvalues[:overlap] = ours_a.hashvalues[:overlap]
                # One pack of each unchanged fingerprint serves all three
                # lane checks: ``jaccard``/``minhash_jaccard`` do not mutate
                # their inputs, so re-packing per check re-serialized the
                # same digest for no added coverage.
                packed_a = minhash_pack(ours_a)
                packed_b = minhash_pack(ours_b)
                self.assertEqual(
                    bits(ours_a.jaccard(ours_b)),
                    bits(minhash_jaccard(packed_a, packed_b)),
                )
                disjoint = MinHash(
                    hashvalues=[(int(v) + 1) % (1 << 32) for v in ours_a.digest().tolist()]
                )
                self.assertEqual(
                    bits(ours_a.jaccard(disjoint)),
                    bits(minhash_jaccard(packed_a, minhash_pack(disjoint))),
                )
                self.assertEqual(
                    bits(ours_a.jaccard(ours_a)),
                    bits(minhash_jaccard(packed_a, packed_a)),
                )
        self.assertEqual(judged, 3, f"judged {judged} num_perm values, want 3 (table truncated?)")

    def test_batch_jaccard_lanes_match_packed_scalar_bits(self):
        """NumPy batch lanes keep packed scalar float bits on tied lanes.

        ``minhash_jaccard_batch`` is the vectorized twin of the scalar
        packed ``minhash_jaccard``: it counts equal lanes for a whole
        ``(candidates, num_perm)`` array and divides in float64.  The
        scalar path is the exact reference (see the docstrings in
        ``resembl.scoring``: "bit-for-bit identical"), so every lane is
        compared as raw float64 bits (``struct.pack(">d")``, sign of
        zero included), never ``==``.  Lane values come from the small
        domain 0..3 so equal lanes tie often: uniform uint32 lanes
        almost never tie and every result would be the 1.0 self-match
        or 0.0, where a float32 or reassociated division hides.
        Widths 3, 7 and 127 are non-dyadic, so ``count / num_perm`` is
        not exactly representable and a cheaper lane form lands a last
        bit away; the float32 non-vacuity assert below proves at
        least one interior lane here would catch it.  Chunk sizes 1,
        2 (a short final batch over 7 candidates) and the default pin
        the tail: a spare lane stored, appended or read past the end
        fails the length or bits check.
        """
        import struct

        from resembl.scoring import MINHASH_MAGIC, minhash_jaccard, minhash_jaccard_batch

        def pack(values: list[int]) -> bytes:
            return (
                MINHASH_MAGIC
                + struct.pack(">I", len(values))
                + struct.pack(">" + "I" * len(values), *values)
            )

        def bits(values: list[float]) -> list[bytes]:
            return [struct.pack(">d", value) for value in values]

        rng = random.Random(20261211)
        judged = 0
        judged_chunks = 0
        for num_perm in (3, 7, 127):
            judged += 1
            with self.subTest(num_perm=num_perm):
                query_values = [rng.randrange(4) for _ in range(num_perm)]
                query = pack(query_values)
                candidates = [
                    query,
                    pack([0xFFFFFFFF] * num_perm),
                    *(pack([rng.randrange(4) for _ in range(num_perm)]) for _ in range(5)),
                ]
                expected = [minhash_jaccard(query, blob) for blob in candidates]
                # Non-vacuity: self-match, zero-match, and interior
                # lanes, at least one of which a float32 lane would
                # miss -- else bit parity above passes over no work.
                # Bit-exact endpoints: ``==`` cannot tell -0.0 from the
                # expected +0.0 zero-match lane, so a signed-zero scalar
                # would satisfy this non-vacuity pin while the bit parity
                # below still passed against a matching batch lane.
                self.assertEqual(bits([expected[0]]), bits([1.0]))
                self.assertEqual(bits([expected[1]]), bits([0.0]))
                # At least two distinct interior lanes, not merely one
                # interior lane: a batch lane that collapsed every
                # candidate to one interior constant (or a scalar path
                # returning a constant on tied lanes) would satisfy a
                # bare ``any`` while judging no per-candidate work.
                # Require interior lanes to vary, so a constant-folded
                # lane fails the non-vacuity guard instead of passing
                # as varied work. (Width 3 bounds distinct interiors to
                # two values -- 1/3 and 2/3 -- hence two, not three.)
                interior = [value for value in expected if 0.0 < value < 1.0]
                # The failure message is built eagerly, so count the
                # distinct interior lanes once instead of rebuilding the
                # set of them for the message as well as the comparison.
                interior_count = len(set(interior))
                self.assertGreaterEqual(
                    interior_count,
                    2,
                    f"only {interior_count} distinct interior lanes {interior}; "
                    "batch bit check would pass over a collapsed lane",
                )
                self.assertTrue(
                    any(float(np.float32(value)) != value for value in expected),
                    "no interior lane differs in float32; batch bit check would be vacuous",
                )
                expected_bits = bits(expected)
                for chunk_size in (1, 2, 50_000):
                    judged_chunks += 1
                    with self.subTest(num_perm=num_perm, chunk_size=chunk_size):
                        batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
                        self.assertEqual(len(batch), len(candidates))
                        self.assertEqual(bits(batch), expected_bits)
        self.assertEqual(judged, 3, f"judged {judged} num_perm values, want 3 (table truncated?)")
        self.assertEqual(
            judged_chunks, 9, f"judged {judged_chunks} chunk cases, want 9 (table truncated?)"
        )

    def test_plain_form_lanes_match_host_bits(self):
        """Forced-baseline NumPy lanes keep the host lanes' bits exactly.

        Dispatch is chosen once at import from ``NPY_ENABLE_CPU_FEATURES``;
        the bit-parity tests above run whatever level the host CPU
        selects, so a lane that reassociates only at the plain
        (baseline) level -- or only at the dispatched level -- passes
        here unseen. This runs the same lane workloads in a child that
        forces the plain form and compares every lane as float64 bits
        (sign of zero included) against the scalar packed reference
        computed in the child. The child prints its enable set so the
        comparison cannot pass over dispatch it failed to reduce: a
        machine with no wider form is judged only when the parent
        proves nothing wider was available to disable.
        """
        import os
        import subprocess
        import sys
        import textwrap

        child = textwrap.dedent("""
            import random
            import struct

            import numpy as np
            from numpy._core._multiarray_umath import __cpu_targets_info__

            from resembl.minhash import MinHash
            from resembl.scoring import (
                MINHASH_MAGIC,
                minhash_jaccard,
                minhash_jaccard_batch,
            )

            # The plain form is baseline dispatch on every loop this
            # workload drives; a wide ``current`` here means the force
            # did not take and the bits below would re-judge the wide
            # form. ``__cpu_features__`` still reports AVX2/AVX512F
            # under the force, so the per-loop current target is the
            # honest guard.
            reaching = sorted(
                {
                    target["current"]
                    for loop in ("add", "multiply", "equal")
                    for target in __cpu_targets_info__.get(loop, {}).values()
                    if not target["current"].startswith("baseline(")
                }
            )
            print(",".join(reaching) or "-")

            def pack(values):
                return (
                    MINHASH_MAGIC
                    + struct.pack(">I", len(values))
                    + struct.pack(">" + "I" * len(values), *values)
                )

            def bits(values):
                return b"".join(struct.pack(">d", value) for value in values)

            rng = random.Random(20261211)
            judged = 0
            for num_perm in (3, 7, 127, 128):
                query = pack([rng.randrange(4) for _ in range(num_perm)])
                candidates = [
                    query,
                    pack([0xFFFFFFFF] * num_perm),
                    *(pack([rng.randrange(4) for _ in range(num_perm)]) for _ in range(5)),
                ] + [pack([rng.randrange(4) for _ in range(num_perm)]) for _ in range(3)]
                expected = [minhash_jaccard(query, blob) for blob in candidates]
                for chunk_size in (1, 2, 50_000):
                    batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
                    assert len(batch) == len(candidates), (num_perm, chunk_size)
                    assert bits(batch) == bits(expected), (num_perm, chunk_size, batch, expected)
                    judged += 1
                items = [rng.randbytes(rng.randint(0, 40)) for _ in range(5)] + [
                    b"",
                    b"\\xff" * 32,
                ]
                sequential = MinHash(num_perm=num_perm)
                batched = MinHash(num_perm=num_perm)
                for item in items[:2]:
                    sequential.update(item)
                batched.update_batch(items[2:])
                for item in items[:2]:
                    batched.update(item)
                for item in items[2:]:
                    sequential.update(item)
                batched.update_batch(items[2:])
                sequential.update(b"tail")
                batched.update(b"tail")
                assert (sequential.digest() == batched.digest()).all(), num_perm
                judged += 1
            print(f"judged={judged}")
            """)
        env = dict(os.environ)
        env["NPY_ENABLE_CPU_FEATURES"] = "X86_V2"
        proc = subprocess.run(
            [sys.executable, "-c", child],
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"plain-form child failed:\n{proc.stderr}")
        lines = proc.stdout.splitlines()
        self.assertGreaterEqual(
            len(lines), 2, f"plain-form child output truncated: {proc.stdout!r}"
        )
        reaching = [name for name in lines[0].split(",") if name not in ("", "-")]
        self.assertEqual(
            reaching,
            [],
            f"plain-form child still dispatched {reaching}; "
            "bit comparison would judge the wide form twice",
        )
        self.assertEqual(
            lines[-1],
            "judged=16",
            f"plain-form child judged {lines[-1]!r}, want 16 (table truncated?)",
        )

    def test_mismatch_errors_match_datasketch_messages(self):
        from datasketch import MinHash as DSMinHash

        with self.assertRaisesRegex(ValueError, "different numbers of permutation"):
            MinHash(64).jaccard(MinHash(128))
        with self.assertRaisesRegex(ValueError, "different seeds"):
            MinHash(seed=1).jaccard(MinHash(seed=2))
        # The messages must stay identical to datasketch's own rejections.
        with self.assertRaisesRegex(ValueError, "different numbers of permutation"):
            DSMinHash(64).jaccard(DSMinHash(128))
        with self.assertRaisesRegex(ValueError, "different seeds"):
            DSMinHash(seed=1).jaccard(DSMinHash(seed=2))

    def test_score_payload_interior_lanes_match_scalar_bits(self) -> None:
        """``/score`` interior lanes equal scalar ``score_hybrid`` bits.

        The production ``/score`` loop inlines the weighted sum, so an
        interior regrouping (``jaccard * (100 * w)`` for
        ``100 * w * jaccard``) would ship scores a few ulps off
        ``snippet_compare``'s for the same pair and weight.  The
        perfect-match corner cannot catch it -- the endpoint snap
        hides the lane arithmetic -- so drive the real payload entry
        point over interior candidates (``0 < jaccard < 1``, lev
        strictly inside ``(0, 100)``) at a pinned weight where the
        regrouped form is asserted to differ from scalar
        ``score_hybrid`` on this fixture (non-vacuity), and compare
        every lane as raw float64 bits.  A blank candidate and the
        floor cut ride along so the verdict lanes beside the
        interior lanes stay pinned too.
        """
        import struct

        from rapidfuzz import fuzz

        from resembl.config import ResemblConfig
        from resembl.scoring import (
            code_create_minhash,
            minhash_jaccard,
            minhash_pack,
            score_hybrid,
        )
        from resembl.server import _score_payload

        def bits(values: list[float]) -> list[bytes]:
            return [struct.pack(">d", value) for value in values]

        rng = random.Random(11)
        base_ops = [
            "mov",
            "add",
            "sub",
            "push",
            "pop",
            "xor",
            "and",
            "or",
            "inc",
            "dec",
            "cmp",
            "lea",
            "call",
            "jmp",
        ]  # fmt: off
        texts: list[str] = []
        for _ in range(30):
            lines = [
                f"{rng.choice(base_ops)} r{rng.randrange(8)}, r{rng.randrange(8)}"
                for _ in range(rng.randrange(30, 90))
            ]
            lines.append("ret")
            texts.append("\n".join(lines) + "\n")
        source = texts[0]
        # Pinned from a seeded search: at this weight the regrouped
        # product differs from scalar score_hybrid on the first
        # interior candidate, so the bit compare cannot pass over
        # that fault.
        weight = 0.20007544457494542
        config = ResemblConfig()
        query_packed = minhash_pack(
            code_create_minhash(
                source, True, ngram_size=config.ngram_size, num_perm=config.num_permutations
            )
        )

        def packed(text: str) -> bytes:
            return minhash_pack(
                code_create_minhash(
                    text, True, ngram_size=config.ngram_size, num_perm=config.num_permutations
                )
            )

        # Cache each text's packed fingerprint as it is first built:
        # the interior scan packs every candidate, and the expected-lane
        # loop below re-packs the kept interior candidates (and the
        # source, already packed as the query) -- ``code_create_minhash``
        # re-lexes and re-hashes the text on every call, so reusing the
        # scanned bytes cuts that duplicate lex+hash per kept candidate
        # with byte-identical results.
        packed_by_text: dict[str, bytes] = {source: query_packed}
        interior: list[str] = []
        for text in texts[1:]:
            blob = packed(text)
            packed_by_text[text] = blob
            jaccard = minhash_jaccard(query_packed, blob)
            if 0.0 < jaccard < 1.0:
                interior.append(text)
        self.assertTrue(
            interior, "no interior-jaccard candidate; /score bit check would be vacuous"
        )
        candidates = [*interior[:3], source, "   "]
        expected: list[float | None] = []
        regrouped_differs = False
        for text in candidates:
            if not text.strip():
                expected.append(0.0)
                continue
            jaccard = minhash_jaccard(query_packed, packed_by_text[text])
            levenshtein = float(fuzz.ratio(source, text))
            expected.append(score_hybrid(jaccard, levenshtein, weight))
            regrouped = min(
                100.0,
                max(0.0, (jaccard * (100 * weight)) + (levenshtein * (1 - weight))),
            )
            want_lane = expected[-1]
            assert want_lane is not None
            if bits([regrouped]) != bits([want_lane]):
                regrouped_differs = True
        self.assertTrue(
            regrouped_differs,
            "regrouped /score sum already matches scalar bits on this fixture; "
            "interior bit check would be vacuous",
        )
        self.assertTrue(
            any(value is not None and 0.0 < value < 100.0 for value in expected),
            "no interior expected lane; /score bit check would be vacuous",
        )
        payload = _score_payload(
            {"source": source, "candidates": candidates, "jaccard_weight": weight},
            config,
        )
        scores = payload["scores"]
        self.assertEqual(len(scores), len(expected), f"/score lanes dropped: {scores!r}")
        for index, (got, want) in enumerate(zip(scores, expected, strict=True)):
            with self.subTest(index=index):
                assert got is not None and want is not None
                self.assertEqual(
                    bits([got]),
                    bits([want]),
                    f"/score lane {index}: interior bits diverged from scalar "
                    f"score_hybrid (got {got!r}, want {want!r}, weight {weight!r})",
                )
        # Floor cut: a positive floor nulls the lanes below it and
        # leaves the perfect-match lane exact beside them.
        floored = _score_payload(
            {
                "source": source,
                "candidates": candidates,
                "jaccard_weight": weight,
                "jaccard_floor": 0.999,
            },
            config,
        )
        # Bit-exact: ``== 100.0`` also passes 100.00000000000001's
        # neighbour only if equal, but cannot distinguish +100.0 from a
        # lane that merely compares equal after JSON round-trip; the
        # perfect-match snap promises exactly the float64 100.0.
        self.assertEqual(bits([floored["scores"][-2]]), bits([100.0]))
        self.assertIsNone(floored["scores"][-1])


class TestConstructorFromHashvalues(unittest.TestCase):
    """Deserialization path must behave like datasketch's hashvalues ctor."""

    def test_roundtrip_parity(self):
        from datasketch import MinHash as DSMinHash

        source = MinHash(128)
        oracle_source = DSMinHash(128, scheme=LEGACY_SCHEME)
        items = [f"v{i}".encode() for i in range(20)]
        source.update_batch(items)
        oracle_source.update_batch(items)
        values = [int(v) for v in source.digest()]
        ours = MinHash(hashvalues=values)
        theirs = DSMinHash(num_perm=len(values), hashvalues=values, scheme=LEGACY_SCHEME)
        np.testing.assert_array_equal(ours.digest(), theirs.digest())
        # Bit-exact self-jaccard (1.0): ``==`` passes any lane that
        # compares equal, bits pin the endpoint itself, as in the
        # packed-lane checks above.
        self.assertEqual(
            struct.pack(">d", ours.jaccard(source)),
            struct.pack(">d", theirs.jaccard(oracle_source)),
        )

    def test_rejects_oversized_num_perm_like_datasketch(self):
        from datasketch import MinHash as DSMinHash

        with self.assertRaises(ValueError):
            DSMinHash(num_perm=(1 << 32) + 1)
        with self.assertRaises(ValueError):
            MinHash(num_perm=(1 << 32) + 1)
        # Exactly 2**32 also fails: uint32 packing caps the count at
        # 2**32 - 1, so it must be refused here, not at pack time.
        with self.assertRaises(ValueError):
            MinHash(num_perm=1 << 32)

    def test_rejects_degenerate_num_perm(self):
        """Zero/negative permutation counts are rejected, not ZeroDivision."""
        judged = 0
        for num_perm in (0, -1):
            judged += 1
            with self.assertRaises(ValueError):
                MinHash(num_perm=cast("Any", num_perm))
        self.assertEqual(judged, 2, f"judged {judged} num_perm values, want 2 (table truncated?)")
        with self.assertRaises(ValueError):
            MinHash(hashvalues=[])

    def test_rejects_out_of_range_hashvalues(self):
        """Values outside uint32 would silently truncate on pack."""
        bad = ([4294967296, 7], [-1, 7])
        judged = 0
        for values in bad:
            judged += 1
            with self.assertRaises(ValueError):
                MinHash(hashvalues=values)
        self.assertEqual(judged, 2, f"judged {judged} hashvalue lists, want 2 (table truncated?)")
        m = MinHash(hashvalues=[0, 4294967295])
        self.assertEqual([int(v) for v in m.digest()], [0, 4294967295])

    def test_rejects_non_integer_hashvalues(self):
        """Fractional floats truncated to ints, colliding distinct fingerprints.

        ``[0.5, 1.5]`` stored as ``[0, 1]`` and compared at Jaccard 1.0
        against ``[0.0, 1.0]``; integral floats and strings are not integers
        either, matching the constructor's other type checks.
        """
        judged = 0
        for values in ([0.5, 1.5], [1.0, 2.0], [True, 1], ["5", 6]):
            judged += 1
            with self.assertRaises(ValueError):
                MinHash(hashvalues=cast("Any", values))
        self.assertEqual(judged, 4, f"judged {judged} hashvalue lists, want 4 (table truncated?)")


class TestOptimalParamMatchesDatasketch(unittest.TestCase):
    """Banding search must pick datasketch's exact (b, r) parameters.

    Only the quadrature differs (Gauss-Legendre vs scipy.quad), and both are
    far more accurate than the gaps between distinct candidate pairs — the
    sweep below pins that across thresholds, permutation counts and weightings.
    """

    def test_grid_parity(self):
        from datasketch.lsh import _optimal_param

        judged = 0
        for threshold in (0.05, 0.25, 0.5, 0.65, 0.8, 0.95):
            for num_perm in (16, 64, 128):
                for w_fp, w_fn in ((0.5, 0.5), (0.2, 0.8)):
                    judged += 1
                    expected = _optimal_param(threshold, num_perm, w_fp, w_fn)
                    actual = optimal_param(threshold, num_perm, w_fp, w_fn)
                    self.assertEqual(
                        actual,
                        expected,
                        f"(b, r) diverged at threshold={threshold} num_perm={num_perm} "
                        f"weights=({w_fp}, {w_fn}): {actual} != {expected}",
                    )
        self.assertEqual(judged, 36, f"judged {judged} grid cases, want 36 (table truncated?)")

    def test_production_threshold_banding(self):
        """The default configuration keeps datasketch's (25, 5) banding."""
        from datasketch.lsh import _optimal_param

        self.assertEqual(optimal_param(0.5, 128, 0.5, 0.5), _optimal_param(0.5, 128, 0.5, 0.5))

    def test_matches_scalar_fsum_reference_and_keeps_first_on_ties(self):
        """Vector errors equal an exact scalar reference; near-ties keep order.

        ``optimal_param`` reduces each candidate's quadrature terms with
        ``math.fsum`` (the correctly rounded exact sum) rather than a
        BLAS matmul, whose reassociation is build-dependent.  Recompute
        every candidate error with a plain-Python ``math.fsum`` scalar
        loop — the reference the vector form must match — and require
        the same winner, first minimum in (b ascending, r ascending)
        order, across thresholds, permutation counts and weightings,
        including the documented banding flip at 0.1406/0.1406009 and
        the all-zero-errors tie (zero weights), which must keep the
        first candidate.
        """
        import math

        from resembl.minhash import _quad_nodes_weights

        nodes, weights = _quad_nodes_weights()
        node_list = nodes.tolist()
        weight_list = weights.tolist()

        def _weight_as_float(value, label):
            # Mirror production's boundary: a huge int weight (10**400)
            # overflows ``float()`` with ``OverflowError``, and NaN would
            # make ``max`` order-dependent (max(nan, 1) is nan, max(1, nan)
            # is 1) -- both are the ``ValueError`` refusals
            # ``optimal_param`` raises, so the reference must raise the
            # same instead of leaking a different exception or silently
            # normalizing by whichever operand happened to sort last.
            try:
                converted = float(value)
            except OverflowError as exc:
                raise ValueError(
                    f"{label} must be a finite non-negative number, got {value!r}"
                ) from exc
            if not math.isfinite(converted) or converted < 0.0:
                raise ValueError(f"{label} must be a finite non-negative number, got {value!r}")
            return converted

        def scalar_best(threshold, num_perm, w_fp, w_fn):
            # Hoisted verbatim (same float ops, same order): s_pos/s_neg depend
            # only on the node, the per-node weights only on threshold/node,
            # and (1 - s**r) only on r/node. Recomputing them per (b, r)
            # candidate was the loop's invariant work.
            # Mirror production's weight normalization (``optimal_param``
            # divides both weights by their max before scaling the sums):
            # with raw subnormal weights every ``fsum * weight`` underflows
            # to 0.0, so this reference would tie-break to (1, 1) where
            # production correctly bands by ratio -- e.g. (5e-324, 5e-324)
            # bands (25, 5) and (0.0, 5e-324) bands (54, 1) at (0.5, 128).
            w_fp = _weight_as_float(w_fp, "false_positive_weight")
            w_fn = _weight_as_float(w_fn, "false_negative_weight")
            weight_scale = max(w_fp, w_fn)
            if weight_scale > 0.0:
                w_fp = w_fp / weight_scale
                w_fn = w_fn / weight_scale
            else:
                w_fp = 0.0
                w_fn = 0.0
            half_fp = threshold / 2.0
            half_fn = (1.0 - threshold) / 2.0
            s_pos_list = [threshold * (node + 1.0) / 2.0 for node in node_list]
            s_neg_list = [threshold + (1.0 - threshold) * (node + 1.0) / 2.0 for node in node_list]
            fp_factor = [weight * half_fp for weight in weight_list]
            fn_factor = [weight * half_fn for weight in weight_list]
            inners = {
                r: (
                    [1.0 - s_pos**r for s_pos in s_pos_list],
                    [1.0 - s_neg**r for s_neg in s_neg_list],
                )
                for r in range(1, num_perm + 1)
            }
            best_pair = None
            best_err = None
            for b in range(1, num_perm + 1):
                for r in range(1, num_perm // b + 1):
                    fp_inner, fn_inner = inners[r]
                    fp_terms = [
                        fp_factor[i] * (1.0 - fp_inner[i] ** b) for i in range(len(node_list))
                    ]
                    # Verbatim production form ``1-(1-(1-s^r)^b)``, NOT the
                    # algebraically equal ``(1-s^r)^b``: the double negation
                    # cancels catastrophically when ``(1-s^r)^b`` is tiny
                    # (e.g. s=0.5,r=1,b=54: ``1-2**-54`` rounds to 1.0, so
                    # the miss term is 0.0 while the direct form keeps
                    # 5.6e-17), and both production and the datasketch
                    # oracle integrate that exact integrand.  A direct-form
                    # reference therefore picks a different winner in the
                    # FN-only regime -- (0.5, 128, 0.0, 1.0) bands (128, 1)
                    # directly but (54, 1) in production/oracle -- so this
                    # reference must reproduce the cancellation bit-for-bit;
                    # mathematical accuracy here would invert the parity
                    # contract the vendored module is pinned to.
                    fn_terms = [
                        fn_factor[i] * (1.0 - (1.0 - fn_inner[i] ** b))
                        for i in range(len(node_list))
                    ]
                    err = math.fsum(fp_terms) * w_fp + math.fsum(fn_terms) * w_fn
                    if best_err is None or err < best_err:
                        best_err = err
                        best_pair = (b, r)
            return best_pair

        cases = [
            (0.5, 128, 0.5, 0.5),
            (0.1406, 128, 0.5, 0.5),
            (0.1406009, 128, 0.5, 0.5),
            (0.05, 64, 0.2, 0.8),
            (0.37, 32, 0.9, 0.1),
            (0.8, 16, 1.0, 0.0),
            (0.5, 128, 0.0, 0.0),
            # FN-only: the regime where the direct-form miss term above
            # diverges (see its comment); (0.5, 128) bands (54, 1) in
            # production and the datasketch oracle, (128, 1) directly.
            (0.5, 128, 0.0, 1.0),
            (0.95, 128, 0.0, 1.0),
            # Subnormal weights: the raw-weight reference underflows to
            # (1, 1); the normalized reference must name production's
            # ratio winner instead (see scalar_best).
            (0.5, 128, 5e-324, 5e-324),
            (0.5, 128, 0.0, 5e-324),
        ]
        judged = 0
        for threshold, num_perm, w_fp, w_fn in cases:
            judged += 1
            with self.subTest(threshold=threshold, num_perm=num_perm, w_fp=w_fp, w_fn=w_fn):
                self.assertEqual(
                    optimal_param(threshold, num_perm, w_fp, w_fn),
                    scalar_best(threshold, num_perm, w_fp, w_fn),
                )
        self.assertEqual(
            judged, 11, f"judged {judged} scalar-reference cases, want 11 (table truncated?)"
        )
        # The reference shares production's float() boundary: a huge-int
        # or NaN weight raises the same ValueError there instead of an
        # OverflowError from ``float(10**400)`` or an order-dependent
        # ``max(nan, ...)`` normalization.
        for bad_fp, bad_fn in (
            (10**400, 0.5),
            (0.5, 10**400),
            (float("nan"), 0.5),
            (0.5, float("nan")),
        ):
            with self.subTest(bad_fp=bad_fp, bad_fn=bad_fn), self.assertRaises(ValueError):
                scalar_best(0.5, 128, bad_fp, bad_fn)
        # The documented near-tie flip itself: thresholds 9e-7 apart band
        # differently, and each side must keep its own winner.
        self.assertEqual(optimal_param(0.1406, 128, 0.5, 0.5), (59, 2))
        self.assertEqual(optimal_param(0.1406009, 128, 0.5, 0.5), (58, 2))
        # Exact tie (both weights zero): the first candidate wins.
        self.assertEqual(optimal_param(0.5, 128, 0.0, 0.0), (1, 1))
        # FN-only winner is the cancellation plateau's first candidate,
        # matching the datasketch oracle's integrand exactly.
        from datasketch.lsh import _optimal_param

        self.assertEqual(optimal_param(0.5, 128, 0.0, 1.0), (54, 1))
        self.assertEqual(_optimal_param(0.5, 128, 0.0, 1.0), (54, 1))

    def test_optimal_param_subnormal_weights_keep_ratio_winner(self):
        """Subnormal weights band by ratio, not by underflow to (1, 1).

        ``optimal_param`` normalizes both weights by their maximum
        before scaling the vector ``fsum`` lanes (see ``weight_scale``
        in ``resembl.minhash``): ``fsum * 5e-324`` underflows the
        smaller candidate errors to 0.0, so without the normalization
        every candidate ties at 0.0 and the first-minimum rule returns
        ``(1, 1)`` for any subnormal-weighted search.  The winner
        depends only on the weight ratio, so a subnormal pair must
        band exactly as the same-ratio normal pair does -- equal
        subnormals as equal 1.0s, a lone subnormal as the FP-only /
        FN-only search, and a 1:2 subnormal ratio as ``(1.0, 2.0)``.
        The datasketch oracle has no such guard (it returns ``(1, 1)``
        here), so the reference is the normal-ratio winner itself,
        asserted non-vacuously below: each subnormal winner differs
        from the underflow tie ``(1, 1)`` it must not collapse to.
        """
        subnormal = 5e-324  # smallest positive subnormal float64
        cases = [
            # (subnormal args), (same-ratio normal args), want
            ((0.5, 128, subnormal, subnormal), (0.5, 128, 1.0, 1.0), (25, 5)),
            ((0.5, 128, subnormal, 0.0), (0.5, 128, 1.0, 0.0), (1, 54)),
            ((0.5, 128, 0.0, subnormal), (0.5, 128, 0.0, 1.0), (54, 1)),
            ((0.5, 128, 1e-320, 2e-320), (0.5, 128, 1.0, 2.0), (25, 5)),
            ((0.5, 128, 2e-320, 1e-320), (0.5, 128, 2.0, 1.0), (21, 6)),
            # Subnormal beside a normal weight: ratio ~0, so the
            # single-sided winner still holds.
            ((0.5, 128, subnormal, 1.0), (0.5, 128, 0.0, 1.0), (54, 1)),
            ((0.5, 128, 1.0, subnormal), (0.5, 128, 1.0, 0.0), (1, 54)),
            # Threshold edges under subnormal weights: only threshold
            # 0 (FN integral alone) and 1 (FP alone) leave a winner.
            ((0.0, 128, subnormal, subnormal), (0.0, 128, 1.0, 1.0), (128, 1)),
            ((1.0, 128, subnormal, 0.0), (1.0, 128, 1.0, 0.0), (1, 128)),
        ]
        judged = 0
        for sub_args, normal_args, want in cases:
            judged += 1
            with self.subTest(sub_args=sub_args):
                # Non-vacuity: the winner is not the underflow tie and
                # the normal-ratio search really bands there, or the
                # subnormal pin passes over a collapsed lane.
                self.assertNotEqual(want, (1, 1))
                self.assertEqual(optimal_param(*normal_args), want)
                self.assertEqual(optimal_param(*sub_args), want)
        self.assertEqual(judged, 9, f"judged {judged} subnormal cases, want 9")

    def test_rejects_non_finite_and_out_of_range_inputs(self):
        """NaN/inf thresholds or weights raise instead of returning (1, 1)."""
        judged = 0
        for threshold in (float("nan"), float("inf"), -0.1, 1.1):
            judged += 1
            with self.assertRaises(ValueError):
                optimal_param(threshold, 128, 0.5, 0.5)
        for weight in (float("nan"), float("inf"), -0.5):
            judged += 1
            with self.assertRaises(ValueError):
                optimal_param(0.5, 128, weight, 0.5)
            with self.assertRaises(ValueError):
                optimal_param(0.5, 128, 0.5, weight)
        judged += 1
        with self.assertRaises(ValueError):
            optimal_param(0.5, 0, 0.5, 0.5)
        self.assertEqual(judged, 8, f"judged {judged} invalid cases, want 8 (table truncated?)")

    def test_rejects_bool_non_number_and_huge_int_inputs(self):
        """Bool/non-number/huge-int inputs raise ValueError, not silent 1.0/1.

        ``True`` as threshold otherwise searched as 1.0 (banding ``(1, 128)``),
        ``True`` as num_perm/weight as 1, and a huge int leaked
        ``OverflowError`` from ``math.isfinite`` where callers probing with
        ``except ValueError`` expected the documented refusal.
        """
        judged = 0
        for args in (
            (True, 128, 0.5, 0.5),
            (0.5, True, 0.5, 0.5),
            (0.5, 128, True, 0.5),
            (0.5, 128, 0.5, True),
            ("0.5", 128, 0.5, 0.5),
            (0.5, 128.0, 0.5, 0.5),
            (10**400, 128, 0.5, 0.5),
            (0.5, 128, 10**400, 0.5),
            (0.5, 128, 0.5, 10**400),
        ):
            judged += 1
            with self.subTest(args=args), self.assertRaises(ValueError):
                cast("Any", optimal_param)(*args)
        self.assertEqual(judged, 9, f"judged {judged} invalid cases, want 9 (table truncated?)")

    def test_rejects_num_perm_above_product_cap(self):
        """A permutation count above ``scoring.MAX_NUM_PERM`` is refused.

        The candidate arrays grow with O(num_perm**2) splits, so an
        uncapped count (10**9) allocated effectively unbounded memory and
        was OOM-killed before the 4096 cap every other entry point
        enforces (config, CLI, server, ``minhash_pack``) could run.
        """
        judged = 0
        for num_perm in (4097, 10**9):
            judged += 1
            with self.subTest(num_perm=num_perm), self.assertRaises(ValueError):
                optimal_param(0.5, num_perm, 0.5, 0.5)
        self.assertEqual(judged, 2, f"judged {judged} num_perm values, want 2 (table truncated?)")

    def test_rejects_non_integer_num_perm(self):
        """A bool/float/str permutation count is rejected, not truncated to 1."""
        judged = 0
        for num_perm in (True, 128.0, "128"):
            judged += 1
            with self.subTest(num_perm=num_perm), self.assertRaises(ValueError):
                MinHash(num_perm=cast("Any", num_perm))
        self.assertEqual(judged, 3, f"judged {judged} num_perm values, want 3 (table truncated?)")


# pylint: disable=protected-access  # state-restore tests pin the private lock identity
class TestMinHashStateRestore(unittest.TestCase):
    """Pickle/deepcopy restore must rebuild a usable, independent lock.

    ``MinHash`` carries a ``threading.Lock`` for its fold; locks are
    unpicklable and uncopyable, so ``__getstate__``/``__setstate__`` and
    ``__deepcopy__`` exist to rebuild one.  Nothing else exercised them:
    a restore that kept the pickled lock reference, shared ``hashvalues``
    between clone and original, or replaced a live instance's lock
    (splitting exclusion in two, per the ``__setstate__`` docstring)
    would pass every digest test above while corrupting concurrent
    folds or aliasing two fingerprints.
    """

    def _seeded(self) -> MinHash:
        """A fingerprint folded over two items, digest pinned by caller."""
        m = MinHash(num_perm=128, seed=3)
        m.update(b"alpha")
        m.update_batch([b"beta", b"gamma"])
        return m

    def test_pickle_roundtrip_restores_digest_and_fresh_lock(self) -> None:
        """A restored instance folds identically and owns its own lock."""
        import pickle

        original = self._seeded()
        before = original.digest().copy()
        restored = pickle.loads(pickle.dumps(original))  # noqa: S301
        np.testing.assert_array_equal(restored.digest(), before)
        self.assertIsNot(restored._lock, original._lock)
        # The restored instance is independently foldable: the same next
        # item lands it on the same digest as folding the original.
        restored.update(b"delta")
        original.update(b"delta")
        np.testing.assert_array_equal(restored.digest(), original.digest())

    def test_deepcopy_is_independent_of_original(self) -> None:
        """A deep copy shares neither lock nor lanes with its source."""
        import copy

        original = self._seeded()
        before = original.digest().copy()
        clone = copy.deepcopy(original)
        np.testing.assert_array_equal(clone.digest(), before)
        self.assertIsNot(clone._lock, original._lock)
        self.assertIsNot(clone.hashvalues, original.hashvalues)
        clone.update(b"delta")
        # Folding the clone must not move the original's digest.
        np.testing.assert_array_equal(original.digest(), before)

    def test_setstate_into_live_instance_retains_its_lock(self) -> None:
        """Restoring into a live instance keeps the existing lock object.

        Replacing it would split exclusion: a thread holding the old lock
        and one taking the new lock would fold concurrently against one
        ``hashvalues`` snapshot and the last rebind would discard lanes.
        """
        original = self._seeded()
        before = original.digest().copy()
        lock = original._lock
        original.__setstate__(original.__getstate__())
        self.assertIs(original._lock, lock)
        np.testing.assert_array_equal(original.digest(), before)

    def test_setstate_drops_legacy_lock_spellings(self) -> None:
        """A legacy state carrying ``_permutations_lock`` restores lock-free state."""
        original = self._seeded()
        before = original.digest().copy()
        state = dict(original.__getstate__())
        state["_permutations_lock"] = object()
        restored = MinHash.__new__(MinHash)
        restored.__setstate__(state)
        np.testing.assert_array_equal(restored.digest(), before)
        self.assertFalse(hasattr(restored, "_permutations_lock"))
        # A fresh lock exists, so the restored instance can fold.
        restored.update(b"delta")
        self.assertTrue(hasattr(restored, "_lock"))


if __name__ == "__main__":
    unittest.main()
