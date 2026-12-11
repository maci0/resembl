"""Vector-lane parity on the committed corpus (pins the exact contract).

``resembl`` ships two lane forms whose outputs are contractually exact:
the NumPy-vectorized batch Jaccard (``minhash_jaccard_batch``) and the
object Jaccard (``MinHash.jaccard``) must agree bit-for-bit with the
scalar packed path (``minhash_jaccard``), and ``MinHash.update_batch``
must fold lanes identically to repeated scalar ``update``.  The
synthetic tests pin those equalities on generated blobs; this file pins
them on the real ``.asm`` corpus in this directory, so a lane-order or
reduction change that only surfaces on real token streams (rare
instructions, duplicated code, empty-token files) fails here.

Float lanes are compared as raw float64 bits (``struct.pack(">d", ...)``),
not ``==``: ``0.0 == -0.0`` hides a signed-zero lane, which the exact
contract forbids.  (A Jaccard count over positive ``num_perm`` cannot
produce ``-0.0`` today, so the bit compare pins exactness rather than
catching a sign flip; the non-vacuity asserts below are what stop a
collapsed corpus from passing on identical sentinel blobs.)  Digest
lanes are compared element-wise as integers, not through a reducing
checksum that could hide differing lanes.
"""

import os
import struct
import unittest

from resembl.core import code_create_minhash, code_tokenize
from resembl.minhash import _BATCH_PASS, MinHash
from resembl.models import minhash_jaccard, minhash_jaccard_batch, minhash_pack

_TEST_DATA = os.path.dirname(__file__)


def _corpus_files() -> list[str]:
    """The committed ``.asm`` corpus in this directory, sorted."""
    return sorted(name for name in os.listdir(_TEST_DATA) if name.endswith(".asm"))


def _read(name: str) -> str:
    """Read one corpus file as the import path does."""
    with open(os.path.join(_TEST_DATA, name), encoding="utf-8") as handle:
        return handle.read()


def _float_bits(values: list[float]) -> list[bytes]:
    """Raw big-endian float64 bits per lane, sign of zero included."""
    return [struct.pack(">d", value) for value in values]


class TestVectorLaneParityOnCorpus(unittest.TestCase):
    """Batch/object lanes equal scalar bits on real corpus fingerprints."""

    def test_batch_jaccard_matches_scalar_bits_across_chunks(self):
        """Vectorized batch count/divide equals scalar per blob, bit for bit.

        Candidates span the corpus in stride order (every ninth
        file), plus the edge lanes synthetic blobs rarely produce:
        the query against itself (1.0), an empty code (all-max
        sentinel lanes), and a duplicate of the query.  Chunk sizes
        1, 2, 3 and the default sweep the batching; a chunk size that
        does not divide the candidate count leaves a short final
        batch, so a spare lane stored, appended or read past the end
        fails here when that case arises.

        Non-vacuity: parity alone passes trivially if every picked
        file tokenized empty (all blobs become the same sentinel and
        every lane reads 1.0) or collapsed to one fingerprint.  The
        asserts below require distinct picked blobs and interior,
        zero and edge expected values, so a degenerate corpus fails
        instead of reporting parity over no work.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        picked = files[::9]
        blobs = [minhash_pack(code_create_minhash(_read(name))) for name in picked]
        query = blobs[0]
        # Edge lanes: self-match, empty-code sentinel, exact duplicate.
        candidates = [query, *blobs, minhash_pack(code_create_minhash("")), query]
        expected = [minhash_jaccard(query, blob) for blob in candidates]
        self.assertEqual(expected[0], 1.0)
        self.assertEqual(expected[-1], 1.0)
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; batch parity would be vacuous",
        )
        self.assertTrue(
            any(0.0 < value < 1.0 for value in expected),
            "no interior expected lane; batch parity would be vacuous",
        )
        self.assertTrue(
            any(value == 0.0 for value in expected),
            "no zero expected lane (incl. the empty-code sentinel candidate)",
        )
        self.assertEqual(expected[-2], 0.0, "query vs empty-code sentinel must score 0.0")
        for chunk_size in (1, 2, 3, 50_000):
            with self.subTest(chunk_size=chunk_size):
                batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
                self.assertEqual(len(batch), len(candidates))
                self.assertEqual(_float_bits(batch), _float_bits(expected))

    def test_object_jaccard_matches_scalar_bits_on_corpus(self):
        """``MinHash.jaccard`` (count_nonzero lane) equals the scalar ratio.

        The object form counts equal lanes via ``numpy.count_nonzero``
        and divides in float64; the scalar packed form counts via a
        Python sum and divides as ``int/int``.  Both must land on the
        same float64 bits for every corpus pair checked, including a
        zero-match pair.

        Non-vacuity: scalar self-pairs are collected first and must
        include an interior value and a zero, so a corpus collapsed
        to one fingerprint (every pair 1.0) fails instead of passing.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        picked = files[::61]
        objects = [code_create_minhash(_read(name)) for name in picked]
        blobs = [minhash_pack(obj) for obj in objects]
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; object parity would be vacuous",
        )
        scalar_values = [
            minhash_jaccard(blobs[i], blobs[j])
            for i in range(len(blobs))
            for j in range(len(blobs))
        ]
        self.assertTrue(
            any(0.0 < value < 1.0 for value in scalar_values),
            "no interior scalar lane; object parity would be vacuous",
        )
        self.assertTrue(
            any(value == 0.0 for value in scalar_values),
            "no zero-match pair; the zero lane of object parity is untested",
        )
        for i, first in enumerate(objects):
            for j, second in enumerate(objects):
                with self.subTest(pair=(i, j)):
                    self.assertEqual(
                        struct.pack(">d", first.jaccard(second)),
                        struct.pack(">d", minhash_jaccard(blobs[i], blobs[j])),
                    )

    def test_update_batch_matches_scalar_update_on_corpus_tokens(self):
        """Batched folds over real tokens equal repeated scalar ``update``.

        ``update_batch`` builds the ``(elements, num_perm)`` uint64
        lane matrix and reduces per-lane minima; ``update`` folds one
        element at a time.  Equality is asserted per lane of the
        digest, not via Jaccard, so a transposed or off-by-one lane
        cannot hide behind a forgiving fraction.

        The first/middle/last files tokenize to only a few dozen
        tokens, inside one ``_BATCH_PASS`` pass, so a per-pass fault
        (e.g. resetting the digest between passes) would be invisible
        here.  The largest corpus file by character count is folded
        as well, and its token count must exceed one pass, so the
        multi-pass accumulation on a real token stream is pinned
        here too (the synthetic multi-pass counts live in
        ``tests/test_minhash_equivalence.py``).
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        largest = max(files, key=lambda name: os.path.getsize(os.path.join(_TEST_DATA, name)))
        for name in (files[0], files[len(files) // 2], files[-1], largest):
            with self.subTest(file=name):
                tokens = code_tokenize(_read(name))
                self.assertTrue(tokens, f"{name} tokenized to nothing; lane check would be vacuous")
                if name == largest:
                    self.assertGreater(
                        len(tokens),
                        _BATCH_PASS,
                        f"{name} has {len(tokens)} tokens, inside one "
                        f"_BATCH_PASS ({_BATCH_PASS}); the multi-pass fold is untested",
                    )
                scalar = MinHash(num_perm=128)
                for token in tokens:
                    scalar.update(token.encode("utf-8"))
                batched = MinHash(num_perm=128)
                batched.update_batch(token.encode("utf-8") for token in tokens)
                self.assertEqual(scalar.digest().tolist(), batched.digest().tolist())


if __name__ == "__main__":
    unittest.main()
