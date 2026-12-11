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
contract forbids.  Digest lanes are compared element-wise as integers,
not through a reducing checksum that could hide differing lanes.
"""

import os
import struct
import unittest

from resembl.core import code_create_minhash, code_tokenize
from resembl.minhash import MinHash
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

        Candidates span the whole corpus in stride order (every ninth
        file), plus the edge lanes synthetic blobs rarely produce:
        the query against itself (1.0), an empty code (all-max
        sentinel lanes), and a duplicate of the query.  Chunk sizes
        1, 2, 3 and the default each leave a short final batch, so a
        spare lane stored, appended or read past the end fails here.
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
        zero-match pair a signed zero could hide in.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        picked = files[::61]
        objects = [code_create_minhash(_read(name)) for name in picked]
        blobs = [minhash_pack(obj) for obj in objects]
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
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        for name in (files[0], files[len(files) // 2], files[-1]):
            with self.subTest(file=name):
                tokens = code_tokenize(_read(name))
                self.assertTrue(tokens, f"{name} tokenized to nothing; lane check would be vacuous")
                scalar = MinHash(num_perm=128)
                for token in tokens:
                    scalar.update(token.encode("utf-8"))
                batched = MinHash(num_perm=128)
                batched.update_batch(token.encode("utf-8") for token in tokens)
                self.assertEqual(scalar.digest().tolist(), batched.digest().tolist())


if __name__ == "__main__":
    unittest.main()
