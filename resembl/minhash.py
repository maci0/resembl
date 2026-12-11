"""A minimal, bit-compatible MinHash implementation and LSH banding search.

This module vendors the two pieces of ``datasketch`` that resembl actually
uses — :class:`MinHash` and the ``_optimal_param`` banding search — so the
runtime dependency tree no longer pulls in ``datasketch`` and, through it,
``scipy`` (~60 MB installed) for a single data structure and one numerical
integral.  It also removes the coupling to ``datasketch.lsh._optimal_param``,
a private API.

The upstream pieces are MIT-licensed (Copyright (c) 2015 ekzhu); MIT is
compatible with this project's GPL-3.0-only grant, and NOTICE reproduces the
required notice so it travels with every copy.

The behavior is pinned by the test suite
(``tests/test_minhash_equivalence.py``), which cross-checks fingerprints,
Jaccard values and banding parameters against datasketch's ``legacy`` scheme
(the 1.x family, still selectable in datasketch 2.x):

- Permutations come from ``numpy.random.RandomState(seed)`` draws in the
  same order as datasketch's ``_init_permutations``.  The legacy MT19937
  stream is stable across numpy releases by numpy's compatibility policy.
- Hash values are 32-bit SHA1 prefixes (little-endian first word).
- The permutation arithmetic ``(a * h + b) % p & max_hash`` uses uint64
  wraparound in exactly datasketch's operation order, so produced
  fingerprints are byte-for-byte identical to datasketch's.
- :meth:`MinHash.jaccard` counts equal positions over ``num_perm``, like
  ``datasketch.MinHash.jaccard``.
- :func:`optimal_param` minimizes the same weighted false-positive/false-
  negative error as datasketch's ``_optimal_param``; the integrals are
  evaluated with fixed-node Gauss-Legendre quadrature (numpy only) instead
  of ``scipy.integrate.quad``.  Both are accurate to well below the gaps
  between distinct ``(b, r)`` candidates, so the chosen parameters agree.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import threading
from collections.abc import Iterable

import numpy as np

_MERSENNE_PRIME = np.uint64((1 << 61) - 1)
_MAX_HASH = np.uint64((1 << 32) - 1)
_HASH_RANGE = 1 << 32

#: Elements :meth:`MinHash.update_batch` folds per pass: 4 MiB of uint64 per
#: temporary at 128 permutations, wide enough that numpy still runs long rows.
_BATCH_PASS = 4096


def sha1_hash32(data: bytes) -> int:
    """Return the first 4 bytes of SHA1(*data*) as a little-endian uint32."""
    # ``int.from_bytes`` reads the same little-endian uint32 as
    # ``struct.unpack("<I", ...)`` without a format-string parse per call,
    # on the per-shingle hash hot path (measured ~1.4x on real shingles;
    # the digest slice is still the only copy, both forms slice it).
    return int.from_bytes(hashlib.sha1(data, usedforsecurity=False).digest()[:4], "little")


def _is_uint32_hashvalue(value: object) -> bool:
    """Return whether *value* is an integer hash value in uint32 range.

    Takes ``object`` so a fractional float, integral float, string or bool
    handed to the constructor is a checkable wrong type here, not a silent
    truncation in the ``uint64`` array built from it.
    """
    return bool(
        not isinstance(value, bool)
        and isinstance(value, (int, np.integer))
        and 0 <= int(value) <= int(_MAX_HASH)
    )


class MinHash:
    """MinHash fingerprint, compatible with ``datasketch.MinHash``.

    Only the surface resembl uses is implemented: construction from a
    permutation count or existing hash values, ``update`` / ``update_batch``,
    ``digest``, ``jaccard`` and ``__len__``.  Permutation arrays are generated
    lazily on first update so deserialized objects (which can only be read,
    never updated) skip the random-stream work entirely.  One instance may
    be shared across threads: folds, digest and jaccard are serialized by
    the instance lock (the hashing/vector work runs outside it).
    """

    def __init__(
        self,
        num_perm: int = 128,
        seed: int = 1,
        hashvalues: Iterable[int] | None = None,
    ) -> None:
        # ``>=``: uint32 packing caps the count at 2**32 - 1, so 2**32 itself
        # must fail here rather than allocating its hash array and failing
        # later in ``minhash_pack`` with a bare ``struct.error``.  A bool,
        # float or string count is a wrong type, not a truncatable value:
        # ``True`` would otherwise build a 1-permutation fingerprint and
        # ``128.0`` fail inside numpy with a message naming neither.
        if isinstance(num_perm, bool) or not isinstance(num_perm, (int, np.integer)):
            raise ValueError(f"num_perm must be an integer, got {num_perm!r}")
        num_perm = int(num_perm)
        if num_perm >= _HASH_RANGE:
            raise ValueError(
                f"Cannot have more than {_HASH_RANGE - 1} number of permutation functions"
            )
        if num_perm < 1:
            raise ValueError("Cannot have fewer than 1 permutation function")
        # ``seed`` feeds ``RandomState`` lazily on first fold, long
        # after construction: a bool reads as 1 (``seed=True`` builds
        # the seed-1 fingerprint), a float/str fails there with a
        # numpy cast error naming neither this parameter nor its
        # range, and an out-of-range int fails there too.  Refuse
        # them here, where the bad value is still the caller's.
        if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
            raise ValueError(f"seed must be an integer, got {seed!r}")
        seed = int(seed)
        if not 0 <= seed <= 0xFFFFFFFF:
            raise ValueError(f"seed must be between 0 and {0xFFFFFFFF}, got {seed!r}")
        self.seed = seed
        self.num_perm = num_perm
        if hashvalues is not None:
            # Materialize once: consuming *hashvalues* twice (e.g. when a
            # generator is passed) would leave this array empty.
            values = list(hashvalues)
            if not values:
                raise ValueError("Cannot have an empty hashvalues sequence")
            # Stored fingerprints are uint32 (see minhash_pack) and the
            # permutation arithmetic masks to 32 bits, so a value outside
            # [0, 2**32) would silently truncate on pack: two distinct
            # fingerprints would compare equal once stored.  Reject it here
            # instead, matching the constructor's other range checks.
            if any(not _is_uint32_hashvalue(v) for v in values):
                raise ValueError(
                    f"hashvalues must be integers in [0, {int(_MAX_HASH)}], got {values!r}"
                )
            self.num_perm = len(values)
            self.hashvalues = np.array(values, dtype=np.uint64)
        else:
            self.hashvalues = np.ones(num_perm, dtype=np.uint64) * _MAX_HASH
        self._permutations: tuple[np.ndarray, np.ndarray] | None = None
        # Serializes lazy construction of ``_permutations`` and the
        # read-modify-write fold in ``update``/``update_batch``: two threads
        # updating one shared instance concurrently each drew the full
        # table (last writer won, the rest discarded), and each folded
        # against its own snapshot of ``hashvalues``, so the last rebind
        # silently discarded the other's lanes (measured: barrier-synced
        # 4-thread folds diverged from sequential in ~1/3 of trials).
        # One lock for both covers the permutation-table publication and
        # the fold; ``digest``/``jaccard`` take it too so a concurrent
        # fold cannot hand them a snapshot straddling another update.
        self._lock = threading.Lock()

    def __getstate__(self) -> dict[str, object]:
        """Return the picklable state, excluding the unpicklable lock.

        The lock is construction machinery, not fingerprint state; a
        restored instance builds a fresh one in :meth:`__setstate__`.

        The snapshot runs under the same lock :meth:`__setstate__`
        restores under: an unlocked ``dict(self.__dict__)`` can straddle
        a concurrent restore into this live instance and return a state
        mixing one side's ``seed`` with the other's ``hashvalues``
        (unreachable under the GIL, where the copy is one C call, but a
        real interleaving on free-threaded builds).  The arrays inside
        the state stay shared: every writer rebinds ``hashvalues``
        rather than mutating it in place, so the snapshot's arrays are
        never written after publication.
        """
        with self._lock:
            state = dict(self.__dict__)
        # Legacy pickles carry ``_permutations_lock``; drop either spelling.
        state.pop("_lock", None)
        state.pop("_permutations_lock", None)
        return state

    def __setstate__(self, state: dict[str, object]) -> None:
        """Restore state from :meth:`__getstate__`, rebuilding the lock if absent.

        A pickled instance loads into a fresh object with no lock yet, so
        one is built here.  Restoring into a *live* shared instance (any
        caller may invoke this directly) must keep the existing lock
        object: replacing it splits exclusion in two — a thread that
        already took the old lock and one taking the new lock then fold
        concurrently against one snapshot of ``hashvalues``, and the last
        rebind silently discards the other's lanes.  The dict update runs
        under the retained lock for the same reason, so a concurrent
        ``update`` cannot straddle the restore.
        """
        clean = {
            key: value for key, value in state.items() if key not in ("_lock", "_permutations_lock")
        }
        # A restored ``hashvalues`` array must satisfy the same uint32
        # range the constructor enforces: ``minhash_pack`` would
        # otherwise truncate an out-of-range lane (``2**32`` stores as
        # ``0``) and two distinct fingerprints would compare equal
        # once stored, while ``digest``/``jaccard`` kept the wide
        # value — the producer and the stored form disagreeing.
        restored_values = clean.get("hashvalues")
        if restored_values is not None:
            tolist = getattr(restored_values, "tolist", None)
            try:
                values_list = tolist() if callable(tolist) else None
            except TypeError, ValueError:
                values_list = None
            # A plain sequence state (the constructor accepts list
            # ``hashvalues``) carries no ``tolist``: validate the lanes
            # themselves, or ``[2**32, 5]`` restores unchecked -- wide in
            # ``digest``/``jaccard`` while ``minhash_pack`` then truncates
            # or crashes on the list, exactly what the check below exists
            # to refuse.  Normalize to the uint64 array the constructor
            # builds, so a restored instance folds and packs like a
            # constructed one.
            if values_list is None and isinstance(restored_values, (list, tuple)):
                values_list = list(restored_values)
                if any(not _is_uint32_hashvalue(value) for value in values_list):
                    raise ValueError(
                        f"hashvalues must be integers in [0, {int(_MAX_HASH)}], got {values_list!r}"
                    )
                clean["hashvalues"] = np.array(values_list, dtype=np.uint64)
            if values_list is not None and any(
                not _is_uint32_hashvalue(value) for value in values_list
            ):
                raise ValueError(
                    f"hashvalues must be integers in [0, {int(_MAX_HASH)}], got {values_list!r}"
                )
            # ``num_perm`` must describe the restored lanes: a state
            # claiming the default 128 over two lanes (or the reverse)
            # draws that many permutation rows for a shorter digest,
            # and ``minhash_pack`` stamps the lane count, not the
            # claimed one.  Keep the restored pair consistent.
            restored_perm = clean.get("num_perm")
            if (
                isinstance(restored_perm, (int, np.integer))
                and not isinstance(restored_perm, bool)
                and values_list is not None
                and int(restored_perm) != len(values_list)  # type: ignore[arg-type]
            ):
                raise ValueError(
                    f"num_perm {restored_perm!r} does not match {len(values_list)} hashvalues"
                )
        lock = getattr(self, "_lock", None)
        if lock is None:
            self.__dict__.update(clean)
            self._lock = threading.Lock()
        else:
            with lock:
                self.__dict__.update(clean)

    def __deepcopy__(self, memo: dict[int, object]) -> MinHash:
        """Return a deep copy with a fresh lock (locks cannot be copied)."""
        with self._lock:
            clone = MinHash.__new__(MinHash)
            memo[id(self)] = clone
            clone.seed = self.seed
            clone.num_perm = self.num_perm
            clone.hashvalues = self.hashvalues.copy()
            clone._permutations = (
                None
                if self._permutations is None
                else (self._permutations[0].copy(), self._permutations[1].copy())
            )
            clone._lock = threading.Lock()
            return clone

    @property
    def permutations(self) -> tuple[np.ndarray, np.ndarray]:
        """The ``(a, b)`` universal-hash parameters, generated on first use.

        Drawn from ``RandomState(seed)`` in the same per-permutation order as
        datasketch (a from [1, p), then b from [0, p)), keeping the legacy
        MT19937 stream byte-identical across numpy versions.
        """
        if self._permutations is None:
            with self._lock:
                if self._permutations is None:  # double-checked: loser re-probes
                    gen = np.random.RandomState(self.seed)
                    table = np.array(
                        [
                            (
                                gen.randint(1, _MERSENNE_PRIME, dtype=np.uint64),
                                gen.randint(0, _MERSENNE_PRIME, dtype=np.uint64),
                            )
                            for _ in range(self.num_perm)
                        ],
                        dtype=np.uint64,
                    ).T
                    self._permutations = (table[0], table[1])
        return self._permutations

    def update(self, value: bytes) -> None:
        """Fold one element into the fingerprint (per-position minimum)."""
        hv = sha1_hash32(value)
        while True:
            a, b = self.permutations
            phv = np.bitwise_and((a * hv + b) % _MERSENNE_PRIME, _MAX_HASH)
            with self._lock:
                # __setstate__ can swap seed/permutations/hashvalues under
                # the lock while phv was computed outside it; folding the
                # stale phv in would corrupt the restored fingerprint with
                # another seed's lanes.  Recompute against the new table
                # when the identity captured for phv no longer matches.
                if self._permutations is not None and self._permutations[0] is a:
                    self.hashvalues = np.minimum(phv, self.hashvalues)
                    return

    def update_batch(self, values: Iterable[bytes]) -> None:
        """Fold many elements at once; identical result to repeated :meth:`update`.

        Folds :data:`_BATCH_PASS` elements per pass.  The minimum is
        associative, so the result does not change, and peak memory is one
        pass's ``(elements, num_perm)`` uint64 array whatever the element count.
        Each pass's fold is taken under the instance lock, so concurrent
        folds on one instance compose instead of discarding each other's
        lanes; the hashing/vector work itself stays outside the lock.
        """
        # ``a``/``b`` are fixed for this instance once materialized, so they
        # are read once above the pass loop rather than per 4096-element
        # chunk.  The fold below mutates ``phv`` in place: uint64 wraparound
        # and the modulus are elementwise, so each lane's bits are exactly
        # ``((hv * a + b) % p) & max_hash`` as before, with one (elements,
        # num_perm) temporary instead of three per pass.
        a, b = self.permutations
        for chunk in itertools.batched(values, _BATCH_PASS, strict=False):
            while True:
                hv = np.array([sha1_hash32(value) for value in chunk], dtype=np.uint64, ndmin=2).T
                phv = hv * a
                phv += b
                phv %= _MERSENNE_PRIME
                np.bitwise_and(phv, _MAX_HASH, out=phv)
                chunk_min = phv.min(axis=0)
                with self._lock:
                    # Same stale-table guard as update(): a concurrent
                    # __setstate__ restore swaps the permutation table
                    # under the lock, and this chunk's minimum (computed
                    # outside it, against the old table) must not fold
                    # into the restored hashvalues.  Recompute the chunk
                    # against the new table and retry; the common case
                    # (no restore) applies on the first pass.
                    if self._permutations is not None and self._permutations[0] is a:
                        self.hashvalues = np.minimum(self.hashvalues, chunk_min)
                        break
                a, b = self.permutations

    def digest(self) -> np.ndarray:
        """Return a copy of the internal hash values."""
        with self._lock:
            return self.hashvalues.copy()

    def jaccard(self, other: MinHash) -> float:
        """Estimated Jaccard similarity: fraction of equal positions."""
        # Snapshot (seed, hashvalues) under each lock, sequentially: reading
        # the seeds unlocked straddles a concurrent __setstate__ restore,
        # which swaps seed and hashvalues atomically under the lock, and
        # would compare one seed's lanes against the other's without
        # raising.  Each snapshot is internally consistent; the pair is
        # checked before any lane is compared.
        with self._lock:
            my_seed = self.seed
            mine = self.hashvalues.copy()
        with other._lock:  # pylint: disable=protected-access
            other_seed = other.seed
            theirs = other.hashvalues.copy()
        if other_seed != my_seed:
            raise ValueError("Cannot compute Jaccard given MinHash with different seeds")
        if len(mine) != len(theirs):
            raise ValueError(
                "Cannot compute Jaccard given MinHash with "
                "different numbers of permutation functions"
            )
        if len(mine) == 0:
            raise ValueError("Cannot compute Jaccard with no permutation functions")
        return float(np.count_nonzero(mine == theirs)) / float(len(mine))

    def __len__(self) -> int:
        with self._lock:
            return len(self.hashvalues)


#: Gauss-Legendre nodes for the banding integrals.  The integrands are
#: analytic on [0, 1], so convergence is spectral: far more accurate than
#: the adaptive quadrature tolerance of the scipy version.
_QUAD_NODES = 128

#: Cached (nodes, weights) for the fixed 128-node rule.  ``leggauss``
#: recomputes the nodes from scratch on every call (~1-5 ms), and the
#: nodes do not depend on threshold/num_perm/weights, so computing them
#: once removes a measured ~30-50% from ``optimal_param``.
_QUAD_NODES_WEIGHTS: tuple[np.ndarray, np.ndarray] | None = None

#: Serializes first-time construction of :data:`_QUAD_NODES_WEIGHTS`: the
#: ``serve`` process runs one handler thread per request, and concurrent
#: first finds each built and published their own copy (last writer won,
#: the rest discarded).  The steady state stays lock-free (one global load).
_QUAD_NODES_WEIGHTS_LOCK = threading.Lock()


def _quad_nodes_weights() -> tuple[np.ndarray, np.ndarray]:
    """Return the cached Gauss-Legendre nodes and weights for :data:`_QUAD_NODES`."""
    global _QUAD_NODES_WEIGHTS
    if _QUAD_NODES_WEIGHTS is None:
        with _QUAD_NODES_WEIGHTS_LOCK:
            if _QUAD_NODES_WEIGHTS is None:  # double-checked: loser re-probes
                _QUAD_NODES_WEIGHTS = np.polynomial.legendre.leggauss(_QUAD_NODES)
    return _QUAD_NODES_WEIGHTS


def optimal_param(
    threshold: float, num_perm: int, false_positive_weight: float, false_negative_weight: float
) -> tuple[int, int]:
    """Return the ``(b, r)`` LSH banding minimizing weighted FP+FN error.

    Equivalent to ``datasketch.lsh._optimal_param(threshold, num_perm, w_fp,
    w_fn)``: it searches every divisor split of ``num_perm`` into ``b`` bands
    of ``r`` rows and minimizes the weighted sum of the false-positive
    probability ``∫₀ᵗ 1-(1-sʳ)ᵇ ds`` and the false-negative probability
    ``∫ₜ¹ 1-(1-(1-sʳ)ᵇ) ds``.  Ties keep the first candidate in ``(b``
    ascending, ``r`` ascending``)`` order, matching the reference loop.

    Raises ``ValueError`` for a non-finite or out-of-range *threshold*, a
    *num_perm* below 1, or a non-finite or negative weight: a NaN threshold
    or weight otherwise propagates through the error integrals and the
    argmin silently returns an arbitrary ``(1, 1)`` banding.

    A bool, a non-number or an integer too large for a float is rejected
    the same way rather than silently read as 1.0/1 (``True`` threshold
    searched as 1.0) or leaking ``OverflowError``/``TypeError`` from
    ``math.isfinite`` — callers that probe usability with
    ``except ValueError`` (:func:`resembl.lsh.banding_params` users)
    would treat those raw errors as crashes, not as "unusable".
    """
    if isinstance(threshold, bool) or not isinstance(
        threshold, (int, float, np.integer, np.floating)
    ):
        raise ValueError(f"threshold must be in [0.0, 1.0], got {threshold!r}")
    try:
        finite_threshold = math.isfinite(threshold)
    except OverflowError, TypeError, ValueError:
        finite_threshold = False
    if not finite_threshold or not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold must be in [0.0, 1.0], got {threshold!r}")
    num_perm_value: object = num_perm
    if (
        isinstance(num_perm_value, bool)
        or not isinstance(num_perm_value, (int, np.integer))
        or num_perm_value < 1
    ):
        raise ValueError("num_perm must be at least 1")
    num_perm = int(num_perm_value)
    # Cap at ``scoring.MAX_NUM_PERM`` (4096), the bound every product entry
    # point already enforces (config, CLI, server, ``minhash_pack``): the
    # candidate arrays below hold one entry per (b, r) divisor split, so
    # an uncapped count allocated O(num_perm**2) entries — 10**9 was
    # OOM-killed before any downstream range check could refuse it, and
    # a fingerprint above the cap could never be packed or banded anyway.
    # The literal mirrors ``scoring.MAX_NUM_PERM`` without importing it
    # (``scoring`` imports this module).
    if num_perm > 4096:
        raise ValueError("num_perm must be at most 4096")
    for label, weight in (
        ("false_positive_weight", false_positive_weight),
        ("false_negative_weight", false_negative_weight),
    ):
        if isinstance(weight, bool) or not isinstance(
            weight, (int, float, np.integer, np.floating)
        ):
            raise ValueError(f"{label} must be a finite non-negative number, got {weight!r}")
        try:
            finite_weight = math.isfinite(weight)
        except OverflowError, TypeError, ValueError:
            finite_weight = False
        if not finite_weight or weight < 0.0:
            raise ValueError(f"{label} must be a finite non-negative number, got {weight!r}")
    nodes, weights = _quad_nodes_weights()
    bs = np.concatenate([np.full(num_perm // b, b, dtype=np.int64) for b in range(1, num_perm + 1)])
    rs = np.concatenate(
        [np.arange(1, num_perm // b + 1, dtype=np.int64) for b in range(1, num_perm + 1)]
    )
    bf = bs.astype(np.float64)
    rf = rs.astype(np.float64)

    # False positives: similarity below threshold slipping through a band.
    s_pos = threshold * (nodes + 1.0) / 2.0
    fp_weights = weights * (threshold / 2.0)
    match_prob = 1.0 - (1.0 - s_pos[:, None] ** rf[None, :]) ** bf[None, :]

    # False negatives: similarity above threshold missing every band.
    s_neg = threshold + (1.0 - threshold) * (nodes + 1.0) / 2.0
    fn_weights = weights * ((1.0 - threshold) / 2.0)
    miss_prob = 1.0 - (1.0 - (1.0 - s_neg[:, None] ** rf[None, :]) ** bf[None, :])

    # Sum each candidate's terms with ``math.fsum`` instead of a BLAS
    # matmul (``match_prob.T @ fp_weights``).  ``math.fsum`` returns the
    # correctly rounded exact sum, so the comparison depends only on the
    # terms, never on how a BLAS kernel or a SIMD reduction happened to
    # reassociate them on this build.  The candidate order above is the
    # documented tie order (b ascending, r ascending) and the winner is
    # the first minimum, so a near-tie resolves identically on every
    # build — the same drift ``minhash_jaccard_batch`` already avoids by
    # counting in int64 instead of trusting a float reduction.  Callers
    # cache the result, so the exact sum's cost is paid once per
    # (threshold, num_perm) pair.
    fp_terms = match_prob * fp_weights[:, None]
    fn_terms = miss_prob * fn_weights[:, None]
    # Normalize the weights by their maximum before scaling the sums:
    # ``fsum * weight`` at a subnormal weight (5e-324) underflows every
    # candidate's error to 0.0, so the argmin below returned the first
    # candidate ``(1, 1)`` for what is really an equal-weight search
    # (and for a single-sided subnormal search).  Dividing both weights
    # by the larger one is scale-invariant -- the winner depends only on
    # their ratio -- and keeps the scaled sums in normal float range.
    # Both weights zero stays zero: every error ties at 0.0 and the
    # first candidate wins, as documented.
    weight_scale = max(float(false_positive_weight), float(false_negative_weight))
    if weight_scale > 0.0:
        fp_weight = float(false_positive_weight) / weight_scale
        fn_weight = float(false_negative_weight) / weight_scale
    else:
        fp_weight = 0.0
        fn_weight = 0.0
    errors = [
        math.fsum(fp_terms[:, j].tolist()) * fp_weight
        + math.fsum(fn_terms[:, j].tolist()) * fn_weight
        for j in range(fp_terms.shape[1])
    ]
    best = 0
    for index in range(1, len(errors)):
        if errors[index] < errors[best]:
            best = index
    return int(bs[best]), int(rs[best])
