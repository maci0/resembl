"""Self-tests pinning exact output contracts for vector and banded forms.

This module is shipped with the package (it lives under ``resembl/``)
but is not part of the public API: nothing in ``resembl/__init__.py``
exports it, and the normal test suite does not import it.  It exists
so the exactness contracts below can be verified from an installed
wheel, where the ``tests/`` tree is absent, with::

    uv run --frozen --extra dev python -m resembl._lane_contract_selftest

Each test drives the real entry point and compares against an
independent scalar reference lane-by-lane (raw float64 bits for
Jaccard lanes, integer lanes for digests) — never through a reducing
checksum or Jaccard that would hide a differing lane.

Contracts pinned here (all stated exact in the package docstrings and
``docs/api_reference.md``):

- The fingerprint constants are pinned to golden lanes, not only to
  each other: ``sha1_hash32`` on known inputs, the first/last lanes of
  the ``RandomState`` permutation tables at seeds 0/1/42, and the packed
  bytes of a known snippet at 4 and 97 permutations.  Every parity pin
  below compares two forms that share ``_MERSENNE_PRIME``,
  ``_MAX_HASH`` and the seed-1 draw, so a one-lane change to any of
  those constants (or to the modulus/mask applied in ``update`` of
  both scalar and batched lanes) passes every parity pin while
  silently changing every stored fingerprint.  The golden literals
  here are the datasketch-legacy bytes; changing one without updating
  the literals fails the wheel check.
- ``minhash_new`` (template-cloned lanes) equals a freshly drawn
  ``MinHash`` lane-for-lane, including the permutation tables, at
  odd and boundary permutation counts.  A clone that shared or
  truncated the template's hashvalues/permutation arrays, or drew
  them at the wrong seed, would corrupt every fingerprint built
  through :func:`resembl.scoring.minhash_from_tokens` while the
  template-cache tests (which only check boundedness/reuse) pass.
- ``_find_candidate_jaccards`` (the normalized find lanes, chunked
  at ``_FIND_CANDIDATE_CHUNK``) returns ``(keys, jaccards)``
  positionally aligned with the scorable candidates, bit-identical
  for every chunk size (1, an odd size leaving a short final batch
  with drops inside the chunks, and the default), equal to scalar
  ``minhash_jaccard`` over the stored fingerprints, with every
  surviving candidate scored exactly once.  Its raw twin
  (:func:`_find_candidate_raw_jaccards`) already has this pin; the
  normalized twin had none in this shipped check, so a chunk-boundary
  drop/duplicate/reorder, a corrupt/stale/vanished candidate leaking
  into the lanes, or a spare lane scored against the wrong row would
  ship silently from an installed wheel.
- ``db_reindex`` with ``jobs > 1`` (the process-pool bands) writes
  byte-identical fingerprints to the one-thread run, with every
  batch submitted exactly once and in row order (a counting executor
  stands in for the process pool, so a silent sequential fallback
  that submits nothing fails instead of comparing the one-thread
  code with itself).  Destinations are pre-filled with noise over
  odd row/batch shapes, so an unwritten row or a band starting one
  row late shows as wrong bytes.  The same pin at the in-flight cap
  (``ceil(rows / batch_size) >= 2 * jobs``, so the in-loop drain
  branch runs) hangs bands on completion order: the fake pool only
  finishes a band when its result is first asked for, and finishes
  every later band first, so applying completions instead of the
  submission-order deque would write one band's fingerprint onto
  another band's rows while the inline counting form above still
  passes.
- ``import`` with ``--jobs > 1`` (the file-preparation process pool)
  stores byte-identical rows to the ``--jobs 0`` one-thread run, in
  submission order, with every file submitted exactly once: a
  recording fake pool runs the real ``_import_prepare_file`` worker
  and finishes each window latest-first (completion order reversed,
  refills included), so consuming completions instead of the ready
  prefix would reverse row order and the alias merge of a duplicate
  pair straddling the window, and a refill that skipped or repeated
  a file would move the submitted list and the stored rows.
- ``_find_candidate_raw_jaccards`` (the ``--no-normalization`` find
  lanes, chunked at ``_FIND_RAW_CANDIDATE_CHUNK``) returns
  ``(keys, jaccards)`` positionally aligned with the candidates,
  bit-identical for every chunk size (1, an odd size leaving a short
  final batch, and the default), equal to scalar
  ``minhash_jaccard`` over raw-token fingerprints, with every
  candidate scored exactly once.  The normalized twin
  (:func:`_find_candidate_jaccards`) already has this pin; the raw
  twin had none, so a chunk-boundary drop/duplicate/reorder or a
  spare lane scored against the wrong row would ship silently.
- ``minhash_jaccard_batch`` (the NumPy lanes) equals scalar
  ``minhash_jaccard`` lane-for-lane as raw float64 bits on small-domain
  blobs at an odd permutation count, with a short final chunk.  Uniform
  random lanes almost never tie, so every lane would be 0.0 or the 1.0
  self-match and a float32/reassociated lane would pass; values 0..3
  force interior counts, and a float32 division is asserted to differ,
  so the check cannot pass on a cheaper lane form.
- ``_similarity_estimate`` (the pairwise NumPy lanes behind
  ``db_calculate_average_similarity`` / ``db_stats``) equals the exact
  rational mean as raw float64 bits.  The reference sums the integer
  equality counts per pair and divides once via :class:`Fraction`, so
  a float lane summing per-pair floats (blocked/pairwise reduction,
  last bit build-dependent) fails; the naive float mean is asserted
  to differ on this fixture, and a zero pair plus interior pairs keep
  the check from collapsing onto endpoints.
- ``optimal_param`` (the NumPy quadrature lanes behind the banding
  search) picks the same ``(b, r)`` as an independent scalar
  :func:`math.fsum` reference over the cached nodes, first minimum in
  ``(b`` ascending, ``r`` ascending) order, including the documented
  near-tie flip at thresholds 0.1406/0.1406009 and the all-zero-weight
  tie ``(1, 1)``.  The production form reduces each candidate with
  ``math.fsum`` rather than a BLAS/matmul reassociation, so a lane
  form that summed in float (or swapped the FP/FN weights) is caught
  here from an installed wheel, where the datasketch-oracle suite in
  ``tests/`` is absent; a swapped-weight winner is asserted to differ
  on this fixture, so the weight pairing is not vacuous.
- ``MinHash.jaccard`` (the ``count_nonzero`` lanes) equals scalar
  ``minhash_jaccard`` over the packed fingerprints as raw float64
  bits, sign of zero included, on tied/interior and zero lanes at a
  non-dyadic permutation count, so a float32 or reassociated count
  lane fails from a wheel; a float32 division is asserted to differ
  on this fixture, so the check cannot pass on a cheaper lane form.
- The packed-lane forms at the uint32 extremes (``0`` and
  ``2**32 - 1`` beside interior lanes, at a non-dyadic count):
  ``minhash_jaccard_batch`` and ``MinHash.jaccard`` equal scalar
  ``minhash_jaccard`` as raw float64 bits, a non-packed *query* takes
  the scalar fallback with the scalar refusal verbatim, and
  ``_similarity_estimate`` keeps the majority width (a stale first
  row drops against it), all as
  raw bits against the exact rational mean.  The tied-lane pins use
  values 0..3, so a signed-narrowing lane form (``>i4`` for ``>u4``)
  that folds ``2**32 - 1`` into ``-1`` passes every one of them while
  corrupting only extreme-lane fingerprints; a stale-first-row fault
  scores the stale width while the mixed pin (stale last) passes.
- ``_similarity_estimate`` over a mixed sample (genuine lanes beside
  a corrupt blob and a stale-permutation blob) equals the exact
  rational mean over the genuine lanes only, as raw float64 bits,
  with the sampled count naming only the genuine lanes: the NumPy
  pairwise lanes join the surviving payloads, so a drop fault that
  scored a spare/corrupt lane against the wrong row, or a float lane
  summing per-pair floats, would move the mean while the clean-sample
  pin above still passes.
- ``minhash_jaccard_batch`` refuses a malformed candidate in a later
  chunk with the scalar ``ValueError`` verbatim (genuine lanes before
  it in earlier chunks are discarded, not returned): a chunk-boundary
  fault that scored the first chunk and only then hit the bad lane
  would ship partial scores instead of the scalar refusal.
- ``minhash_jaccard_batch`` refuses the same malformed candidate the
  scalar path refuses (wrong payload length, wrong permutation
  count), with the same ``ValueError`` message, and hands a
  non-packed candidate to the scalar path (same refusal there too):
  the vectorized reshape validates length/header before trusting the
  payload, so a short/long blob in a chunk must not be scored
  against the wrong row or reshape-fail with a bare NumPy
  ``ValueError``; the genuine lane beside each refusal stays exact.
- ``ResemblLSH.query`` wide-banding chunks (``_QUERY_BAND_CHUNK``-wide
  UNIONs past two seams with a short tail) return exactly the per-band
  union recomputed from ``band_buckets`` over the stored rows, including
  a tail-only candidate reachable only past the second seam: the
  ``band_buckets`` slice pin and the ``insert_batch`` chunk-write pin
  leave the multi-chunk query seam (band-index rekeying past the seam,
  a dropped short tail) ungraded from a wheel.
- ``MinHash.update_batch`` (NumPy lanes, multipass at ``_BATCH_PASS``)
  equals repeated scalar ``update`` lane-for-lane at a short final
  pass, and ``band_buckets`` slices lanes exactly (tail lanes ignored,
  verified against independent re-packing of the unpacked lanes), so a
  pass-boundary fold fault or a band stride fault that only surfaces
  past one pass / at a non-default banding ships silently from a wheel.
- ``code_create_minhash_batch`` (the per-snippet batch the raw find
  path and reindex fold through) equals scalar ``code_create_minhash``
  lane-for-lane as packed bytes, positionally, over empty/duplicate/
  short snippets and weight-1/2/3 shingles at a non-dyadic width, so a
  dropped, duplicated or reordered batch row ships silently from a
  wheel, where the ``tests/`` parity suite that pins this fold is
  absent. (The shingle-weight expansion itself is shared with the
  scalar path, so a fault there moves both sides equally and is
  pinned by the golden-lane checks above, not by this parity pin.)
- The server latency figures never render ``inf``: a finite elapsed
  above ~1.8e305 s overflows the seconds-to-milliseconds conversion
  (``resembl.server._health_latency_ms`` / ``_health_latency``), and two
  finite near-max readings overflow a float latency sum
  (``_ServerMetrics.record_request`` / ``render``).  Both docstrings
  promise no ``inf`` verdict (JSON cannot represent it; Prometheus
  would read it as a measurement), so the pins drive the real entry
  points at those thresholds and keep a normal reading exact beside
  them, proving the refusal did not flatten real measurements.
- No-verdict duration figures decide nothing: a pure re-import's
  measured per-file average survives (``num_files`` is its denominator,
  not ``num_imported``), a zero-work average and a negative/NaN
  ``time_elapsed`` are nulled by ``cli._verdictless_averages``, and the
  result-cache hit ratio is omitted (not ``0.000000``) while no lookup
  has happened (``server._ServerMetrics.render``).
- ``db_backup`` refuses a non-integer ``keep`` before any backup work:
  ``2.5`` would reach the retention prune's slice arithmetic as a
  ``TypeError`` after the backup file was already written, ``nan``
  compares false against every count and silently disables retention,
  and ``True`` reads as a one-backup retention nobody asked for.
- ``snippet_add_batch`` refuses a ``batch_size`` below 1 or
  non-integer before inserting: a negative step made
  ``range(0, len(rows), batch_size)`` empty, so nothing was inserted
  while the result reported the rows added.
- ``snippet_list`` clamps its window bounds to the signed-64-bit bind
  range: a ``--range`` end or offset above 2**63-1 overflowed the
  DBAPI bind instead of selecting the (empty or full) window past the
  last row that the bound names.
- Text duration rows decide nothing either: ``cli._time_elapsed_row``
  and ``cli._avg_per_item_row`` refuse a negative/NaN/``inf`` reading
  (and an average whose seconds-to-milliseconds conversion overflows)
  with no figure, where the JSON path nulls the same readings and a
  genuine reading stays exact beside each refusal.  The average row
  also refuses an average derived from an unusable ``time_elapsed``
  or a present zero/invalid work count, and
  ``cli._verdictless_averages`` reapplies through nested payloads, so
  the two paths cannot disagree on the same run.
- ``_quad_nodes_weights`` lanes are pinned as raw float64 bits
  (golden first/second/middle/last node and weight lanes,
  symmetry, positive ordered lanes, weights summing to 2); the
  ``optimal_param`` pin recomputes its scalar reference from the
  same cached lanes it ships, so a drifted quadrature lane -- the
  reducing banding winner would hide all but a near-tie flip --
  passes that pin while silently moving every banding.
- ``_similarity_estimate`` at a width tie (one blob each at two
  permutation counts) keeps the earliest blob's width, as its
  docstring states: majority and stale-first pins elsewhere have a
  clear majority, so a widest-wins tie-break would keep the wrong
  width over a tied sample while those pins still pass.
- Worker-band sizing respects the CPUs this process may run on:
  ``available_cpu_count`` prefers the affinity-aware
  ``os.process_cpu_count``, falls through a ``None`` answer to
  ``sched_getaffinity``, then to ``os.cpu_count``, and never returns
  below 1; ``adaptive_worker_count`` caps bands at that count (one
  worker per ~100 items, floored at 1).  A ``cpu_count``-only sizing
  would spawn more bands than cores on a pinned process
  (``taskset``), oversubscribing every pooled form (import,
  reindex, auto-reindex in find/serve) while the banded-byte pins
  above still pass, so the shipped check pins the sizing itself.

Run directly, the module prints one line per check and exits
non-zero on the first failure; under pytest it is collected as
ordinary ``test_*`` functions.
"""

from __future__ import annotations

import random
import struct
import sys
from collections.abc import Callable
from fractions import Fraction
from typing import Self
from unittest.mock import patch

_MINHASH_SEED = 1


def _float_bits(values: list[float]) -> list[bytes]:
    """Raw big-endian float64 bits per lane, sign of zero included."""
    return [struct.pack(">d", value) for value in values]


def test_minhash_new_template_lanes_match_fresh_draw() -> None:
    """Template-cloned ``minhash_new`` lanes equal a fresh ``MinHash``.

    Items include edge lanes (empty input, maximal bytes, a duplicate)
    and are folded through both the scalar ``update`` and the batched
    ``update_batch`` lanes; digests and both permutation arrays are
    compared element-wise as integers at odd/boundary widths
    (2 is the packed-format floor, 97 is non-dyadic, 4096 is the cap).
    A mutation of any single template lane (shared ``hashvalues``
    array, wrong-seed redraw, truncated copy) survives the caller's
    fold but fails here.
    """
    from resembl.minhash import MinHash
    from resembl.scoring import minhash_new

    items = [b"", b"\xff" * 32, b"MOV EAX, 1", b"cpuid", b"MOV EAX, 1"]
    for num_perm in (2, 3, 97, 128, 4096):
        template_clone = minhash_new(num_perm)
        fresh = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
        # Non-vacuity: the permutation tables must actually differ
        # across lanes, or an all-equal table would pass trivially.
        assert (
            template_clone.permutations[0].tolist() != template_clone.permutations[1].tolist()
        ), f"num_perm={num_perm}: permutation lanes collapsed; check would be vacuous"
        batched = minhash_new(num_perm)
        for item in items:
            template_clone.update(item)
            fresh.update(item)
        batched.update_batch(items)
        assert (
            template_clone.digest().tolist() == fresh.digest().tolist()
        ), f"num_perm={num_perm}: minhash_new scalar fold diverged from fresh MinHash"
        assert (
            batched.digest().tolist() == fresh.digest().tolist()
        ), f"num_perm={num_perm}: minhash_new batch fold diverged from fresh MinHash"
        assert (
            template_clone.permutations[0].tolist() == fresh.permutations[0].tolist()
        ), f"num_perm={num_perm}: permutation-a lanes diverged (template copy fault)"
        assert (
            template_clone.permutations[1].tolist() == fresh.permutations[1].tolist()
        ), f"num_perm={num_perm}: permutation-b lanes diverged (template copy fault)"
        # The template itself must stay at the all-max sentinel, and a
        # fresh clone must not alias the template's arrays.  Checked
        # on a fresh clone *before* any fold: ``update`` rebinds
        # ``hashvalues`` via ``np.minimum``, so an aliased clone that
        # has already folded no longer shares the array — identity
        # after a fold would pass over the fault.  An aliased clone
        # also lets an in-place write through one clone move the
        # template (and every later fingerprint), which the sentinel
        # check on ``pristine`` after the in-place write pins.
        pristine = minhash_new(num_perm)
        assert (
            pristine.digest().tolist() == [2**32 - 1] * num_perm
        ), f"num_perm={num_perm}: template was mutated through a clone (shared lanes)"
        fresh_clone = minhash_new(num_perm)
        fresh_clone.hashvalues[0] = 0
        perm_a, perm_b = fresh_clone.permutations
        pristine_a, pristine_b = pristine.permutations
        assert (
            perm_a is not pristine_a and perm_b is not pristine_b
        ), f"num_perm={num_perm}: clones share a permutation array with the template"
        after_write = minhash_new(num_perm)
        assert (
            after_write.digest().tolist() == [2**32 - 1] * num_perm
        ), f"num_perm={num_perm}: in-place write through a clone moved the template"


def test_fingerprint_constants_match_golden_lanes() -> None:
    """Golden lanes pin the shared fingerprint constants themselves.

    Every other pin in this module compares two forms built from the
    same ``_MERSENNE_PRIME`` / ``_MAX_HASH`` / seed-1 permutation
    draw, so editing any of those constants (or the shared
    ``% p & max_hash`` fold both ``update`` paths apply) still passes
    parity while changing every stored fingerprint away from the
    datasketch-legacy bytes the module docstring promises.  These
    literals are that promise, from a wheel: the SHA1-prefix lanes,
    the permutation lanes at three seeds (first and last, so a
    truncated or reordered draw moves a lane), an empty fingerprint's
    packed sentinel bytes at an odd width, and one snippet's packed
    bytes through the real tokenize/shingle/fold entry point.  A
    fault in any shared constant must move at least one literal.
    """
    from resembl.minhash import MinHash, sha1_hash32
    from resembl.scoring import code_create_minhash, minhash_pack

    assert sha1_hash32(b"") == 0xEEA339DA, "golden SHA1-prefix lane moved (empty input)"
    assert sha1_hash32(b"MOV EAX, 1") == 0xB02AC19F, "golden SHA1-prefix lane moved (snippet)"

    # (seed, num_perm, first a, first b, last a, last b) — the legacy
    # RandomState(seed) stream in datasketch's per-permutation order.
    golden_permutations = (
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
            97,
            775_169_054_918_279_404,
            1_758_426_461_858_698_312,
            2_030_358_702_377_275_717,
            409_112_435_725_675_790,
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
    )
    for seed, num_perm, first_a, first_b, last_a, last_b in golden_permutations:
        perm_a, perm_b = MinHash(num_perm=num_perm, seed=seed).permutations
        assert int(perm_a[0]) == first_a, f"seed={seed} perm_a[0] lane moved"
        assert int(perm_b[0]) == first_b, f"seed={seed} perm_b[0] lane moved"
        assert int(perm_a[-1]) == last_a, f"seed={seed} num_perm={num_perm} perm_a[-1] lane moved"
        assert int(perm_b[-1]) == last_b, f"seed={seed} num_perm={num_perm} perm_b[-1] lane moved"

    # Empty fingerprint: 97 sentinel lanes (2**32 - 1) in the packed form.
    empty_packed = minhash_pack(MinHash(num_perm=97, seed=_MINHASH_SEED))
    assert empty_packed[:8] == b"RMLH" + struct.pack(">I", 97), "empty packed header moved"
    assert empty_packed[8:] == b"\xff\xff\xff\xff" * 97, "empty packed sentinel lanes moved"

    # One snippet through the real entry point, scalar and batched
    # folds alike: the packed bytes are the stored contract, compared
    # byte-for-byte, never through a Jaccard that would hide a lane.
    golden_packed_4 = bytes.fromhex("524d4c4800000004893f1dbecb0c35cd018ba10e5cf50ff5")
    snippet = code_create_minhash("MOV EAX, 1", num_perm=4)
    assert minhash_pack(snippet) == golden_packed_4, (
        "packed lanes for a known snippet diverged from the golden bytes "
        "(shared prime/mask/seed constant moved)"
    )
    folded = MinHash(num_perm=4, seed=_MINHASH_SEED)
    folded.update(b"")
    folded.update(b"MOV EAX, 1")
    assert folded.digest().tolist() == [
        3_147_327_809,
        1_384_602_639,
        202_954_338,
        3_047_002_296,
    ], "scalar fold lanes diverged from the golden digest"
    batched = MinHash(num_perm=4, seed=_MINHASH_SEED)
    batched.update_batch([b"", b"MOV EAX, 1"])
    assert (
        batched.digest().tolist() == folded.digest().tolist()
    ), "batched fold lanes diverged from the golden scalar digest"


def test_pack_refuses_out_of_uint32_lanes_and_numpy_scalars_score() -> None:
    """Pack refuses a lane ``astype`` would wrap; numpy lanes score.

    A mutated ``hashvalues`` array or a hand-built ``__setstate__``
    state carrying ``2**32`` (or ``-1``, or a fractional lane) packed
    silently to ``0`` (or ``2**32 - 1``, or the truncated int), so two
    distinct fingerprints stored identical bytes while ``digest``
    kept the wide values.  Pack must refuse every such lane and
    accept the boundary lanes unchanged.  ``seed=True`` built the
    seed-1 fingerprint (bool reads as 1 in ``RandomState``); a
    fractional/out-of-range seed failed lazily on first fold.  numpy
    scalar lanes from the vector batch must score exactly like
    their Python twins (a numpy bool refused like a Python bool),
    and CFG counts/sizes accept numpy integers the same way.
    """
    import numpy as np

    from resembl.minhash import MinHash
    from resembl.scoring import cfg_similarity, minhash_pack, minhash_unpack, score_hybrid

    # Boundary lanes pack and round-trip exactly.
    good = MinHash(num_perm=4, seed=1)
    good.hashvalues = np.array([0, 1, 2, 2**32 - 1], dtype=np.uint64)
    packed = minhash_pack(good)
    assert minhash_unpack(packed).digest().tolist() == [
        0,
        1,
        2,
        2**32 - 1,
    ], "uint32 boundary lanes must round-trip through pack exactly"
    # Out-of-range / fractional lanes refuse instead of wrapping.
    for label, lanes in (
        ("2**32", np.array([2**32, 0, 0, 0], dtype=np.uint64)),
        ("-1", np.array([-1, 0, 0, 0], dtype=np.int64)),
        ("fraction", np.array([1.9, 0, 0, 0], dtype=np.float64)),
    ):
        mutated = MinHash(num_perm=4, seed=1)
        mutated.hashvalues = lanes
        try:
            minhash_pack(mutated)
        except ValueError:
            pass
        else:
            raise AssertionError(f"pack accepted {label} lane by wrapping it")
    # ``__setstate__`` refuses the same wide lane and a num_perm
    # that does not describe the restored lanes.
    state = dict(good.__getstate__())
    state["hashvalues"] = np.array([2**32, 0, 0, 0], dtype=np.uint64)
    restored = MinHash.__new__(MinHash)
    try:
        restored.__setstate__(state)
    except ValueError:
        pass
    else:
        raise AssertionError("__setstate__ accepted a 2**32 lane pack would wrap")
    state = dict(good.__getstate__())
    state["hashvalues"] = np.array([1, 2], dtype=np.uint64)
    restored = MinHash.__new__(MinHash)
    try:
        restored.__setstate__(state)  # type: ignore[arg-type]
    except ValueError:
        pass
    else:
        raise AssertionError("__setstate__ accepted num_perm/lane-count mismatch")
    # Seeds: bool/fractional/out-of-range refused at construction.
    for bad_seed in (True, 1.5, -1, 2**32):
        try:
            MinHash(num_perm=4, seed=bad_seed)  # ty: ignore[invalid-argument-type]
        except ValueError:
            pass
        else:
            raise AssertionError(f"MinHash accepted seed {bad_seed!r}")
    seeded = MinHash(num_perm=4, seed=np.int64(7))  # ty: ignore[invalid-argument-type]
    seeded.update(b"lanes")
    twin = MinHash(num_perm=4, seed=7)
    twin.update(b"lanes")
    assert (
        seeded.digest().tolist() == twin.digest().tolist()
    ), "np.int64 seed must draw the same lanes as the Python int seed"
    # numpy scalar lanes score exactly like their Python twins.
    assert (
        score_hybrid(np.float64(0.5), 50.0) == score_hybrid(0.5, 50.0) == 50.0
    ), "np.float64 jaccard lane must score like the Python float"
    assert score_hybrid(np.float32(0.5), 50.0) == 50.0, (  # ty: ignore[invalid-argument-type]
        "np.float32 lane must score like 0.5"
    )
    assert score_hybrid(np.int64(1), 100) == 100.0, (  # ty: ignore[invalid-argument-type]
        "np.int64 lane must snap to the perfect score"
    )
    for bad in (np.bool_(True),):
        try:
            score_hybrid(bad, 50.0)  # ty: ignore[invalid-argument-type]
        except ValueError:
            pass
        else:
            raise AssertionError("score_hybrid accepted a numpy bool")
    numpy_cfg = {
        "num_blocks": np.int64(3),
        "num_edges": np.int64(2),
        "block_sizes": [1, np.int64(2), 1],
    }
    python_cfg = {"num_blocks": 3, "num_edges": 2, "block_sizes": [1, 2, 1]}
    assert cfg_similarity(numpy_cfg, python_cfg) == 1.0, "numpy CFG counts must score like ints"
    try:
        cfg_similarity(
            {"num_blocks": np.bool_(True), "num_edges": 0, "block_sizes": [1]}, python_cfg
        )
    except ValueError:
        pass
    else:
        raise AssertionError("cfg_similarity accepted a numpy bool count")


def test_raw_find_jaccards_chunk_independent_and_bit_exact() -> None:
    """Raw-token find lanes are chunk-independent and bit-exact vs scalar.

    Every candidate must be scored exactly once, in candidate order,
    at chunk sizes 1, 3 (short final batch over 23 rows) and the
    default; each surviving Jaccard must equal scalar
    ``minhash_jaccard`` over the raw-token fingerprint, compared as
    raw float64 bits.  Non-vacuity: at least one interior lane below
    1.0 and the exact-text lane at 1.0, so a collapsed corpus (all
    1.0 or all 0.0) fails instead of passing over no work.  A
    threshold above every score must keep none, pinning the
    ``jaccard >= threshold`` cut on the raw path.
    """
    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl import core as core_module
    from resembl.core import (
        _find_candidate_raw_jaccards,
        code_create_minhash,
        snippet_add_batch,
        snippet_prepare,
    )
    from resembl.models import Snippet, minhash_jaccard, minhash_pack

    query = "MOV EAX, 999\nMOV EBX, 2\nADD EAX, EBX\nRET"
    codes = [f"MOV EAX, {i}\nMOV EBX, 2\nADD EAX, EBX\nRET" for i in range(22)] + [query]
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        prepared = []
        for index, code in enumerate(codes):
            item = snippet_prepare(f"raw_{index}", code, 3, 128)
            assert item is not None
            prepared.append(item)
        snippet_add_batch(session, prepared)
        session.commit()
        candidates = list(session.exec(select(Snippet.checksum)).all())
        assert len(candidates) == len(codes), "fixture rows missing; check would be vacuous"
        expected_by_checksum = {}
        query_packed = minhash_pack(code_create_minhash(query, False, ngram_size=3, num_perm=128))
        for row in session.exec(select(Snippet)).all():
            stored = minhash_pack(code_create_minhash(row.code, False, ngram_size=3, num_perm=128))
            expected_by_checksum[row.checksum] = minhash_jaccard(query_packed, stored)
        expected = [expected_by_checksum[key] for key in candidates]
        assert any(
            0.0 < value < 1.0 for value in expected
        ), "no interior expected lane; raw parity would be vacuous"
        assert 1.0 in expected, "exact-text lane missing; raw parity would be vacuous"
        original: int = core_module._FIND_RAW_CANDIDATE_CHUNK  # pylint: disable=protected-access
        try:
            for chunk_size in (1, 3, original):
                # pylint: disable=protected-access
                core_module._FIND_RAW_CANDIDATE_CHUNK = chunk_size
                keys, jaccards = _find_candidate_raw_jaccards(
                    session, candidates, query, 0.0, 3, 128
                )
                assert keys == candidates, (
                    f"chunk_size={chunk_size}: raw keys dropped/duplicated/reordered "
                    f"({len(keys)} of {len(candidates)} kept)"
                )
                assert _float_bits(jaccards) == _float_bits(
                    expected
                ), f"chunk_size={chunk_size}: raw jaccard lanes diverged from scalar bits"
            # Threshold cut: 1.0 keeps only the exact-text lane.
            core_module._FIND_RAW_CANDIDATE_CHUNK = 3  # pylint: disable=protected-access
            keys, jaccards = _find_candidate_raw_jaccards(session, candidates, query, 1.0, 3, 128)
            assert _float_bits(jaccards) == _float_bits(
                [1.0]
            ), "threshold=1.0 must keep exactly the exact-text lane"
            assert len(keys) == 1 and expected_by_checksum[keys[0]] == 1.0
        finally:
            # Restore the shipped chunk size whatever the checks above did.
            # pylint: disable-next=protected-access
            core_module._FIND_RAW_CANDIDATE_CHUNK = original


def test_normalized_find_jaccards_chunk_independent_and_bit_exact() -> None:
    """Normalized find lanes are chunk-independent and bit-exact vs scalar.

    Mirrors the raw-token pin for the normalized twin
    (:func:`resembl.core._find_candidate_jaccards`): every scorable
    candidate must be scored exactly once, in candidate order, at
    chunk sizes 1, 5 (short final batch over 23 rows, drops inside
    chunks) and the default; each surviving Jaccard must equal scalar
    ``minhash_jaccard`` over the stored fingerprint, compared as raw
    float64 bits.  Drops are seeded inside the chunked range: a
    corrupt blob (bad magic), a stale-permutation blob and a vanished
    checksum (no row) must leave the lanes without them, at every
    chunk size, so a chunk-boundary leak (scoring a row against the
    wrong key or a spare lane) fails.  Non-vacuity: fingerprints
    distinct and at least one interior lane below 1.0 plus the
    exact-text lane at 1.0, so a collapsed corpus fails.
    """
    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl import core as core_module
    from resembl.core import (
        _find_candidate_jaccards,
        code_create_minhash,
        snippet_add_batch,
        snippet_prepare,
    )
    from resembl.models import Snippet, minhash_jaccard, minhash_pack

    codes = [
        "\n".join(
            [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
            + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
            + [f"extra_{i} eax"]
        )
        for i in range(23)
    ]
    query = codes[0]
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        prepared = []
        for index, code in enumerate(codes):
            item = snippet_prepare(f"norm_{index}", code, 3, 128)
            assert item is not None
            prepared.append(item)
        snippet_add_batch(session, prepared)
        session.commit()
        rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        assert len(rows) == len(codes), "fixture rows missing; check would be vacuous"
        query_packed = minhash_pack(code_create_minhash(query, ngram_size=3, num_perm=128))
        candidates = [row.checksum for row in rows]
        corrupt_key, stale_key = candidates[2], candidates[6]
        rows_by_key = {row.checksum: row for row in rows}
        rows_by_key[corrupt_key].minhash = b"not-a-packed-fingerprint"
        stale_obj = code_create_minhash(codes[6], ngram_size=3, num_perm=64)
        rows_by_key[stale_key].minhash = minhash_pack(stale_obj)
        session.add(rows_by_key[corrupt_key])
        session.add(rows_by_key[stale_key])
        session.commit()
        vanished = "0" * 64
        assert vanished not in candidates
        ordered = [*candidates[:4], vanished, *candidates[4:]]
        dropped = {corrupt_key, stale_key, vanished}
        expected_keys = [key for key in ordered if key not in dropped]
        expected_by_key = {}
        for row in session.exec(select(Snippet)).all():
            if row.checksum in dropped:
                continue
            expected_by_key[row.checksum] = minhash_jaccard(query_packed, row.minhash)
        expected = [expected_by_key[key] for key in expected_keys]
        assert len(expected) == len(codes) - 2, "drop fixture shrank the wrong rows"
        assert any(0.0 < value < 1.0 for value in expected), "no interior expected lane"
        assert 1.0 in expected, "exact-text lane missing; check would be vacuous"
        assert (
            len({expected_by_key[key] for key in expected_keys}) > 5
        ), "expected lanes collapsed; bit parity would be vacuous"
        original: int = core_module._FIND_CANDIDATE_CHUNK  # pylint: disable=protected-access
        try:
            for chunk_size in (1, 5, original):
                core_module._FIND_CANDIDATE_CHUNK = chunk_size  # pylint: disable=protected-access
                keys, jaccards = _find_candidate_jaccards(session, ordered, query_packed, 128)
                assert keys == expected_keys, (
                    f"chunk_size={chunk_size}: normalized keys dropped/duplicated/"
                    f"reordered or leaked a corrupt/stale/vanished candidate "
                    f"({len(keys)} kept, {len(expected_keys)} expected)"
                )
                assert _float_bits(jaccards) == _float_bits(
                    expected
                ), f"chunk_size={chunk_size}: normalized jaccard lanes diverged from scalar bits"
        finally:
            core_module._FIND_CANDIDATE_CHUNK = original  # pylint: disable=protected-access


def test_banded_reindex_matches_one_thread_bytes_every_job_once() -> None:
    """Process-pool banded reindex equals one-thread bytes, every job once.

    Pre-fills destinations with noise over odd shapes (11 rows at
    ``batch_size=5``; 3 rows at ``batch_size=2, jobs=8``), then
    reindexes with ``jobs>1`` through a counting inline executor
    (each submitted batch runs ``_reindex_prepare`` on the submitting
    thread, so batches are recorded in submission order).  Every
    batch of ``ceil(rows / batch_size)`` must be submitted exactly
    once, in keyset row order, and every stored blob must equal the
    sequential recomputation byte-for-byte: an unwritten row keeps
    its noise, a band starting one row late writes the wrong
    fingerprint, a dropped short tail stays noise, and a silent
    sequential fallback submits nothing and fails the count.
    """
    import concurrent.futures
    import json

    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl.core import _reindex_prepare, db_reindex, snippet_prepare
    from resembl.models import Snippet
    from resembl.scoring import code_create_minhash, minhash_pack

    class _InlineCountingExecutor(concurrent.futures.ProcessPoolExecutor):
        """Pool stand-in: runs submits inline; records each job's args once."""

        # pylint: disable=arguments-differ,super-init-not-called,unused-argument
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.submitted: list[object] = []

        def submit(
            self,
            fn: Callable[..., object],
            *args: object,
            **kwargs: object,
        ) -> concurrent.futures.Future:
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

    for num_rows, batch_size, jobs in ((11, 5, 2), (3, 2, 8)):
        # Distinct token streams (a bare immediate normalizes away, which
        # would collapse every expected blob to one and vacate the byte
        # compare): vary the instruction tail per row like the normalized
        # fixture above.
        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 7 + 3)}" for j in range(12)]
                + [f"op_{i % 11} reg{j}" for j in range(i % 13)]
                + [f"extra_{i} eax"]
            )
            for i in range(num_rows)
        ]
        expected_by_code = {code: minhash_pack(code_create_minhash(code)) for code in codes}
        assert (
            len(set(expected_by_code.values())) == num_rows
        ), "distinctness: expected blobs collapsed; byte compare would be vacuous"
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            noise = b"noise-not-a-fingerprint"
            expected: dict[str, bytes] = {}
            for index, code in enumerate(codes):
                item = snippet_prepare(f"band_{index}", code, 3)
                assert item is not None
                checksum, name, stored_code, _mh = item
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
                expected[checksum] = expected_by_code[code]
            session.commit()
            ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
            seq_codes = [row.code for row in ordered_rows]
            seq_blobs = _reindex_prepare((seq_codes, 3, 128))
            assert seq_blobs == [
                expected[row.checksum] for row in ordered_rows
            ], "sequential worker already diverges; banded check would be vacuous"
            counting = _InlineCountingExecutor()
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, _c=counting, **k: _c,
            ):
                result = db_reindex(session, batch_size=batch_size, jobs=jobs)
            assert result.get("error") is None, f"banded reindex failed: {result}"
            assert (
                result["num_reindexed"] == num_rows
            ), f"rows={num_rows}: every row must be reindexed exactly once"
            expected_batches = -(-num_rows // batch_size)
            assert len(counting.submitted) == expected_batches, (
                f"rows={num_rows} batch_size={batch_size} jobs={jobs}: "
                f"{len(counting.submitted)} batches submitted, {expected_batches} "
                "expected (silent fallback or dropped/duplicated job)"
            )
            submitted_codes: list[str] = []
            for job in counting.submitted:
                assert isinstance(job, tuple) and len(job) == 3, f"malformed job: {job!r}"
                job_codes = job[0]
                assert isinstance(job_codes, list)
                submitted_codes.extend(job_codes)
            assert (
                submitted_codes == seq_codes
            ), f"rows={num_rows}: banded jobs not in row order or not every row once"
            session.expire_all()
            stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
            assert stored == expected, (
                f"rows={num_rows} batch_size={batch_size} jobs={jobs}: "
                "banded bytes differ from sequential (noise left = unwritten row)"
            )
            assert noise not in stored.values(), "noise survived: a row was never written"


def test_banded_import_matches_one_thread_bytes_every_job_once() -> None:
    """Banded ``import --jobs > 1`` equals ``--jobs 0`` bytes, every job once.

    Drives the real ``import`` entry point twice over one directory:
    ``--jobs 0`` (the one-thread reference) and ``--jobs 4`` through a
    recording fake pool whose ``wait`` finishes the latest pending
    future first on every call -- completion order reversed inside
    each submission window, refills included -- while ``submit`` runs
    the real ``_import_prepare_file`` worker.  Every stored row
    (checksum, names in order, code, MinHash bytes) must equal the
    one-thread snapshot byte-for-byte, and every file must be
    submitted exactly once in sorted order, so a consumer applying
    completions instead of the submission-order ready prefix, a
    refill that skipped or repeated a file, or a silent sequential
    fallback (nothing submitted) fails instead of comparing the
    one-thread code with itself.  The duplicate pair straddles the
    in-flight window (``max(jobs * 4, 16)`` = 16 at jobs=4): the twin
    of file 0 sits at index 16, so its alias merge lands in a later
    window than its first copy -- a reversed consumer would record
    the merged names twin-first.
    """
    import json as _json
    import os
    import tempfile
    from collections import deque
    from collections.abc import Collection
    from concurrent.futures import FIRST_COMPLETED, Future

    from sqlalchemy.orm import Session as _OrmSession
    from sqlmodel import Session as _Session
    from sqlmodel import create_engine as _create_engine
    from sqlmodel import text as _text

    from resembl import cli as cli_module
    from resembl import database as database_module

    class _LatestFirstPool:
        """Holds work pending; the patched ``wait`` finishes the newest first."""

        def __init__(self) -> None:
            self.pending: deque[
                tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
            ] = deque()
            self.submitted: list[tuple[str, int, int]] = []

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def submit(
            self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
        ) -> Future:
            future: Future = Future()
            self.pending.append((future, fn, arg))
            self.submitted.append(arg)
            return future

    pools: list[_LatestFirstPool] = []
    finished: list[str] = []

    def make_pool(*_args: object, **_kwargs: object) -> _LatestFirstPool:
        pools.append(_LatestFirstPool())
        return pools[-1]

    def wait_latest(
        futures: Collection[Future], return_when: str
    ) -> tuple[set[Future], set[Future]]:
        assert return_when == FIRST_COMPLETED, "import must wait for the first completion"
        assert len(pools) == 1, "import must open exactly one pool"
        waiting = [entry for entry in pools[0].pending if entry[0] in futures]
        assert waiting, "import waited with nothing in flight"
        entry = next(e for e in reversed(waiting) if not e[0].done())
        future, fn, arg = entry
        future.set_result(fn(arg))
        finished.append(os.path.basename(arg[0]))
        done = {e[0] for e in waiting if e[0].done()}
        return done, {e[0] for e in waiting} - done

    def snapshot(db_path: str) -> list[tuple[str, tuple[str, ...], str, bytes]]:
        engine = _create_engine(f"sqlite:///{db_path}")
        try:
            with _Session(engine) as session:
                rows = _OrmSession.execute(
                    session,
                    _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                ).all()
        finally:
            engine.dispose()
        return [(r[0], tuple(_json.loads(r[1])), r[2], bytes(r[3])) for r in rows]

    def run_import(db_path: str, jobs: int, src: str, *, parallel: bool) -> None:
        """Drive the real ``import_cmd`` against *db_path* with patched pool seams."""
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
            with patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{db_path}"}):
                # The Typer callback would normally open the database and
                # bind ``state.session``; drive that seam directly so the
                # real command body below runs unchanged.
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
        src = os.path.join(tmp, "src")
        os.makedirs(src)
        num_files = 21  # window is 16 at jobs=4: forces refills
        bodies = [
            f"MOV EAX, {i}\nPUSH EBX\nADD EAX, EBX\nMOV ECX, {i % 5}\nRET\n"
            for i in range(num_files)
        ]
        bodies[0] = "MOV EAX, 700001\nPUSH EBX\nADD EAX, 1\nRET\n"
        # File 16 twins file 0: same normalized tokens (comment padding),
        # so snippet_add_batch aliases the second name onto file 0's row.
        bodies[16] = bodies[0] + "; pad\n" * 64
        paths: list[str] = []
        for index, body in enumerate(bodies):
            path = os.path.join(src, f"s{index:02d}.asm")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body)
            paths.append(path)
        # Non-vacuity: every non-twin body fingerprints distinctly, or a
        # dropped/duplicated job could hide behind a collapsed corpus.
        from resembl.cli import _import_prepare_file

        prepared = [_import_prepare_file((path, 3, 128)) for path in paths]
        assert all(item is not None for item in prepared), "fixture file rejected; vacuous"
        checksums = [item[0] for item in prepared if item is not None]
        assert checksums[16] == checksums[0], "twin must alias file 0"
        assert len(set(checksums)) == num_files - 1, "fixture checksums collapsed; vacuous"

        seq_db = os.path.join(tmp, "seq.db")
        run_import(seq_db, 0, src, parallel=False)
        expected = snapshot(seq_db)
        assert len(expected) == num_files - 1, "sequential reference row count drifted"

        par_db = os.path.join(tmp, "par.db")
        run_import(par_db, 4, src, parallel=True)

        assert len(pools) == 1, "banded import must open exactly one pool"
        submitted_paths = [arg[0] for arg in pools[0].submitted]
        assert submitted_paths == sorted(paths), (
            "banded import submitted files other than exactly once in order "
            f"({len(submitted_paths)} submitted, {len(paths)} expected)"
        )
        assert finished and finished != sorted(
            os.path.basename(p) for p in paths
        ), "fake pool never reordered completions; ordering check would be vacuous"
        stored = snapshot(par_db)
        assert stored == expected, (
            "banded import bytes diverged from the one-thread run "
            "(row order, alias merge or a stored lane differs)"
        )
        twin_names = next(names for _c, names, _code, _mh in stored if "s00" in names)
        assert twin_names == ("s00", "s16"), f"alias merge order flipped: {twin_names}"


def test_banded_reindex_at_cap_applies_bands_in_submission_order() -> None:
    """Cap-reaching reindex bands apply in submission, not completion, order.

    13 rows at ``batch_size=2, jobs=2`` submit 7 bands against an
    in-flight cap of ``2 * jobs == 4``, so the in-loop drain branch
    runs (the shorter shapes drain only after the submit loop).  The
    fake pool holds every band pending and runs a band only when its
    ``result()`` is first asked for -- later bands first -- so its
    completion order is the reverse of submission order within each
    window.  Production must still apply band *i*'s blobs to batch
    *i*'s rows: consuming completions (``as_completed``-style) here
    writes one band's fingerprint onto another band's rows, which the
    inline counting executor in the sibling pin -- completing every
    band at submit time, in order -- cannot catch.  Destinations are
    pre-filled with noise, so an unwritten or misapplied row shows as
    wrong bytes; every band must also be submitted exactly once in
    keyset row order, and the pool must have been built once at
    ``jobs=2``, so a silent sequential fallback fails instead of
    comparing one-thread code with itself.
    """
    import concurrent.futures
    import json

    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl.core import _reindex_prepare, db_reindex, snippet_prepare
    from resembl.models import Snippet
    from resembl.scoring import code_create_minhash, minhash_pack

    class _ReverseCompletionFuture(concurrent.futures.Future):
        """Future that finishes later siblings before answering its own result."""

        def __init__(self, pool: _ReverseCompletionPool, index: int) -> None:
            super().__init__()
            self._pool = pool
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
            """Finish every band up to *index*, newest first (reverse completion)."""
            for entry in range(len(self.pending) - 1, index - 1, -1):
                self.finish_one(entry)

        def shutdown(self, wait: bool = True, **kwargs: object) -> None:
            return None

        # pylint: enable=arguments-differ,super-init-not-called,unused-argument

    num_rows, batch_size, jobs = 13, 2, 2
    assert -(-num_rows // batch_size) >= 2 * jobs, "fixture never reaches the in-flight cap"
    codes = [
        "\n".join(
            [f"mov eax, {j % (i % 7 + 3)}" for j in range(12)]
            + [f"op_{i % 11} reg{j}" for j in range(i % 13)]
            + [f"extra_{i} eax"]
        )
        for i in range(num_rows)
    ]
    expected_by_code = {code: minhash_pack(code_create_minhash(code)) for code in codes}
    assert (
        len(set(expected_by_code.values())) == num_rows
    ), "distinctness: expected blobs collapsed; byte compare would be vacuous"
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        noise = b"noise-not-a-fingerprint"
        expected: dict[str, bytes] = {}
        for index, code in enumerate(codes):
            item = snippet_prepare(f"cap_{index}", code, 3)
            assert item is not None
            checksum, name, stored_code, _mh = item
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
            expected[checksum] = expected_by_code[code]
        session.commit()
        ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        seq_codes = [row.code for row in ordered_rows]
        assert _reindex_prepare((seq_codes, 3, 128)) == [
            expected[row.checksum] for row in ordered_rows
        ], "sequential worker already diverges; cap check would be vacuous"
        pool = _ReverseCompletionPool(max_workers=jobs)
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, **k: pool,
        ):
            result = db_reindex(session, batch_size=batch_size, jobs=jobs)
        assert result.get("error") is None, f"cap-shaped reindex failed: {result}"
        assert pool.requested_workers == jobs, (
            f"pool built at max_workers={pool.requested_workers!r}, want {jobs}; "
            "the banded shape named here never ran"
        )
        assert result["num_reindexed"] == num_rows, "every row must be reindexed exactly once"
        expected_batches = -(-num_rows // batch_size)
        assert len(pool.submitted) == expected_batches, (
            f"{len(pool.submitted)} batches submitted, {expected_batches} expected "
            "(silent fallback or dropped/duplicated job)"
        )
        submitted_codes: list[str] = []
        for job in pool.submitted:
            assert isinstance(job, tuple) and len(job) == 3, f"malformed job: {job!r}"
            job_codes = job[0]
            assert isinstance(job_codes, list)
            submitted_codes.extend(job_codes)
        assert submitted_codes == seq_codes, "bands not submitted in row order / not every row once"
        assert pool.finished and pool.finished != sorted(pool.finished), (
            "fake pool finished bands in submission order; completion-order "
            "fault would pass undetected"
        )
        session.expire_all()
        stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        assert stored == expected, (
            "banded bytes differ from sequential at the in-flight cap "
            "(completions applied instead of submission order, or noise left)"
        )
        assert noise not in stored.values(), "noise survived: a row was never written"


def test_minhash_batch_fold_matches_scalar_packed_bytes() -> None:
    """Batch fold equals scalar ``code_create_minhash`` packed bytes.

    ``code_create_minhash_batch`` is the batch the raw find path and
    reindex fold snippets through; its docstring promises exactly the
    scalar fingerprints.  The ``tests/`` parity suite pins that fold,
    but this shipped check -- the one verifiable from an installed
    wheel, where ``tests/`` is absent -- pinned only single-snippet
    folds and ``update_batch`` passes, so a batch row dropped,
    duplicated or reordered in the batch loop passed every shipped
    pin while the raw scores diverged from the scalar ones.  Packed
    bytes are compared
    lane-for-lane (never through a reducing Jaccard), positionally:
    a duplicate snippet must land on both of its rows and the empty
    snippet on the sentinel lanes.  Shapes cover the empty batch,
    the empty snippet, a sub-ngram short snippet, and weight-1
    (``nop``), weight-2 (unknown mnemonics) and weight-3 (``cpuid``)
    shingles at a non-dyadic width (97) and the default 128.
    Non-vacuity: distinct rows stay distinct, reversing the batch
    moves a lane, and each weighted snippet differs from its
    weight-1 twin, so the weighted rows are live lanes beside the
    weight-1 rows (the weight expansion is shared with the scalar
    path; a fault there moves both sides equally and is pinned by
    the golden lanes, not here).
    """
    from resembl.scoring import (
        _shingle_weight_tokens,
        code_create_minhash,
        code_create_minhash_batch,
        code_tokenize,
        minhash_pack,
    )

    snippets = [
        "",
        "MOV EAX, 1",
        "nop nop nop",
        "cpuid cpuid cpuid",
        "foo bar baz",
        "mov eax, ebx\nmov ecx, edx\nadd eax, 1",
        "x",
        "MOV EAX, 1",
        "push eax\npop ebx\ncpuid\nnop nop nop\nfoo bar baz\nmov eax, 1",
    ]
    # Every shingle weight is present in the fixture, or a weighted
    # row would silently collapse onto a weight-1 lane.
    weights = {
        _shingle_weight_tokens(tuple(tokens[i : i + 3]))
        for snippet in snippets
        for tokens in (code_tokenize(snippet, True),)
        for i in range(len(tokens) - 2)
    }
    assert weights == {1, 2, 3}, f"fixture lost a shingle weight lane: {sorted(weights)}"
    assert not code_create_minhash_batch(
        [], normalize=True, ngram_size=3, num_perm=97
    ), "empty batch must fold to no rows"

    for normalize in (True, False):
        for num_perm in (97, 128):
            expected = [
                minhash_pack(
                    code_create_minhash(snippet, normalize, ngram_size=3, num_perm=num_perm)
                )
                for snippet in snippets
            ]
            assert len(set(expected)) == len(expected) - 1, (
                f"normalize={normalize} num_perm={num_perm}: fixture rows collapsed "
                "beyond the one intentional duplicate; check would be vacuous"
            )
            assert expected[1] == expected[7], "intentional duplicate row lost its twin lane"
            got = [
                minhash_pack(obj)
                for obj in code_create_minhash_batch(
                    snippets, normalize=normalize, ngram_size=3, num_perm=num_perm
                )
            ]
            assert got == expected, (
                f"normalize={normalize} num_perm={num_perm}: batch packed lanes "
                "diverged from scalar code_create_minhash (dropped, duplicated, "
                "reordered row in the batch loop)"
            )
            assert got[::-1] != got, (
                f"normalize={normalize} num_perm={num_perm}: reversed batch still "
                "matches; positional check would be vacuous"
            )
    # Weighted lanes are not weight-1 lanes in disguise: each weighted
    # snippet differs from the all-common twin at the same width.
    common = minhash_pack(code_create_minhash("nop nop nop", True, ngram_size=3, num_perm=97))
    for weighted in ("foo bar baz", "cpuid cpuid cpuid"):
        assert (
            minhash_pack(code_create_minhash(weighted, True, ngram_size=3, num_perm=97)) != common
        ), f"weighted fixture {weighted!r} collapsed onto its weight-1 twin"


def _packed_lanes(values: list[int]) -> bytes:
    """Pack integer lanes in the compact ``RMLH`` format the batch reads."""
    return b"RMLH" + struct.pack(">I", len(values)) + struct.pack(f">{len(values)}I", *values)


def test_jaccard_batch_lanes_match_scalar_bits_on_tied_lanes() -> None:
    """Batch Jaccard lanes equal scalar bits where lanes tie.

    Uniform random lanes almost never tie, so every count is 0 (or the
    full self-match): a float32 or reassociated lane form would still
    match those endpoints bit-for-bit.  Small-domain lanes (values
    0..3) force partial ties, so counts land strictly between 0 and
    ``perm`` at an odd permutation count -- the interior lanes where
    such a fault changes the float64 bits.  7 blobs at ``chunk_size=3``
    leaves a short final batch.  Oracle is the scalar
    ``minhash_jaccard`` path, compared lane-by-lane as raw float64
    bits, never through a reducing checksum that would hide a lane.
    """
    import numpy as np

    from resembl.models import minhash_jaccard, minhash_jaccard_batch

    perm = 97
    rng = random.Random(11)
    query_values = [rng.randrange(4) for _ in range(perm)]
    blobs = [_packed_lanes([rng.randrange(4) for _ in range(perm)]) for _ in range(6)]
    blobs[0] = _packed_lanes(query_values)
    # A lane that ties nowhere (every value shifted): the 0.0 endpoint.
    blobs.append(_packed_lanes([(value % 4 + 1) % 4 for value in query_values]))
    query = blobs[0]
    expected = [minhash_jaccard(query, blob) for blob in blobs]
    assert (
        expected[0] == 1.0 and expected[-1] == 0.0
    ), "endpoint lanes missing; check would be vacuous"
    interior = [value for value in expected if 0.0 < value < 1.0]
    assert len(interior) >= 5, f"tied lanes gave no interior counts: {expected}"
    assert len(set(interior)) > 1, f"interior lanes collapsed to one count: {expected}"
    for index, want in enumerate(expected):
        count = round(want * perm)
        assert _float_bits([want]) == _float_bits(
            [float(Fraction(count, perm))]
        ), f"lane {index}: scalar reference is not the exact rational count/perm"
    # Non-vacuity: a float32 lane must differ on at least one lane, or
    # the bit compare below could not catch a cheaper lane form.
    float32_lanes = [
        float(np.float32(count) / np.float32(perm))
        for count in (round(value * perm) for value in expected)
    ]
    assert _float_bits(float32_lanes) != _float_bits(
        expected
    ), "float32 lanes already match scalar bits; bit check would be vacuous"
    batch = minhash_jaccard_batch(query, blobs, chunk_size=3)
    assert _float_bits(batch) == _float_bits(
        expected
    ), "batch jaccard lanes diverged from scalar bits (tied/short-final chunk)"


def test_similarity_estimate_lanes_match_exact_rational_mean() -> None:
    """Pairwise-lane average similarity equals the exact rational mean.

    ``_similarity_estimate`` counts equal lanes over all pairs in
    NumPy lanes and divides once; the reference sums the same integer
    counts per pair and divides via :class:`Fraction`, so a float lane
    summing per-pair floats (a blocked/pairwise float reduction, whose
    last bit depends on the build) fails at this non-dyadic count.
    Bit comparison, not a tolerance: the mean is contractually exact.
    Rows are hand-built lanes at 100 permutations (non-power-of-two, so
    per-pair values are non-dyadic) with interior and zero pairs, so
    the fixture needs no corpus.  All rows fit the sample, so the
    seeded sampling draw never decides which rows are compared.
    """
    import json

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
    pair_counts = [
        sum(1 for a, b in zip(rows[i], rows[j], strict=True) if a == b)
        for i in range(len(rows))
        for j in range(i + 1, len(rows))
    ]
    assert any(
        0 < count < perm for count in pair_counts
    ), "no interior pair; exact-mean check would be vacuous"
    assert any(
        count == 0 for count in pair_counts
    ), "no zero pair; the zero lane of the mean is untested"
    pair_values = [count / perm for count in pair_counts]
    expected = float(Fraction(sum(pair_counts), perm * len(pair_counts)))
    assert 0.0 < expected < 1.0, "exact mean is not interior; check would be vacuous"
    # The reassociated float mean must not already equal the exact
    # mean over this fixture, or the bit check below could not catch
    # a float-lane regression.
    naive = sum(pair_values) / len(pair_values)
    assert _float_bits([naive]) != _float_bits(
        [expected]
    ), "naive float mean already equals the exact mean; bit check would be vacuous"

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
    assert sampled == len(rows), "fixture rows missing from the estimate sample"
    assert result is not None
    assert _float_bits([result]) == _float_bits(
        [expected]
    ), "similarity lanes diverged from the exact rational mean bits"


def test_similarity_estimate_mixed_sample_skips_corrupt_and_stale_lanes() -> None:
    """Mixed-sample similarity lanes equal the genuine-lane rational mean.

    The clean-sample pin above has no dropped lane: a fault in the
    drop-before-join cut (scoring a corrupt blob's bytes, or a
    stale-permutation row, as a spare lane) would move the joined
    lanes' mean while that pin still passes.  Here genuine
    perm-100 lanes sit beside a corrupt blob and a stale perm-7 blob
    (checksummed last, so checksum order puts both drops after the
    genuine rows); the reference is the exact rational mean over the
    genuine rows only, compared as raw float64 bits, and the sampled
    count must name only those rows.  Non-vacuity: the naive float
    mean over the genuine pairs differs in the last bit, and the
    mean including the stale row as a seventh lane's row differs, so
    neither a float-lane form nor a scored-stale form can pass.
    """
    import json

    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import _similarity_estimate
    from resembl.models import Snippet

    perm = 100
    rng = random.Random(11)
    rows = [[rng.randrange(4) for _ in range(perm)] for _ in range(10)]
    # A shifted copy of the first row ties nowhere against it: the
    # zero pair the clean pin also carries, forced by construction.
    rows.append([(value % 4 + 1) % 4 for value in rows[0]])
    pair_counts = [
        sum(1 for a, b in zip(rows[i], rows[j], strict=True) if a == b)
        for i in range(len(rows))
        for j in range(i + 1, len(rows))
    ]
    assert any(
        0 < count < perm for count in pair_counts
    ), "no interior pair; mixed-sample check would be vacuous"
    assert any(
        count == 0 for count in pair_counts
    ), "no zero pair; mixed-sample check would be vacuous"
    expected = float(Fraction(sum(pair_counts), perm * len(pair_counts)))
    naive = sum(count / perm for count in pair_counts) / len(pair_counts)
    assert _float_bits([naive]) != _float_bits(
        [expected]
    ), "naive float mean already equals the exact mean; mixed-sample bit check would be vacuous"
    # Scoring the stale row (7 lanes of zeros) as a genuine lane
    # would move the mean: its pairs against the genuine rows add
    # counts the genuine-only mean does not carry.
    stale_row = [0] * 7
    stale_counts = [
        sum(1 for a, b in zip(row[:7], stale_row, strict=True) if a == b) for row in rows
    ]
    with_stale = float(
        Fraction(sum(pair_counts) + sum(stale_counts), perm * (len(pair_counts) + len(rows)))
    )
    assert _float_bits([with_stale]) != _float_bits(
        [expected]
    ), "scoring the stale lane would not move the mean; drop check would be vacuous"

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
        session.add(
            Snippet(
                checksum="e" * 64,
                names=json.dumps(["stale"]),
                code="MOV EAX, 254",
                minhash=_packed_lanes(stale_row),
                tags="[]",
                collection=None,
            )
        )
        session.add(
            Snippet(
                checksum="f" * 64,
                names=json.dumps(["corrupt"]),
                code="MOV EAX, 255",
                minhash=b"not-packed",
                tags="[]",
                collection=None,
            )
        )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert sampled == len(rows), (
        f"sampled count {sampled} must name only the genuine lanes ({len(rows)}), "
        "not the corrupt/stale drops"
    )
    assert result is not None
    assert _float_bits([result]) == _float_bits(
        [expected]
    ), "mixed-sample similarity lanes diverged from the genuine-only exact rational mean"


def test_batch_refuses_malformed_candidate_in_later_chunk_like_scalar() -> None:
    """A malformed lane in chunk 2 refuses verbatim; no partial scores ship.

    The malformed pin above drives each bad blob as the sole lane (one
    chunk).  Production chunks at ``chunk_size`` candidates: a fault
    that scored and kept the first chunk, then raised (or, worse,
    returned the scored prefix) on the bad lane in the next chunk
    would pass the sole-lane pin while shipping partial scores.
    Genuine lanes fill chunk 1 (``chunk_size=2``), the long blob is
    the first lane of chunk 2, and the scalar refusal
    ``(type, message)`` must match verbatim -- a bare NumPy reshape
    error or a returned prefix both fail here.  The genuine lanes
    alone stay exact beside the refusal.
    """
    from resembl.scoring import minhash_jaccard, minhash_jaccard_batch

    query = _packed_lanes([10, 20, 30, 40])
    genuine = _packed_lanes([10, 99, 99, 99])
    long_blob = genuine + b"XX"

    def refusal(run: Callable[[], object]) -> tuple[str, str]:
        try:
            run()
        except ValueError as exc:
            return (type(exc).__name__, str(exc))
        raise AssertionError("malformed candidate in a later chunk was scored instead of refused")

    candidates = [genuine, genuine, long_blob, genuine]
    want = refusal(lambda: minhash_jaccard(query, long_blob))
    got = refusal(lambda: minhash_jaccard_batch(query, candidates, chunk_size=2))
    assert got == want, f"later-chunk batch refusal {got!r} diverged from scalar {want!r}"
    assert _float_bits(minhash_jaccard_batch(query, [genuine, genuine], chunk_size=2)) == (
        _float_bits([0.25, 0.25])
    ), "genuine first-chunk lanes beside the refusal must stay exact"


def test_packed_lane_forms_match_scalar_bits_at_uint32_extremes() -> None:
    """Packed lane forms equal scalar bits at ``0`` / ``2**32 - 1`` lanes.

    The tied-lane pins build lanes from values 0..3, so a lane form
    that narrowed the payload to a signed type (``>i4`` for ``>u4``)
    or renormalized an extreme lane passes every one while
    corrupting only fingerprints carrying ``2**32 - 1`` -- the empty
    fingerprint's sentinel lane, beside ``0`` the other boundary.
    Here query and candidate lanes are drawn from ``{0, 1, MAX-1,
    MAX}`` at a non-dyadic count (97), compared lane-by-lane as raw
    float64 bits (sign of zero included) against scalar
    ``minhash_jaccard`` for both the NumPy batch lanes and the
    ``MinHash.jaccard`` count lanes, never through a reducing ratio.
    A non-packed *query* must take the scalar fallback for the whole
    list with the scalar refusal verbatim (the candidate-side
    fallback is pinned by the malformed pin; the query gate is a
    separate branch).  ``_similarity_estimate`` keeps the majority
    width, so a stale perm-7 row checksummed
    first must drop against the genuine perm-100 width and the mean
    must equal the exact rational mean over the genuine lanes only
    -- the mixed pin puts its stale lane last, where a first-row
    fault (scoring at the stale width) cannot show.  Non-vacuity:
    interior lanes exist, the float32 division differs, and scoring
    the stale row at either width moves the mean.
    """
    import json

    import numpy as np
    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import _similarity_estimate
    from resembl.minhash import MinHash
    from resembl.models import Snippet
    from resembl.scoring import minhash_jaccard, minhash_jaccard_batch, minhash_pack

    max_lane = 2**32 - 1
    domain = [0, 1, max_lane - 1, max_lane]
    perm = 97
    rng = random.Random(20261211)
    query_row = [rng.choice(domain) for _ in range(perm)]
    rows = [[rng.choice(domain) for _ in range(perm)] for _ in range(6)]
    rows[0] = list(query_row)
    rows.append([max_lane if value != max_lane else 0 for value in query_row])
    blobs = [_packed_lanes(row) for row in rows]
    query = blobs[0]
    expected = [minhash_jaccard(query, blob) for blob in blobs]
    assert expected[0] == 1.0 and expected[-1] == 0.0, "endpoint extremes missing; check vacuous"
    assert any(0.0 < value < 1.0 for value in expected), f"no interior extreme lane: {expected}"
    assert len(set(blobs)) == len(blobs), "extreme lane rows collapsed; check would be vacuous"
    counts = [sum(1 for a, b in zip(query_row, row, strict=True) if a == b) for row in rows]
    float32_lane = float(np.float32(counts[1]) / np.float32(perm))
    assert _float_bits([float32_lane]) != _float_bits(
        [expected[1]]
    ), "float32 lane already matches scalar bits at the extremes; bit check would be vacuous"
    batch = minhash_jaccard_batch(query, blobs, chunk_size=3)
    assert _float_bits(batch) == _float_bits(
        expected
    ), "batch lanes diverged from scalar bits at uint32 extremes (short final chunk)"
    objects = [MinHash(num_perm=perm, seed=_MINHASH_SEED, hashvalues=row) for row in rows]
    packed_objects = [minhash_pack(obj) for obj in objects]
    assert packed_objects == blobs, "object packing diverged from hand-built extreme lanes"
    for index, obj in enumerate(objects):
        assert _float_bits([objects[0].jaccard(obj)]) == _float_bits(
            [expected[index]]
        ), f"lane {index}: object jaccard bits diverged at uint32 extremes"
    assert _float_bits([objects[0].jaccard(objects[-1])]) == _float_bits(
        [0.0]
    ), "zero extreme lane must be +0.0 on the object path"

    def refusal(run: Callable[[], object]) -> tuple[str, str]:
        try:
            run()
        except ValueError as exc:
            return (type(exc).__name__, str(exc))
        raise AssertionError("non-packed query was scored instead of refused")

    want = refusal(lambda: minhash_jaccard(b"not-packed", blobs[1]))
    got = refusal(lambda: minhash_jaccard_batch(b"not-packed", blobs[:2]))
    assert got == want, f"non-packed query batch refusal {got!r} diverged from scalar {want!r}"
    assert _float_bits(minhash_jaccard_batch(query, [blobs[1]])) == _float_bits(
        [expected[1]]
    ), "genuine lane beside the query refusal must stay exact"

    # Majority width for the pairwise lanes: stale perm-7
    # lane checksummed first, genuine perm-100 lanes after it.  Rows
    # sort by checksum in the small-database branch, so the stale row
    # is first only if checksums put it there -- ``"0" * 64`` below.
    sim_perm = 100
    sim_rng = random.Random(11)
    sim_rows = [[sim_rng.randrange(4) for _ in range(sim_perm)] for _ in range(10)]
    sim_rows.append([(value % 4 + 1) % 4 for value in sim_rows[0]])
    pair_counts = [
        sum(1 for a, b in zip(sim_rows[i], sim_rows[j], strict=True) if a == b)
        for i in range(len(sim_rows))
        for j in range(i + 1, len(sim_rows))
    ]
    assert any(0 < count < sim_perm for count in pair_counts), "no interior pair; check vacuous"
    assert any(count == 0 for count in pair_counts), "no zero pair; check vacuous"
    sim_expected = float(Fraction(sum(pair_counts), sim_perm * len(pair_counts)))
    naive = sum(count / sim_perm for count in pair_counts) / len(pair_counts)
    assert _float_bits([naive]) != _float_bits(
        [sim_expected]
    ), "naive float mean already equals the exact mean; first-lane check would be vacuous"
    stale_row = [0] * 7
    stale_counts = [
        sum(1 for a, b in zip(row[:7], stale_row, strict=True) if a == b) for row in sim_rows
    ]
    with_stale = float(
        Fraction(
            sum(pair_counts) + sum(stale_counts),
            sim_perm * (len(pair_counts) + len(sim_rows)),
        )
    )
    assert _float_bits([with_stale]) != _float_bits(
        [sim_expected]
    ), "scoring the stale first lane would not move the mean; drop check would be vacuous"
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            Snippet(
                checksum="0" * 64,
                names=json.dumps(["stale-first"]),
                code="MOV EAX, 253",
                minhash=_packed_lanes(stale_row),
                tags="[]",
                collection=None,
            )
        )
        for index, values in enumerate(sim_rows):
            session.add(
                Snippet(
                    checksum=f"{index + 1:064d}",
                    names=json.dumps([f"extreme_{index}"]),
                    code=f"MOV EAX, {index}",
                    minhash=_packed_lanes(values),
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert sampled == len(sim_rows), (
        f"sampled count {sampled} must name only the genuine lanes ({len(sim_rows)}), "
        "stale first lane must drop against the majority width"
    )
    assert result is not None
    assert _float_bits([result]) == _float_bits(
        [sim_expected]
    ), "first-lane similarity diverged from the genuine-only exact rational mean"


def test_optimal_param_lanes_match_scalar_fsum_reference() -> None:
    """Quadrature-lane banding winner equals the scalar ``fsum`` winner.

    ``optimal_param`` builds every candidate's FP/FN terms in NumPy
    lanes and reduces each candidate with ``math.fsum`` (not a BLAS
    matmul, whose reassociation is build-dependent); the reference
    below recomputes the same terms with a plain-Python scalar loop
    over the cached nodes/weights and keeps the first minimum in
    ``(b`` ascending, ``r`` ascending) order.  Cases include the
    documented near-tie flip (thresholds 9e-7 apart band differently)
    and the all-zero-weight tie, so a lane reassociation, a swapped
    FP/FN weight or a last-on-tie scan fails here from a wheel.
    Non-vacuity: swapping the weights must move the winner on the
    asymmetric case, or the pairing check could not catch it.
    """
    import math

    from resembl.minhash import _quad_nodes_weights, optimal_param

    nodes, weights = _quad_nodes_weights()
    node_list = nodes.tolist()
    weight_list = weights.tolist()

    def scalar_best(threshold: float, num_perm: int, w_fp: float, w_fn: float) -> tuple[int, int]:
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
        for b in range(1, num_perm + 1):
            for r in range(1, num_perm // b + 1):
                fp_inner, fn_inner = inners[r]
                fp_terms = [fp_factor[i] * (1.0 - fp_inner[i] ** b) for i in range(len(node_list))]
                fn_terms = [
                    fn_factor[i] * (1.0 - (1.0 - fn_inner[i] ** b)) for i in range(len(node_list))
                ]
                err = math.fsum(fp_terms) * w_fp + math.fsum(fn_terms) * w_fn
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
    )
    for threshold, num_perm, w_fp, w_fn in cases:
        want = scalar_best(threshold, num_perm, w_fp, w_fn)
        got = optimal_param(threshold, num_perm, w_fp, w_fn)
        assert got == want, (
            f"threshold={threshold} num_perm={num_perm} weights=({w_fp}, {w_fn}): "
            f"quadrature lanes picked {got}, scalar fsum reference picked {want}"
        )
    # The documented near-tie flip itself: each side keeps its winner.
    assert optimal_param(0.1406, 128, 0.5, 0.5) == (59, 2)
    assert optimal_param(0.1406009, 128, 0.5, 0.5) == (58, 2)
    # Exact tie (both weights zero): the first candidate wins.
    assert optimal_param(0.5, 128, 0.0, 0.0) == (1, 1)
    # Scale invariance at the float extremes: equal subnormal weights
    # are the equal-weight search (``fsum * 5e-324`` underflowed every
    # error to 0.0 and returned ``(1, 1)``), and a single-sided
    # subnormal weight is that side's one-sided search.
    assert optimal_param(0.5, 128, 5e-324, 5e-324) == optimal_param(0.5, 128, 0.5, 0.5)
    assert optimal_param(0.5, 128, 0.0, 5e-324) == optimal_param(0.5, 128, 0.0, 1.0)
    assert optimal_param(0.5, 128, 5e-324, 0.0) == optimal_param(0.5, 128, 1.0, 0.0)
    # Non-vacuity: swapping FP/FN weights moves this winner, so a
    # weight swap in the lane form cannot hide behind this fixture.
    assert scalar_best(0.37, 32, 0.9, 0.1) != scalar_best(
        0.37, 32, 0.1, 0.9
    ), "swapped weights keep the winner; FP/FN pairing check would be vacuous"


def test_quad_nodes_weights_lanes_match_golden_bits() -> None:
    """Quadrature lanes equal golden float64 bits, cached once.

    ``optimal_param`` reduces these 128 lanes to a banding winner, and
    its scalar-reference pin recomputes that winner from the same
    cached lanes -- a drifted node or weight lane (wrong node count,
    a swapped pair, a bit moved in any lane) changes the winner only
    at a near-tie, so it passes every parity pin while silently
    moving bandings.  Golden literals pin first/second/middle/last
    lanes as raw bits; symmetry, ordering, positivity and the weight
    sum pin the remaining lanes structurally.  A one-ulp move in a
    pinned lane must differ on this fixture, so the check is not
    vacuous against a cheaper lane form.
    """
    import math

    from resembl.minhash import _quad_nodes_weights, optimal_param

    nodes, weights = _quad_nodes_weights()
    assert nodes.shape == (128,) and weights.shape == (128,), "quadrature lane count moved"
    again_nodes, again_weights = _quad_nodes_weights()
    assert again_nodes is nodes and again_weights is weights, "quadrature cache rebuilt per call"

    golden = {
        0: (-0.9998248879471319, 0.00044938096029840415),
        1: (-0.999077459977376, 0.001045812679339503),
        63: (-0.012223698960615766, 0.024446180196262345),
        64: (0.012223698960615766, 0.024446180196262345),
        126: (0.999077459977376, 0.001045812679339503),
        127: (0.9998248879471319, 0.00044938096029840415),
    }
    for index, (want_node, want_weight) in golden.items():
        assert _float_bits([float(nodes[index])]) == _float_bits(
            [want_node]
        ), f"node lane {index}: quadrature bits diverged from golden"
        assert _float_bits([float(weights[index])]) == _float_bits(
            [want_weight]
        ), f"weight lane {index}: quadrature bits diverged from golden"
        # Non-vacuity: the next float64 lane differs, so a one-ulp
        # drift in the lane form fails the bit compare above.
        assert _float_bits([math.nextafter(want_node, math.inf)]) != _float_bits(
            [float(nodes[index])]
        ), f"node lane {index}: nextafter lane matches; bit check would be vacuous"
    node_list = nodes.tolist()
    weight_list = weights.tolist()
    assert all(node_list[i] < node_list[i + 1] for i in range(127)), "nodes not ascending"
    assert all(weight > 0.0 for weight in weight_list), "non-positive quadrature weight lane"
    assert node_list == [-value for value in reversed(node_list)], "node lanes not symmetric"
    assert weight_list == list(reversed(weight_list)), "weight lanes not symmetric"
    assert math.fsum(weight_list) == 2.0, "quadrature weights must sum to the interval length"
    # Genuine lane beside the golden pins: the winner at the default
    # banding stays exact on these lanes.
    assert optimal_param(0.5, 128, 0.5, 0.5) == (25, 5), "default banding moved off golden lanes"


def test_similarity_estimate_width_tie_keeps_earliest_width() -> None:
    """Width-tied similarity sample keeps the earliest blob's width.

    The pairwise lanes keep only blobs at the majority permutation
    count, ties keeping the earliest blob's width.  Majority pins
    elsewhere (including stale-first) have a clear majority, so a
    widest-wins tie-break passes them while keeping the wrong width
    over a tied sample.  One perm-7 blob checksummed first beside
    one perm-100 blob (a 1-1 tie): the earliest width wins, leaving
    one lane and ``(None, 1)`` -- decided nothing, never a mean over
    the wider width.  The wide-first order rides beside it, so
    widest-wins and narrowest-wins each fail one shape; a
    clear-majority shape keeps its genuine mean exact.
    """
    import json

    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import _similarity_estimate
    from resembl.models import Snippet

    narrow = _packed_lanes([0] * 7)
    wide = _packed_lanes([1] * 100)
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Snippet(
                    checksum="0" * 64,
                    names=json.dumps(["narrow-first"]),
                    code="MOV EAX, 260",
                    minhash=narrow,
                    tags="[]",
                    collection=None,
                ),
                Snippet(
                    checksum="f" * 64,
                    names=json.dumps(["wide-second"]),
                    code="MOV EAX, 261",
                    minhash=wide,
                    tags="[]",
                    collection=None,
                ),
            ]
        )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert (result, sampled) == (
        None,
        1,
    ), f"narrow-first tie must keep the earliest width: got {(result, sampled)!r}"
    with Session(engine) as session:
        first = session.get(Snippet, "0" * 64)
        second = session.get(Snippet, "f" * 64)
        assert first is not None and second is not None
        first.minhash = wide
        first.names = json.dumps(["wide-first"])
        second.minhash = narrow
        second.names = json.dumps(["narrow-second"])
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert (result, sampled) == (
        None,
        1,
    ), f"wide-first tie must keep the earliest width: got {(result, sampled)!r}"
    # Clear majority stays exact beside the ties: two wide lanes
    # tie nowhere, so the mean is the exact rational 0.0.
    with Session(engine) as session:
        session.add(
            Snippet(
                checksum="e" * 64,
                names=json.dumps(["wide-second-copy"]),
                code="MOV EAX, 263",
                minhash=_packed_lanes([2] * 100),
                tags="[]",
                collection=None,
            )
        )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert sampled == 2, "majority width must name both genuine wide lanes"
    assert result is not None and _float_bits([result]) == _float_bits(
        [0.0]
    ), "majority-width mean must stay exact beside the tie refusals"


def test_object_jaccard_lanes_match_scalar_bits() -> None:
    """``MinHash.jaccard`` count lanes equal scalar bits, tied and zero.

    Builds fingerprints from small-domain lane values (0..3) at a
    non-dyadic count (97), so most lanes tie partially and counts land
    strictly between 0 and ``num_perm`` -- the interior lanes where a
    float32 or reassociated count form changes the float64 bits.
    Each pair is compared as raw float64 bits (sign of zero included)
    against scalar ``minhash_jaccard`` over the packed blobs, never
    through a reducing ratio; the zero pair pins the signed-zero
    lane.  Non-vacuity: interior counts exist, the float32 division
    differs on this fixture, and the digests are not all equal.
    """
    import numpy as np

    from resembl.minhash import MinHash
    from resembl.scoring import minhash_jaccard, minhash_pack

    perm = 97
    rng = random.Random(29)
    lane_rows = [[rng.randrange(4) for _ in range(perm)] for _ in range(6)]
    lane_rows.append([(value % 4 + 1) % 4 for value in lane_rows[0]])
    objects = [MinHash(num_perm=perm, seed=_MINHASH_SEED, hashvalues=row) for row in lane_rows]
    packed = [minhash_pack(obj) for obj in objects]
    assert len(set(packed)) == len(packed), "lane rows collapsed; check would be vacuous"
    counts = [sum(1 for a, b in zip(lane_rows[0], row, strict=True) if a == b) for row in lane_rows]
    assert counts[0] == perm and counts[-1] == 0, "endpoint lanes missing; check vacuous"
    assert any(0 < count < perm for count in counts), f"no interior count lane: {counts}"
    float32_lane = float(np.float32(counts[1]) / np.float32(perm))
    assert _float_bits([float32_lane]) != _float_bits(
        [float(Fraction(counts[1], perm))]
    ), "float32 lane already matches scalar bits; bit check would be vacuous"
    for index, (obj, blob) in enumerate(zip(objects, packed, strict=True)):
        assert _float_bits([objects[0].jaccard(obj)]) == _float_bits(
            [minhash_jaccard(packed[0], blob)]
        ), f"lane {index}: object jaccard bits diverged from scalar bits"
    # The zero lane is signed zero on both paths (``0.0 == -0.0`` would
    # pass a lane form that flipped the sign).
    assert _float_bits([objects[0].jaccard(objects[-1])]) == _float_bits(
        [0.0]
    ), "zero-match lane must be +0.0 on the object path"


def test_jaccard_batch_refuses_malformed_candidates_like_scalar() -> None:
    """Batch and scalar refuse the same malformed candidate, same message.

    The vectorized pass validates each chunk blob's length and header
    before the strided reshape, falling back to the full header parse
    for a mismatch (which raises the precise scalar error); a
    non-packed candidate hands the whole list to the scalar path.  A
    long blob (valid header, trailing bytes), a short blob and a
    wrong-permutation blob must all raise the scalar ``ValueError``
    verbatim from the batch too -- a bare NumPy reshape error or a
    silently scored spare lane would ship a wrong or cryptic verdict.
    The genuine lane beside each refusal stays exact, and the empty
    list stays ``[]`` (there is no lane to refuse).
    """
    from resembl.scoring import minhash_jaccard, minhash_jaccard_batch

    query = _packed_lanes([10, 20, 30, 40])
    genuine = _packed_lanes([10, 99, 99, 99])
    long_blob = genuine + b"XX"
    short_blob = genuine[:-4]
    wrong_perm = _packed_lanes([10, 20, 30])

    def refusal(run: Callable[[], object]) -> tuple[str, str]:
        try:
            run()
        except ValueError as exc:
            return (type(exc).__name__, str(exc))
        raise AssertionError("malformed candidate was scored instead of refused")

    for blob in (long_blob, short_blob, wrong_perm):
        want = refusal(lambda blob=blob: minhash_jaccard(query, blob))
        got = refusal(lambda blob=blob: minhash_jaccard_batch(query, [blob]))
        assert got == want, f"batch refusal {got!r} diverged from scalar {want!r}"
        # Beside the refusal, the genuine lane is scored exactly once.
        assert _float_bits(minhash_jaccard_batch(query, [genuine])) == _float_bits(
            [0.25]
        ), "genuine lane beside the refusal must stay exact"
    # A non-packed candidate takes the scalar fallback for the whole
    # list and refuses there exactly as the scalar path does.
    want = refusal(lambda: minhash_jaccard(query, b"not-packed"))
    got = refusal(lambda: minhash_jaccard_batch(query, [genuine, b"not-packed"]))
    assert got == want, f"fallback refusal {got!r} diverged from scalar {want!r}"
    assert minhash_jaccard_batch(query, []) == [], "empty candidate list must score no lanes"


def test_candidate_blobs_scorable_refuses_unusable_counts_like_scalar() -> None:
    """Candidate filtering drops unusable permutation counts, keeps genuine.

    The fast header path in ``_candidate_blobs_scorable`` decides most
    candidates by one length plus header compare; the slow path keeps
    the per-blob verdict.  Outside the accepted count range (0, 1,
    above 4096) every candidate is stale/corrupt and dropped, and a
    non-integer count (bool, float, str, None) must drop every
    candidate the same way instead of leaking a bare ``TypeError`` /
    ``AttributeError`` from ``8 + 4 * count`` or ``count.to_bytes``.
    A genuine int at the query width, and a numpy integer naming the
    same width, still keep their one lane exactly.  A stale-width
    blob and a wrong-header blob at the right length drop beside it,
    so a filter that kept everything would fail here.
    """
    import numpy as np

    from resembl.core import _candidate_blobs_scorable

    genuine = _packed_lanes(list(range(128)))
    stale = _packed_lanes([7] * 64)
    bad_header = genuine[:4] + (9999).to_bytes(4, "big") + genuine[8:]
    blobs: dict[str, bytes | None] = {"g": genuine, "s": stale, "b": bad_header, "m": None}
    keys = ["g", "s", "b", "m", "missing"]
    kept, kept_keys = _candidate_blobs_scorable(keys, blobs, 128)
    assert kept_keys == ["g"] and kept == [genuine], "genuine lane beside refusals must stay exact"
    assert _candidate_blobs_scorable(keys, blobs, np.int64(128)) == (
        [genuine],
        ["g"],
    ), "numpy integer width must name the same genuine lane"
    for unusable in (0, 1, 4097, True, False, 128.0, "128", None):
        assert _candidate_blobs_scorable(keys, blobs, unusable) == (
            [],
            [],
        ), f"unusable count {unusable!r} must drop every candidate, not raise or keep"


def test_server_latency_figures_never_render_inf() -> None:
    """Finite-but-huge clock readings never ship an ``inf`` latency.

    ``1e308`` s is finite, so the ``isfinite`` gate passes, but
    ``1e308 * 1000`` overflows to ``inf`` milliseconds: pre-fix,
    ``_health_latency_ms`` returned ``inf`` and ``_health_latency``
    shipped it in the ``/health`` JSON payload, which no standard JSON
    parser accepts.  Two ``1e308`` readings likewise overflowed the
    float metrics sum to a rendered ``..._sum ... inf`` line.  A normal
    reading stays exact beside each refusal, so flattening every
    figure to the refusal would fail here.
    """
    from resembl import server as server_module
    from resembl.server import _health_latency, _health_latency_ms, _ServerMetrics

    with patch.object(server_module, "monotonic_now", return_value=1e308):
        assert _health_latency_ms(0.0) == 0.0, "overflowing ms conversion must read 0.0, not inf"
        assert _health_latency(0.0) is None, "overflowing ms conversion must decide nothing"
    with patch.object(server_module, "monotonic_now", return_value=100.0015):
        assert _health_latency_ms(100.0) == 1.5, "normal ms reading must stay exact"
        assert _health_latency(100.0) == 1.5, "normal ms reading must stay exact"
    # A huge-int elapsed convertible to float passes the first probe but
    # its *1000 product overflows ``isfinite``: pre-fix that raised
    # ``OverflowError`` out of ``_health_latency`` on every /health call.
    with patch.object(server_module, "monotonic_now", return_value=10**308):
        assert _health_latency(0) is None, "huge-int ms overflow must decide nothing, not raise"

    metrics = _ServerMetrics()
    metrics.record_request("/find", 200, 1e308)
    metrics.record_request("/find", 200, 1e308)
    body = metrics.render()
    assert (
        "duration_seconds_sum" not in body
    ), "a sum beyond float range must be omitted, never rendered as inf"
    assert "nan" not in body and " inf" not in body.replace(
        "+Inf", ""
    ), "metrics exposition must never carry a poisoned sum"
    ordinary = _ServerMetrics()
    ordinary.record_request("/find", 200, 0.1)
    ordinary.record_request("/find", 200, 0.2)
    expected_sum = 'resembl_server_request_duration_seconds_sum{path="/find"} 0.300000'
    assert expected_sum in ordinary.render(), "ordinary readings must still sum exactly"


def test_no_verdict_duration_figures_are_nulled_or_omitted() -> None:
    """Zero-work/unusable averages and undefined ratios decide nothing.

    A pure re-import (no new row, files presented > 0) keeps its
    measured per-file average: nulling it on ``num_imported == 0``
    would fail a measured pass as no-work.  A zero-file average and a
    negative/NaN ``time_elapsed`` (with the average derived from it)
    are nulled instead of shipping the division guard's 0.0 or an
    absurd duration as a verdict.  A normal measured figure stays
    exact beside each refusal.  The hit ratio is omitted while no
    result-cache lookup has happened, not shipped as 0.000000.
    """
    from resembl.cli import _verdictless_averages
    from resembl.server import _ServerMetrics

    reimport = _verdictless_averages(
        {
            "num_imported": 0,
            "num_files": 3,
            "time_elapsed": 0.3,
            "avg_time_per_snippet": 0.1,
        }
    )
    assert isinstance(reimport, dict)
    assert (
        reimport["avg_time_per_snippet"] == 0.1
    ), "pure re-import's measured per-file average must survive"
    no_work = _verdictless_averages(
        {"num_imported": 0, "num_files": 0, "time_elapsed": 0.0, "avg_time_per_snippet": 0.0}
    )
    assert isinstance(no_work, dict)
    assert no_work["avg_time_per_snippet"] is None, "zero-work average must decide nothing"
    # A whole-run elapsed beside a zero/invalid covered count covers
    # no work either: the producers ship ``None`` for both there, so
    # the serializer must null elapsed too -- a measured 0.003s over
    # zero exported/reindexed/files read as a fast run of nothing
    # beside the nulled average.  A no-average partial row refuses
    # the same way; a genuine covered elapsed stays exact beside it.
    for _zero_work in (
        {"num_exported": 0, "time_elapsed": 0.003, "avg_time_per_snippet": 0.0},
        {"num_reindexed": 0, "time_elapsed": 0.003, "avg_time_per_snippet": 0.0},
        {"num_files": 0, "time_elapsed": 0.003, "avg_time_per_snippet": 0.0},
        {"num_files": "5", "time_elapsed": 0.003, "avg_time_per_snippet": 0.0},
        {"num_reindexed": 0, "time_elapsed": 0.003},
    ):
        _nulled = _verdictless_averages(dict(_zero_work))
        assert isinstance(_nulled, dict)
        assert (
            _nulled["time_elapsed"] is None
        ), f"zero-work elapsed {_zero_work!r} must decide nothing, got {_nulled!r}"
    for bad_elapsed in (-1.0, float("nan"), float("inf")):
        poisoned = _verdictless_averages(
            {
                "time_elapsed": bad_elapsed,
                "num_reindexed": 5,
                "avg_time_per_snippet": 0.0,
            }
        )
        assert isinstance(poisoned, dict)
        assert poisoned["time_elapsed"] is None, f"unusable elapsed {bad_elapsed!r} must be nulled"
        assert (
            poisoned["avg_time_per_snippet"] is None
        ), "average derived from an unusable elapsed must be nulled"
    measured = _verdictless_averages(
        {"time_elapsed": 0.3, "num_reindexed": 5, "avg_time_per_snippet": 0.06}
    )
    assert isinstance(measured, dict)
    assert measured["avg_time_per_snippet"] == 0.06, "genuine measurement must stay exact"
    assert measured["time_elapsed"] == 0.3, "genuine elapsed must stay exact"
    assert (
        "resembl_server_result_cache_hit_ratio " not in _ServerMetrics().render()
    ), "hit ratio with zero lookups is undefined, not 0.000000"


def test_text_duration_rows_never_render_non_finite_figures() -> None:
    """Table duration rows carry no figure for unusable readings.

    The JSON path nulls an unusable ``time_elapsed``/average
    (:func:`resembl.cli._verdictless_averages`), but the text rows are
    built from the raw result: pre-fix ``f"{inf:.4f}s"`` rendered
    ``"infs"``/``"nans"``/``"-1.0000s"`` and a finite average above
    ~1.8e305 s overflowed ``* 1000`` to ``"infms"`` (a huge-int average
    raised ``OverflowError``), each reading as a verdict beside a
    genuine measurement.  A normal reading stays exact beside each
    refusal, so flattening every figure would fail here.
    """
    from resembl.cli import _avg_per_item_row, _time_elapsed_row

    for bad_elapsed in (-1.0, float("nan"), float("inf"), float("-inf"), 10**400):
        label, value = _time_elapsed_row({"time_elapsed": bad_elapsed})
        assert label == "Time elapsed"
        assert (
            value == "not measured (unusable reading)"
        ), f"unusable elapsed {bad_elapsed!r} must carry no figure, got {value!r}"
    assert _time_elapsed_row({"time_elapsed": 0.3}) == (
        "Time elapsed",
        "0.3000s",
    ), "genuine elapsed must stay exact"
    assert _time_elapsed_row({"time_elapsed": 0}) == (
        "Time elapsed",
        "0.0000s",
    ), "a zero reading is a real (if uninformative) figure, not a refusal"
    for bad_average in (-1.0, float("nan"), float("inf"), 1e308, 10**400):
        label, value = _avg_per_item_row({"avg_time_per_snippet": bad_average})
        assert label == "Avg per snippet"
        assert (
            value == "not measured (unusable reading)"
        ), f"unusable average {bad_average!r} must carry no figure, got {value!r}"
    assert _avg_per_item_row({"avg_time_per_snippet": None}) == (
        "Avg per snippet",
        "not measured (no items)",
    ), "the no-items refusal must keep its own name"
    assert _avg_per_item_row({"avg_time_per_snippet": 0.0025}) == (
        "Avg per snippet",
        "2.5000ms",
    ), "genuine average must stay exact"
    assert _avg_per_item_row({"avg_time_per_snippet": 0}) == (
        "Avg per snippet",
        "0.0000ms",
    ), "a zero average is a real figure, not a refusal"
    # An average derived from an unusable elapsed, or over a present
    # zero/invalid work count, decides nothing here either: the JSON
    # path nulls both, so shipping ``0.0000ms``/a figure in the table
    # passed the same poisoned/no-work run the document refused.  A
    # genuine elapsed+count pair stays exact beside each refusal, and
    # a missing count keeps the historical covered default above.
    for _bad_elapsed in (-1.0, float("nan"), float("inf")):
        _label, _value = _avg_per_item_row(
            {"time_elapsed": _bad_elapsed, "avg_time_per_snippet": 0.0, "num_reindexed": 5}
        )
        assert (
            _value == "not measured (unusable reading)"
        ), f"average from unusable elapsed {_bad_elapsed!r} must carry no figure, got {_value!r}"
    for _bad_result in (
        {"avg_time_per_snippet": 0.0, "num_exported": 0},
        {"avg_time_per_snippet": 0.0, "num_files": "5"},
        {"avg_time_per_snippet": 0.0, "num_reindexed": -1},
    ):
        _label, _value = _avg_per_item_row(_bad_result)
        assert (
            _value == "not measured (no items)"
        ), f"average over unusable count {_bad_result!r} must carry no figure, got {_value!r}"
    assert _avg_per_item_row(
        {"time_elapsed": 0.3, "avg_time_per_snippet": 0.0025, "num_exported": 5}
    ) == ("Avg per snippet", "2.5000ms"), "genuine elapsed+count average must stay exact"
    # The whole-run row carries the same zero-work refusal: a measured
    # elapsed beside a zero/invalid covered count read ``0.0030s``
    # beside the average row's refusal above.  A genuine covered
    # elapsed (and a count-free genuine zero) stays exact beside it.
    for _zero_count in (
        {"time_elapsed": 0.003, "num_exported": 0},
        {"time_elapsed": 0.003, "num_reindexed": 0},
        {"time_elapsed": 0.003, "num_files": "5"},
        {"time_elapsed": 0.003, "num_files": -1},
    ):
        _label, _value = _time_elapsed_row(dict(_zero_count))
        assert (
            _value == "not measured (no items)"
        ), f"elapsed over no work {_zero_count!r} must carry no figure, got {_value!r}"
    assert _time_elapsed_row({"time_elapsed": 0.003, "num_reindexed": 2}) == (
        "Time elapsed",
        "0.0030s",
    ), "genuine covered elapsed must stay exact"


def test_backup_refuses_non_integer_keep_before_any_work() -> None:
    """``db_backup`` raises ``ValueError`` for a non-integer *keep*.

    Pre-fix a ``2.5`` keep reached ``_db_backup_prune``'s slice
    arithmetic and crashed with ``TypeError`` after the backup was
    already written, a ``nan`` keep compared false against every
    count and silently disabled retention (nothing pruned, success
    reported), and ``True`` read as keep-one retention.  The guard is
    the function's first statement, so passing an in-memory session
    proves the refusal happens before any file work, and the genuine
    ``keep=1`` path stays covered by the backup suite beside it.
    """
    from sqlmodel import Session, SQLModel, create_engine

    from resembl.core import db_backup

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for bad_keep in (0, -1, 2.5, float("nan"), float("inf"), True, "7", None):
            try:
                db_backup(
                    session, "unused-backup-dir", keep=bad_keep  # ty: ignore[invalid-argument-type]
                )
            except ValueError:
                continue
            raise AssertionError(f"keep={bad_keep!r} must be refused with ValueError")


def test_add_batch_refuses_unusable_batch_size_and_inserts_genuine_rows() -> None:
    """A negative/non-integer ``batch_size`` inserts nothing and says so.

    Pre-fix ``snippet_add_batch(..., batch_size=-1)`` stepped
    ``range(0, len(rows), -1)`` (empty), so the insert loop ran zero
    times while the result reported ``added=1`` and the database held
    zero rows: silent data loss behind a success report.  Zero and
    non-integer sizes raised ``ValueError`` from ``range`` itself.
    A genuine size beside the refusals proves the guard did not
    flatten the real path.
    """
    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl.core import snippet_add_batch, snippet_prepare
    from resembl.models import Snippet

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        prepared_item = snippet_prepare("batch_guard", "mov eax, 1\nret")
        assert prepared_item is not None
        prepared = [prepared_item]
        for bad_size in (-1, 0, 2.5, float("nan"), True, "5"):
            try:
                snippet_add_batch(
                    session, prepared, batch_size=bad_size  # ty: ignore[invalid-argument-type]
                )
            except ValueError:
                continue
            raise AssertionError(f"batch_size={bad_size!r} must be refused with ValueError")
        assert len(session.exec(select(Snippet)).all()) == 0, "refused batches must insert nothing"
        result = snippet_add_batch(session, prepared, batch_size=1)
        session.commit()
        assert result["added"] == 1, f"genuine batch must insert, got {result!r}"
        assert (
            len(session.exec(select(Snippet)).all()) == 1
        ), "genuine batch_size=1 must store the row its result reports"


def test_snippet_list_clamps_window_bounds_to_sql_int_range() -> None:
    """Huge window bounds select their window instead of overflowing.

    Pre-fix ``snippet_list(s, 0, 10**30)``, a start offset of
    ``10**30``, and ``limit=10**30`` all raised ``OverflowError`` from
    the DBAPI bind (signed 64-bit), where the bounds name a window
    past the last row.  Beside each refusal-free huge bound, a normal
    window on the same fixture proves the clamp kept the ordinary
    bounds exact.
    """
    from sqlmodel import Session, SQLModel, create_engine

    from resembl.core import snippet_add, snippet_list

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        snippet_add(session, "window_guard", "mov eax, 1\nret")
        session.commit()
        huge = 10**30
        assert len(snippet_list(session, 0, huge)) == 1, "huge end must list from the start"
        assert len(snippet_list(session, huge)) == 0, "huge start must list nothing"
        assert len(snippet_list(session, 0, limit=huge)) == 1, "huge limit must list from the start"
        assert len(snippet_list(session, 0, 1)) == 1, "genuine window must stay exact"
        assert len(snippet_list(session, 1)) == 0, "genuine offset must stay exact"


def test_fetch_bounds_refuse_non_integers_and_clamp_huge_ints() -> None:
    """Model fetches and name search/stream refuses non-integer bounds.

    Pre-fix a float ``limit``/``batch_size`` reached SQL ``LIMIT`` to
    truncate (``2.5`` read as 2), a ``nan`` limit errored in the DBAPI
    bind, ``inf``/``10**400`` raised ``OverflowError`` from the bind,
    ``True`` read as a 0/1 cap, and a string bound raised ``TypeError``
    from the ``<= 0`` guard — while ``snippet_list`` already refused
    the same shapes by name beside them.  ``snippet_search_by_name``
    was worse: ``nan`` answered ``[]`` (``len(...) < nan`` is always
    false, reading as no match) and ``inf`` removed the bound
    entirely.  Genuine bounds beside the refusals prove the guards
    kept the real windows exact, and a huge genuine int clamps (names
    everything) instead of overflowing.
    """
    from sqlmodel import Session, SQLModel, create_engine

    from resembl.core import (
        snippet_add,
        snippet_names_stream,
        snippet_search_by_name,
        snippet_version_list,
    )
    from resembl.models import Snippet, SnippetVersion

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        snippet_add(session, "bound_guard", "mov eax, 1\nret")
        session.commit()
        from typing import cast

        def get_all(bound: object) -> object:
            return Snippet.get_all(session, limit=cast("int", bound))

        def by_collection(bound: object) -> object:
            return Snippet.get_by_collection(session, "c", limit=cast("int", bound))

        def versions(bound: object) -> object:
            return SnippetVersion.get_by_checksum(session, "x", limit=cast("int", bound))

        def version_list(bound: object) -> object:
            return snippet_version_list(session, "x", limit=cast("int", bound))

        def search(bound: object) -> object:
            return snippet_search_by_name(session, "bound", limit=cast("int", bound))

        def iter_batches(bound: object) -> object:
            return list(Snippet.iter_batches(session, batch_size=cast("int", bound)))

        def stream_all(bound: object) -> object:
            return list(Snippet.stream_all(session, batch_size=cast("int", bound)))

        def names_stream(bound: object) -> object:
            return list(snippet_names_stream(session, batch_size=cast("int", bound)))

        bound_cases: tuple[tuple[str, Callable[[object], object]], ...] = (
            ("Snippet.get_all", get_all),
            ("Snippet.get_by_collection", by_collection),
            ("SnippetVersion.get_by_checksum", versions),
            ("snippet_version_list", version_list),
            ("snippet_search_by_name", search),
            ("Snippet.iter_batches", iter_batches),
            ("Snippet.stream_all", stream_all),
            ("snippet_names_stream", names_stream),
        )
        for bad in (2.5, float("nan"), float("inf"), True, "5"):
            for label, call in bound_cases:
                try:
                    call(bad)
                except ValueError:
                    continue
                raise AssertionError(f"{label} bound={bad!r} must raise ValueError")
        huge = 10**400
        assert len(Snippet.get_all(session, limit=huge)) == 1, "huge limit must list every row"
        assert (
            len(snippet_search_by_name(session, "bound", limit=huge)) == 1
        ), "huge search limit must find the row"
        assert [len(batch) for batch in Snippet.iter_batches(session, batch_size=huge)] == [
            1
        ], "huge batch_size must stream the row in one batch"
        assert (
            len(snippet_search_by_name(session, "bound", limit=1)) == 1
        ), "genuine limit=1 must stay exact"
        assert [len(batch) for batch in snippet_names_stream(session, batch_size=1)] == [
            1
        ], "genuine batch_size=1 must stay exact"


def test_score_color_refuses_non_numbers_and_find_threshold_exits() -> None:
    """``score_color`` refuses non-numbers; the find threshold exits cleanly.

    Pre-fix a string score raised ``TypeError`` from the tier
    comparisons (and ``True`` read as score 1), and a non-numeric
    threshold value raised ``TypeError`` from the chained comparison
    instead of the clean usage exit every sibling field takes.
    Numeric out-of-range scores keep their documented clamp to the
    nearest tier (``nan``/``-inf`` near miss, ``inf`` strong), which
    the theme suite pins; genuine tiers and a genuine threshold
    beside the refusals prove the guards stayed narrow.
    """
    import typer

    from resembl.cli import _validate_find_params
    from resembl.theme import score_color

    for bad_score in (True, "80", None, [80.0]):
        try:
            score_color(bad_score)  # ty: ignore[invalid-argument-type]
        except ValueError:
            continue
        raise AssertionError(f"score={bad_score!r} must be refused with ValueError")
    assert score_color(float("nan")) == "red", "nan must clamp to the near-miss tier"
    assert score_color(float("inf")) == "green", "inf must clamp to the strong tier"
    assert score_color(80.0) == "green", "strong tier must stay exact"
    assert score_color(50.0) == "yellow", "weak tier must stay exact"
    assert score_color(0.0) == "red", "near-miss tier must stay exact"
    for bad_threshold in ("0.5", None, [0.5], True):
        try:
            _validate_find_params(bad_threshold, 128, 3, 5)  # ty: ignore[invalid-argument-type]
        except typer.Exit:
            continue
        raise AssertionError(f"threshold={bad_threshold!r} must exit as a usage error")
    _validate_find_params(0.5, 128, 3, 5)


def test_update_batch_multipass_matches_scalar_update_bits() -> None:
    """Multipass ``update_batch`` equals repeated scalar ``update``.

    Folds ``_BATCH_PASS + 17`` items (one full pass plus a short
    final batch) through the batched NumPy lanes (``update_batch``)
    and through scalar ``update`` at odd widths (97 and 128), then
    compares digests lane-for-lane as integers.  The existing
    template pin folds only five items in one pass, so a
    pass-boundary fault passes there and fails here.  The first pass
    repeats one token (its per-lane minima are extreme); the short
    tail carries tokens drawn until each lane is beaten by the tail
    at both widths, so dropping the tail changes every lane --
    non-vacuity is asserted, not assumed.  Digests at the two widths
    must also differ and differ from the sentinel.
    """
    from resembl.minhash import _BATCH_PASS, MinHash

    first_pass = [b"alpha"] * _BATCH_PASS
    tails: dict[int, list[bytes]] = {}
    for num_perm in (97, 128):
        pool_start = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
        for item in first_pass:
            pool_start.update(item)
        baseline = pool_start.digest().tolist()
        tail: list[bytes] = []
        beaten = [False] * num_perm
        candidate_index = 0
        while not all(beaten):
            item = f"tail-marker-{candidate_index}".encode()
            candidate_index += 1
            probe = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
            probe.update(item)
            for lane, value in enumerate(probe.digest().tolist()):
                if value < baseline[lane]:
                    beaten[lane] = True
            tail.append(item)
            assert candidate_index < 100_000, "tail search exhausted; fixture would be vacuous"
        tails[num_perm] = tail
    assert len(tails[97]) >= 1 and len(tails[128]) >= 1
    digests: list[list[int]] = []
    for num_perm in (97, 128):
        items = first_pass + tails[num_perm]
        assert len(items) > _BATCH_PASS, "fixture fits one pass; multipass guard is vacuous"
        batched = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
        batched.update_batch(iter(items))
        scalar = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
        for item in items:
            scalar.update(item)
        partial = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
        partial.update_batch(iter(first_pass))
        assert scalar.digest().tolist() != partial.digest().tolist(), (
            f"num_perm={num_perm}: tail moves no lane; dropping passes after "
            "the first would pass undetected"
        )
        assert batched.digest().tolist() == scalar.digest().tolist(), (
            f"num_perm={num_perm}: multipass update_batch lanes diverged "
            "from scalar update (pass-boundary or short-final-batch fault)"
        )
        assert (
            scalar.digest().tolist() != [2**32 - 1] * num_perm
        ), f"num_perm={num_perm}: scalar fold is the empty sentinel; check would be vacuous"
        digests.append(scalar.digest().tolist())
    assert digests[0] != digests[1], "widths collapsed to one digest; multipass check vacuous"


def test_band_buckets_slice_lanes_exactly_including_tail() -> None:
    """``band_buckets`` keys equal independent re-packing of the lanes.

    Shapes cover the default ``(25, 5)`` at 128 (tail lanes 125-127
    ignored), odd ``(19, 5)`` at 97 (tail 95-96 ignored) and wide
    ``(9, 13)`` at 128, each asserted exact (``b * r < num_perm``,
    the ignored tail present).  The reference re-derives keys from
    the unpacked uint32 lanes (re-packing each band big-endian), so a
    stride/base/tail fault in the slice arithmetic cannot hide by
    construction.  Non-vacuity: blobs distinct and full key lists
    distinct at every shape, so replaying one band's keys fails.
    """
    from resembl.lsh import band_buckets, banding_params
    from resembl.minhash import MinHash
    from resembl.scoring import minhash_pack

    rng = random.Random(23)
    blobs_by_perm: dict[int, list[bytes]] = {}
    for num_perm in (128, 97):
        blobs: list[bytes] = []
        for index in range(12):
            m = MinHash(num_perm=num_perm, seed=_MINHASH_SEED)
            for j in range(20):
                m.update(f"band-compact-{index}-{j}-{rng.randrange(1000)}".encode())
            blobs.append(minhash_pack(m))
        assert len(set(blobs)) == len(blobs), f"num_perm={num_perm}: blobs collapsed; vacuous"
        blobs_by_perm[num_perm] = blobs

    for threshold, num_perm, want_banding in (
        (0.5, 128, (25, 5)),
        (0.5, 97, (19, 5)),
        (0.8, 128, (9, 13)),
    ):
        bands, rows = banding_params(threshold, num_perm)
        assert (
            bands,
            rows,
        ) == want_banding, (
            f"threshold={threshold} num_perm={num_perm}: banding split drifted from pinned shape"
        )
        assert bands * rows < num_perm, "pinned shape lost its ignored tail lanes"
        blobs = blobs_by_perm[num_perm]
        lanes = [struct.unpack(f">{num_perm}I", blob[8 : 8 + 4 * num_perm]) for blob in blobs]
        band_format = f">{rows}I"
        expected = [
            [
                struct.pack(band_format, *band).hex()
                for band in (lane[i * rows : (i + 1) * rows] for i in range(bands))
            ]
            for lane in lanes
        ]
        assert len({tuple(keys) for keys in expected}) == len(
            expected
        ), f"num_perm={num_perm}: expected band keys collapsed; check would be vacuous"
        for blob, want in zip(blobs, expected, strict=True):
            assert band_buckets(blob, num_perm, bands, rows) == want, (
                f"num_perm={num_perm} bands={bands} rows={rows}: "
                "band keys diverged from independent lane re-packing"
            )


def test_query_bands_past_chunk_seam_return_exact_candidate_set() -> None:
    """Wide-banding query lanes match the per-band reference past the seam.

    ``ResemblLSH.query`` folds its bands in ``_QUERY_BAND_CHUNK``-wide
    queries (a wide banding at threshold 0.1 / 4096 permutations has
    1018 bands, over two full chunks plus a short tail).  The shipped
    check pins ``band_buckets`` slicing and ``insert_batch`` chunk
    writes, but no wheel-level pin drove a multi-chunk *query*: a seam
    fault that stopped after the first chunk, rekeyed the band index
    past the seam, or dropped the short tail would ship silently from
    an installed wheel, hiding candidates only a later band reaches.
    The reference is the per-band union rebuilt independently from
    ``band_buckets`` over the stored rows, so a fault on either side
    moves the comparison.  Fixture bands are distinct per row (so a
    replayed head chunk cannot pass positionally) and a tail-only
    candidate shares only bands past the second seam.
    """
    import json

    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl.lsh import _QUERY_BAND_CHUNK, ResemblLSH, band_buckets
    from resembl.models import LSHBucket, Snippet

    threshold, num_perm = 0.1, 4096
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        lsh = ResemblLSH(session, threshold, num_perm)
        assert (
            lsh.b > 2 * _QUERY_BAND_CHUNK and lsh.b % _QUERY_BAND_CHUNK
        ), f"banding {lsh.b} must cross two {_QUERY_BAND_CHUNK}-band seams with a short tail"
        rng = random.Random(23)
        lanes = [[rng.randrange(2**32) for _ in range(num_perm)] for _ in range(3)]
        query_row = lanes[0]
        # Tail-only candidate: shares only bands after the second seam
        # (bands 2*400..), differs in every earlier band.
        seam = 2 * _QUERY_BAND_CHUNK
        tail_row = [
            (value ^ 0x5A5A5A5A) if index < seam * lsh.r else value
            for index, value in enumerate(query_row)
        ]
        rows = [*lanes, tail_row]
        blobs = [_packed_lanes(row) for row in rows]
        assert len(set(blobs)) == len(
            blobs
        ), "query fixture blobs collapsed; check would be vacuous"
        query_blob = blobs[0]
        # Insert through the real path, then read the stored rows back
        # as the independent reference (band, bucket) -> checksums.
        for index, blob in enumerate(blobs):
            session.add(
                Snippet(
                    checksum=f"q{index}",
                    names=json.dumps([f"row_{index}"]),
                    code=f"MOV EAX, {index}",
                    minhash=blob,
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        lsh.insert_batch([(f"q{index}", blob) for index, blob in enumerate(blobs)])
        session.commit()
        stored_rows = list(session.exec(select(LSHBucket)).all())
        assert stored_rows, "no bucket rows stored; query check would be vacuous"
        want_buckets = band_buckets(query_blob, num_perm, lsh.b, lsh.r)
        assert len(want_buckets) == lsh.b, "query band count drifted from index banding"
        wanted_pairs = set(enumerate(want_buckets))
        expected = sorted(
            {
                bucket.checksum
                for bucket in stored_rows
                if (bucket.band, bucket.bucket) in wanted_pairs
            }
        )

        # Non-vacuity for the planted seam faults: a head-only query
        # (first chunk), a query stopping at the second seam, and a
        # dropped short tail must each lose at least the tail
        # candidate, so the exact compare below cannot pass over them.
        def _candidates_through(band_limit: int) -> set[str]:
            wanted = {(band, want_buckets[band]) for band in range(band_limit)}
            return {
                bucket.checksum for bucket in stored_rows if (bucket.band, bucket.bucket) in wanted
            }

        assert "q3" in expected and "q3" not in _candidates_through(
            _QUERY_BAND_CHUNK
        ), "tail-only candidate reachable in the head chunk; seam check would be vacuous"
        assert "q3" not in _candidates_through(
            seam
        ), "tail-only candidate reachable before the second seam; seam check would be vacuous"
        assert _candidates_through(lsh.b) == set(
            expected
        ), "per-band reference lost the tail candidate; seam check would be vacuous"
        got = lsh.query(query_blob)
        assert got == expected, (
            "multi-chunk query lanes diverged from the per-band reference "
            f"(got {got!r}, want {expected!r}, bands={lsh.b}, chunk={_QUERY_BAND_CHUNK})"
        )
        # A query sharing no band returns nothing (no spare-lane leak).
        absent = _packed_lanes([value ^ 0xA5A5A5A5 for value in query_row])
        assert lsh.query(absent) == [], "absent-band query must return no candidates"


def test_verdictless_figures_null_every_poisoned_shape() -> None:
    """Planted faults: every unusable verdict shape ships ``None``.

    Each payload below passed a (false) verdict on the old code -- a
    negative ``latency_ms`` read as the fastest probe, an impossible
    work count shipped its average as covered, a string
    ``similarity_sampled`` raised ``TypeError`` instead of deciding
    nothing, and NaN/``inf`` similarity shipped until the JSON writer
    raised.  Genuine figures (and the missing-count historical
    default) must ship unchanged, so the check fails on a fix that
    over-nulls as well as under-nulls.
    """
    from resembl.cli import _verdictless_averages

    def _field(payload: dict[str, object], field: str) -> object:
        out = _verdictless_averages(dict(payload))
        assert isinstance(out, dict)
        return out[field]

    for bad in (float("inf"), float("-inf"), float("nan"), -1.0, True, "1.5"):
        assert (
            _field({"latency_ms": bad}, "latency_ms") is None
        ), f"unusable latency_ms {bad!r} must ship None, not a verdict"
        assert (
            _field({"uptime_seconds": bad}, "uptime_seconds") is None
        ), f"unusable uptime_seconds {bad!r} must ship None, not a verdict"
    assert _field({"latency_ms": 1.5}, "latency_ms") == 1.5
    for bad_count in (-5, True, "5", None, 5.0, float("nan")):
        assert (
            _field(
                {
                    "time_elapsed": 0.3,
                    "num_reindexed": bad_count,
                    "avg_time_per_snippet": 0.06,
                },
                "avg_time_per_snippet",
            )
            is None
        ), f"invalid work count {bad_count!r} must null the average"
    assert (
        _field(
            {"time_elapsed": 0.3, "num_reindexed": 5, "avg_time_per_snippet": 0.06},
            "avg_time_per_snippet",
        )
        == 0.06
    )
    assert (
        _field({"time_elapsed": 0.3, "avg_time_per_snippet": 0.06}, "avg_time_per_snippet") == 0.06
    ), "missing work count keeps the historical covered default"
    for bad_sampled in ("x", "1", True, -1, 1.0, None):
        assert (
            _field(
                {"avg_jaccard_similarity": 1.0, "similarity_sampled": bad_sampled},
                "avg_jaccard_similarity",
            )
            is None
        ), f"invalid similarity_sampled {bad_sampled!r} must null, not raise"
    for bad_sim in (float("nan"), float("inf"), -0.5, 1.5, True, "0.5"):
        assert (
            _field(
                {"avg_jaccard_similarity": bad_sim, "similarity_sampled": 5},
                "avg_jaccard_similarity",
            )
            is None
        ), f"poisoned similarity {bad_sim!r} must ship None"
    assert (
        _field({"avg_jaccard_similarity": 0.42, "similarity_sampled": 5}, "avg_jaccard_similarity")
        == 0.42
    )
    assert _field({"avg_jaccard_similarity": 0.42}, "avg_jaccard_similarity") == 0.42
    # Nested payloads (a per-query row inside a batch document) get the
    # same refusal one level down: pre-fix a poisoned ``time_elapsed``
    # under ``results`` shipped beside the nulled top-level figures.
    _nested = _verdictless_averages(
        {"results": [{"time_elapsed": -1.0, "avg_time_per_snippet": 0.5, "num_files": 5}]}
    )
    assert isinstance(_nested, dict)
    assert _nested["results"][0]["time_elapsed"] is None, "nested poisoned elapsed must null"
    assert (
        _nested["results"][0]["avg_time_per_snippet"] is None
    ), "nested average from a poisoned elapsed must null"
    _nested_ok = _verdictless_averages(
        {"results": [{"time_elapsed": 0.3, "avg_time_per_snippet": 0.06, "num_files": 5}]}
    )
    assert isinstance(_nested_ok, dict)
    assert (
        _nested_ok["results"][0]["avg_time_per_snippet"] == 0.06
    ), "genuine nested average must stay exact"


def test_pinned_uptime_omitted_from_health_and_metrics() -> None:
    """A pinned clock must not ship ``uptime_seconds`` 0.0 as a figure.

    The health payloads and the Prometheus exposition omitted the pinned
    ``latency_ms`` but shipped ``uptime_seconds: 0.0`` -- a just-started
    process indistinguishable from a genuine reading.  Under the pin
    the metrics sample must be absent (the pinned gauge names the
    mode); unpinned, the figure ships as before.  The handler branches
    share the same guard and are covered by the server test suite.
    """
    import os

    from resembl.server import _ServerMetrics

    metrics = _ServerMetrics()
    previous = os.environ.get("RESEMBL_NOW")
    try:
        os.environ["RESEMBL_NOW"] = "2024-01-01T00:00:00+00:00"
        pinned_body = metrics.render()
        assert "resembl_clock_pinned 1" in pinned_body
        assert not any(
            line.startswith("resembl_server_uptime_seconds ") for line in pinned_body.splitlines()
        ), "pinned uptime sample must be omitted, not rendered 0.000"
        del os.environ["RESEMBL_NOW"]
        body = metrics.render()
        assert any(
            line.startswith("resembl_server_uptime_seconds ") for line in body.splitlines()
        ), "unpinned uptime sample must ship as before"
    finally:
        if previous is None:
            os.environ.pop("RESEMBL_NOW", None)
        else:
            os.environ["RESEMBL_NOW"] = previous


def test_unusable_uptime_and_pinned_text_rows_decide_nothing() -> None:
    import os

    from resembl import server as server_module
    from resembl.cli import _avg_per_item_row, _duration_fields_pinned, _time_elapsed_row
    from resembl.server import _ServerMetrics

    metrics = _ServerMetrics()
    metrics._started = 0.0  # pylint: disable=protected-access
    for bad_now in (
        float("nan"),
        float("inf"),
        -5.0,
    ):
        with patch.object(server_module, "monotonic_now", return_value=bad_now):
            assert metrics.uptime_seconds() is None
            assert not any(
                line.startswith("resembl_server_uptime_seconds ")
                for line in metrics.render().splitlines()
            )
    with patch.object(server_module, "monotonic_now", return_value=2.5):
        assert metrics.uptime_seconds() == 2.5
    previous = os.environ.get("RESEMBL_NOW")
    try:
        os.environ["RESEMBL_NOW"] = "2024-01-01T00:00:00+00:00"
        assert _duration_fields_pinned({"uptime_seconds": 0.0})
        assert _time_elapsed_row({"time_elapsed": 0.0}) == (
            "Time elapsed",
            "not measured (pinned: durations read 0.0)",
        )
        assert _avg_per_item_row({"avg_time_per_snippet": 0.0}) == (
            "Avg per snippet",
            "not measured (pinned: durations read 0.0)",
        )
    finally:
        if previous is None:
            os.environ.pop("RESEMBL_NOW", None)
        else:
            os.environ["RESEMBL_NOW"] = previous
    assert _time_elapsed_row({"time_elapsed": 0.3}) == ("Time elapsed", "0.3000s")
    # Pinned durations themselves ship ``None`` on the JSON path, not
    # only the average derived from them: a pinned ``time_elapsed`` of
    # 0.0 beside the ``clock`` field still passed a field-only budget
    # check as an instant verdict.  An unpinned genuine 0.0 stays exact.
    from resembl.cli import _verdictless_averages

    try:
        os.environ["RESEMBL_NOW"] = "2024-01-01T00:00:00+00:00"
        pinned_row = _verdictless_averages(
            {
                "time_elapsed": 0.0,
                "avg_time_per_snippet": 0.0,
                "num_reindexed": 5,
                "latency_ms": 0.0,
                "uptime_seconds": 0.0,
            }
        )
        assert isinstance(pinned_row, dict)
        assert pinned_row["time_elapsed"] is None, "pinned elapsed must ship no figure"
        assert pinned_row["avg_time_per_snippet"] is None, "pinned average must ship no figure"
        assert pinned_row["latency_ms"] is None, "pinned latency must ship no figure"
        assert pinned_row["uptime_seconds"] is None, "pinned uptime must ship no figure"
        nested = _verdictless_averages({"results": [{"time_elapsed": 0.0, "num_reindexed": 5}]})
        assert isinstance(nested, dict) and isinstance(nested["results"], list)
        assert nested["results"][0]["time_elapsed"] is None, "nested pinned elapsed must null"
    finally:
        if previous is None:
            os.environ.pop("RESEMBL_NOW", None)
        else:
            os.environ["RESEMBL_NOW"] = previous
    unpinned_zero = _verdictless_averages(
        {"time_elapsed": 0.0, "avg_time_per_snippet": 0.0, "num_reindexed": 5}
    )
    assert isinstance(unpinned_zero, dict)
    assert unpinned_zero["time_elapsed"] == 0.0, "unpinned zero elapsed stays exact"
    assert unpinned_zero["avg_time_per_snippet"] == 0.0, "unpinned zero average stays exact"
    # An empty reindex did no work: its durations ship ``None`` (never the
    # no-work 0 that reads as an instant pass) on both the dict and the
    # text-row paths, beside a measured run staying exact.
    empty_reindex = {"num_reindexed": 0, "time_elapsed": None, "avg_time_per_snippet": None}
    empty_out = _verdictless_averages(empty_reindex)
    assert isinstance(empty_out, dict) and empty_out["time_elapsed"] is None
    assert _time_elapsed_row(empty_reindex) == (
        "Time elapsed",
        "not measured (unusable reading)",
    ), "no-work elapsed must carry no figure, not 0.0000s"


def test_no_work_producers_ship_no_duration_verdict() -> None:
    """Empty producers ship ``None`` durations, measured runs stay exact.

    Pre-fix an empty ``snippet_add_batch`` shipped ``time_elapsed: 0.0``
    (an instant pass over zero items), and empty ``snippet_export`` /
    ``snippet_export_yara`` / ``db_merge`` shipped a genuine small
    elapsed beside ``num_exported: 0`` / ``total_source: 0`` with the
    0.0 average guard — a fast verdict for work that never ran, exactly
    the case ``db_reindex`` on an empty store already refuses.  Each
    producer is driven for real, empty beside a one-item measured run.
    """
    import tempfile as _tempfile

    from sqlmodel import Session, SQLModel, create_engine

    import resembl.models  # noqa: F401  (registers every table)
    from resembl.core import (
        db_merge,
        snippet_add_batch,
        snippet_export,
        snippet_export_yara,
    )
    from resembl.database import create_db_engine

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session, _tempfile.TemporaryDirectory() as work:
        empty_batch = snippet_add_batch(session, [])
        assert empty_batch["time_elapsed"] is None, "empty batch must ship no elapsed figure"
        empty_export = snippet_export(session, work + "/out")
        assert empty_export["num_exported"] == 0
        assert empty_export["time_elapsed"] is None, "empty export must ship no elapsed figure"
        # The direct-API average itself is ``None``, not the 0.0 division
        # guard: a library caller never passes through the CLI's
        # ``_verdictless_averages`` nulling, so 0.0 would pass a
        # field-only budget on zero exported items.
        assert (
            empty_export["avg_time_per_snippet"] is None
        ), "empty export must ship no average figure to a direct caller"
        from resembl.cli import _verdictless_averages

        shipped_export = _verdictless_averages(empty_export)
        assert isinstance(shipped_export, dict)
        assert shipped_export["avg_time_per_snippet"] is None
        assert shipped_export["time_elapsed"] is None
        empty_yara = snippet_export_yara(session, work + "/rules.yar")
        assert empty_yara["num_exported"] == 0
        assert empty_yara["time_elapsed"] is None, "empty YARA export must ship no elapsed"
        assert (
            empty_yara["avg_time_per_snippet"] is None
        ), "empty YARA export must ship no average figure to a direct caller"
        shipped_yara = _verdictless_averages(empty_yara)
        assert isinstance(shipped_yara, dict)
        assert shipped_yara["avg_time_per_snippet"] is None
        source_url = f"sqlite:///{work}/source.db"
        source_engine = create_db_engine(source_url)
        SQLModel.metadata.create_all(source_engine)
        source_engine.dispose()
        empty_merge = db_merge(session, f"{work}/source.db")
        assert empty_merge.get("total_source") == 0, empty_merge
        assert empty_merge["time_elapsed"] is None, "empty merge must ship no elapsed figure"
        one_batch = snippet_add_batch(session, [("abc", "n.asm", "code", b"x" * 8)])
        assert isinstance(one_batch["time_elapsed"], float) and one_batch["time_elapsed"] >= 0
        one_export = snippet_export(session, work + "/out2")
        assert one_export["num_exported"] == 1
        assert isinstance(one_export["time_elapsed"], float)
        assert one_export["avg_time_per_snippet"] == one_export["time_elapsed"]
        # Average similarity over fewer than two usable fingerprints is
        # ``None`` deciding nothing, never the old 1.0 perfect-similarity
        # guard: this helper returns a bare number with no compared-count
        # beside it, so a direct caller cannot tell "no pairs" from a
        # genuinely perfect sample.  A genuine pair stays exact beside it.
        from resembl.diagnostics import db_calculate_average_similarity

        assert (
            db_calculate_average_similarity(session) is None
        ), "one snippet has no pair to average, not perfect similarity"
        # A genuine pair with real fingerprints stays exact beside the
        # refusal (via ``snippet_add``, which computes a packed blob);
        # delete the corrupt-fingerprint stub row first so both usable
        # rows pair.
        from sqlmodel import select as _select

        from resembl.core import snippet_add
        from resembl.models import Snippet as _Snippet

        for _row in session.exec(_select(_Snippet)).all():
            session.delete(_row)
        session.commit()
        snippet_add(session, "first", "MOV EAX, 1")
        snippet_add(session, "second", "MOV EAX, 2")
        paired = db_calculate_average_similarity(session)
        assert (
            isinstance(paired, float) and 0.0 <= paired <= 1.0
        ), "two snippets must yield a measured mean beside the refusal"

        # Direct-API producers must also refuse a pinned/poisoned reading
        # beside real work: under ``RESEMBL_NOW`` every monotonic difference
        # is 0.0 by construction, and a backwards/non-finite difference is
        # an absurd figure -- either shipped raw passes a field-only budget
        # as an instant verdict before any CLI serializer can null it.
        # ``avg_time_per_item`` itself refuses (``None``, never the 0.0
        # division guard) so no caller can resurrect the instant pass.
        import math as _math
        import os as _os

        import resembl.core as _core
        from resembl.clock import avg_time_per_item as _avg_time_per_item
        from resembl.core import db_clean as _db_clean
        from resembl.core import db_reindex as _db_reindex
        from resembl.core import snippet_add as _snippet_add

        assert _avg_time_per_item(9.0, 3) == 3.0
        assert _avg_time_per_item(-1.0, 3) is None, "negative elapsed must decide nothing"
        assert _avg_time_per_item(9.0, 0) is None, "no items must decide nothing, not 0.0"
        assert _avg_time_per_item(float("nan"), 3) is None
        assert _avg_time_per_item(float("inf"), 3) is None
        _neg_zero_avg = _avg_time_per_item(-0.0, 5)
        assert (
            _neg_zero_avg is not None and _math.copysign(1.0, _neg_zero_avg) > 0
        ), "-0.0 must fold to 0.0"
        _prior_pin = _os.environ.get("RESEMBL_NOW")
        _os.environ["RESEMBL_NOW"] = "2024-01-01T00:00:00+00:00"
        try:
            assert _avg_time_per_item(0.0, 5) is None, "pinned elapsed must decide nothing"
            # Add one under the pin itself so the run did real work
            # beside the dead-clock reading.
            _pinned_add = snippet_add_batch(
                session, [("pinned-checksum", "p.asm", "mov eax, 9\nret\n", b"p" * 8)]
            )
            assert _pinned_add["time_elapsed"] is None, "pinned batch must ship no elapsed"
            pinned_export = snippet_export(session, work + "/pinned-out2")
            assert pinned_export["num_exported"] >= 1
            assert pinned_export["time_elapsed"] is None, "pinned export must ship no elapsed"
            assert pinned_export["avg_time_per_snippet"] is None, "pinned export no average"
            assert _db_clean(session)["time_elapsed"] is None, "pinned clean must ship no elapsed"
            _pinned_reindex = _db_reindex(session)
            assert _pinned_reindex["time_elapsed"] is None, "pinned reindex must ship no elapsed"
            assert _pinned_reindex["avg_time_per_snippet"] is None
        finally:
            if _prior_pin is None:
                _os.environ.pop("RESEMBL_NOW", None)
            else:
                _os.environ["RESEMBL_NOW"] = _prior_pin
        with patch.object(_core, "monotonic_now", side_effect=[100.0, 50.0]):
            backwards = snippet_export(session, work + "/backwards-out")
        assert backwards["time_elapsed"] is None, "backwards clock must ship no elapsed verdict"
        assert backwards["avg_time_per_snippet"] is None
        with patch.object(_core, "monotonic_now", side_effect=[0.0, float("inf")]):
            inf_clean = _db_clean(session)
        assert inf_clean["time_elapsed"] is None, "infinite elapsed must ship no verdict"
        _check = _snippet_add(session, "q.asm", "mov ebx, 3\nret\n")
        assert _check is not None
        normal_export = snippet_export(session, work + "/normal-out")
        assert isinstance(normal_export["time_elapsed"], float)
        assert normal_export["time_elapsed"] >= 0
        assert isinstance(normal_export["avg_time_per_snippet"], float)


def test_stored_counts_are_never_truncated_to_identity() -> None:
    """Fractional stored counts read as corrupt, never truncated.

    Pre-fix a hand-edited ``lsh_meta`` row with ``num_perm = 128.9``
    (SQLite's INTEGER affinity keeps the REAL) made
    :func:`resembl.lsh.lsh_meta_get` return ``(0.5, 128)``, and
    ``lsh_meta_matches`` then certified the index as the requested
    128-permutation one.  The corrupt shape must route to the
    rebuild/missing path (``None``) while a genuine integral row
    beside it stays exact, so flattening every read would fail here.
    Boolean banding arguments likewise refused: ``True`` is ``1`` to
    every slice in :func:`resembl.lsh.band_buckets`.
    """
    from sqlmodel import Session, SQLModel, create_engine, text

    import resembl.models  # noqa: F401  (registers every table)
    from resembl.lsh import band_buckets, fingerprint_stamps_get, lsh_meta_get, lsh_meta_matches
    from resembl.scoring import code_create_minhash, minhash_pack

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.exec(
            text("INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, 0.5, 128.9)")
        )  # ty: ignore[no-matching-overload]
        session.commit()
        meta = lsh_meta_get(session)
        assert meta is None, f"fractional num_perm must read as missing, got {meta!r}"
        assert not lsh_meta_matches(meta, 0.5, 128), "truncated identity must never match"
        session.exec(
            text("UPDATE lsh_meta SET num_perm = 128 WHERE id = 1")
        )  # ty: ignore[no-matching-overload]
        session.commit()
        assert lsh_meta_get(session) == (0.5, 128), "genuine integral meta must stay exact"
        assert lsh_meta_matches((0.5, 128), 0.5, 128), "genuine meta must match its request"
        blob = minhash_pack(code_create_minhash("alpha beta gamma delta"))
        for bad_b, bad_r in ((True, 2), (2, True)):
            try:
                band_buckets(blob, 128, bad_b, bad_r)
            except ValueError:
                continue
            raise AssertionError(f"boolean banding ({bad_b!r}, {bad_r!r}) must be refused")
        assert band_buckets(blob, 128, 1, 2) == band_buckets(
            blob, 128, 1, 2
        ), "genuine banding must stay usable beside the refusals"
        stamps = fingerprint_stamps_get(session)
        assert stamps.version is None, "missing stamps must stay unset beside corrupt reads"


def test_numeric_parsers_refuse_non_decimal_spellings() -> None:
    """Bare ``int()`` spellings read as no server / a clean 400 everywhere.

    ``int()`` accepts underscores (``"1_024"``), a leading ``+`` and
    non-ASCII decimal digits, none of which ``serve`` publishes or the
    HTTP API documents (a decimal string such as ``"3"``).  The server
    probe already refused those spellings while both find clients
    dialed them, and ``_as_int`` answered them as the number they
    spelled: a planted port file could steer a find to a service the
    server itself reads as malformed, and a client sending ``"1_28"``
    permutations was silently searched at 128.  Genuine decimal
    strings stay legal beside each refusal.
    """
    from resembl.paths import server_port_parse
    from resembl.server import BadRequestError, _as_int

    assert server_port_parse("1024") == 1024, "genuine port spelling must parse"
    assert server_port_parse(" 8080 ") == 8080, "padded port spelling must parse"
    for bad in ("1_024", "+1024", "-1", "22", "65536", "999999", "not-a-port", ""):
        assert server_port_parse(bad) is None, f"port spelling {bad!r} must read as no server"
    assert server_port_parse("\u0661\u0660\u0662\u0664") is None, "non-ASCII digits must be refused"

    for good, want in (("128", 128), ("-5", -5), (" 42 ", 42), ("042", 42)):
        assert _as_int(good, "x") == want, f"genuine count spelling {good!r} must parse"
    for bad in ("1_28", "+128", "", "1 28", "\u0661\u0662\u0668"):
        try:
            _as_int(bad, "x")
        except BadRequestError:
            continue
        raise AssertionError(f"count spelling {bad!r} must be a clean 400")
    # A digit run past ``sys.get_int_max_str_digits`` (4300) raises
    # ``ValueError`` from ``int()`` itself, not ``BadRequestError``:
    # ``/band-keys`` catches only the latter, so a 5000-digit ``bands``
    # answered 500 where every other bad count answers 400.
    for bad in ("9" * 5000, "-" + "9" * 5000):
        try:
            _as_int(bad, "x")
        except BadRequestError:
            continue
        raise AssertionError(f"oversized count spelling must be a clean 400, got {bad[:12]!r}...")


def test_hybrid_bound_and_find_ranking_match_scalar_bits() -> None:
    """Interior hybrid bound bits and find ranking equal the scalar forms.

    ``_hybrid_upper_bound`` promises bit-identity with
    ``score_hybrid(jaccard, 100.0, weight)`` for every finite lane in
    domain; the sibling endpoint pin only grades ``jaccard == 1``
    (the snapped corner), so a reassociated interior term -- the
    production ranking loop inlines the same weighted sum per
    candidate -- would prune or rank against a bound a few ulps off
    while every endpoint still snaps.  Every lane below is compared
    as raw float64 bits (sign of zero included) over interior
    jaccards at non-dyadic weights, and a reassociated term (the
    product regrouped as ``jac * (100 * w)``) is asserted to differ
    on seeded random lanes, so the bit compare cannot pass over a
    cheaper lane form (swapping the two terms is not such a form:
    addition of two finite floats commutes bit-exactly).  The
    zero-lane pins ``-0.0`` handling against ``score_hybrid``'s
    zero-match snap.

    Through the real entry point, ``snippet_find_matches`` ranking
    must equal a scalar reference that scores every candidate row
    and stable-sorts by ``(-hybrid, candidate index)`` at every cut:
    the production loop prunes by the upper bound, evicts tied
    lowest scores by largest index, and inlines the hybrid sum, so a
    bound or tie fault surfaces as a reordered, dropped or mis-scored
    match.  Candidate order entering the heap is LSH discovery
    order; rows are inserted in checksum order and discovered there,
    so the scalar reference sorts the checksum-ordered rows stably
    and drops non-candidates (zero band overlap) before comparing --
    deriving the reference from the returned rows instead would let
    a flipped tie heap pass by re-sorting its own output.  Hybrid
    lanes are compared as raw
    float64 bits against scalar ``score_hybrid`` over scalar
    ``minhash_jaccard`` and ``fuzz.ratio``; the fixture carries tied
    interior scores and duplicate lanes, so an all-distinct or
    endpoint-only corpus cannot pass vacuously.  Rows are inserted
    directly with distinct fake checksums: ingestion de-duplicates
    identical code to one row, which would collapse the tie lanes
    this pin exists to grade.  ``snippet_compare`` must agree
    bit-for-bit with the same scalar reference for its pair: it
    calls ``score_hybrid`` directly, so drift between the find
    loop's inlined sum and the reference function shows here.
    """
    import struct as _struct

    from resembl.core import _hybrid_upper_bound, snippet_compare, snippet_find_matches
    from resembl.scoring import score_hybrid

    def bits(value: float) -> bytes:
        return _struct.pack(">d", value)

    jaccards = [0.0, 0.1, 1 / 3, 0.5, 0.9, 0.999999, 1.0]
    weights = [0.0, 0.00011, 0.1, 0.4, 1 / 3, 0.9, 1.0]
    reassociated_differs = False
    for weight in weights:
        for jaccard in jaccards:
            want = score_hybrid(jaccard, 100.0, weight)
            got = _hybrid_upper_bound(jaccard, weight)
            assert bits(got) == bits(want), (
                f"bound bits diverged: jaccard={jaccard!r} weight={weight!r} "
                f"got {got!r}, score_hybrid {want!r}"
            )
            regrouped = min(100.0, max(0.0, (jaccard * (100 * weight)) + (100.0 * (1 - weight))))
            if jaccard not in (0.0, 1.0) and bits(regrouped) != bits(want):
                reassociated_differs = True
    if not reassociated_differs:
        _rng = random.Random(_MINHASH_SEED)
        for _ in range(4096):
            jaccard = _rng.random()
            weight = _rng.random()
            if bits(
                min(100.0, max(0.0, (jaccard * (100 * weight)) + (100.0 * (1 - weight))))
            ) != bits(score_hybrid(jaccard, 100.0, weight)):
                reassociated_differs = True
                break
    assert (
        reassociated_differs
    ), "regrouped bound already matches on this fixture; interior bit check would be vacuous"
    # Seeded random interior lanes, bit-exact against score_hybrid.
    _rng = random.Random(_MINHASH_SEED + 7)
    for _ in range(512):
        jaccard = _rng.random()
        weight = _rng.random()
        assert bits(_hybrid_upper_bound(jaccard, weight)) == bits(
            score_hybrid(jaccard, 100.0, weight)
        ), f"random bound lane diverged: jaccard={jaccard!r} weight={weight!r}"
    assert bits(_hybrid_upper_bound(-0.0, 0.4)) == bits(score_hybrid(-0.0, 100.0, 0.4))

    import json

    from rapidfuzz import fuzz
    from sqlmodel import Session, SQLModel, create_engine, select

    from resembl.core import snippet_prepare
    from resembl.models import Snippet, minhash_jaccard, minhash_pack
    from resembl.scoring import code_create_minhash

    query = "MOV EAX, 1\nMOV EBX, 2\nADD EAX, EBX\nRET"
    cand_codes = [
        query,
        "MOV EAX, 9\nMOV EBX, 2\nADD EAX, EBX\nRET",
        "MOV EAX, 9\nMOV EBX, 2\nADD EAX, EBX\nRET",
        "PUSH EBX\nPOP EBX\nXOR EAX, EAX\nRET",
        "NOP\nNOP\nNOP\nNOP\nRET",
        "\n".join(f"mov eax, {j % 3}" for j in range(16)) + "\nret",
        "\n".join(f"mov eax, {j % 3}" for j in range(16)) + "\nret",
        "JMP end\nMOV EAX, 5\nend:\nRET",
    ]
    # Small non-dyadic weight: at 0.37 every fixture lane coincidentally
    # agrees bit-for-bit under a regrouped find sum
    # (``jaccard * (100 * w)``), so this lane is what makes the find
    # bit compare fail on that fault.
    weight = 0.007945629903553046
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        rows: list[Snippet] = []
        for index, code in enumerate(cand_codes):
            item = snippet_prepare(f"rank_{index}", code, 3, 128)
            assert item is not None
            _checksum, _name, stored_code, _mh = item
            row = Snippet(
                checksum=f"fake{index:02d}",
                names=json.dumps([f"rank_{index}"]),
                code=stored_code,
                minhash=minhash_pack(code_create_minhash(code, ngram_size=3, num_perm=128)),
                tags="[]",
                collection=None,
            )
            session.add(row)
            rows.append(row)
        session.commit()
        session.expire_all()
        rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        assert len(rows) == len(cand_codes), "tie fixture rows missing; ranking check vacuous"

        def scalar_hybrid(row: Snippet) -> float:
            return score_hybrid(
                minhash_jaccard(query_packed, row.minhash),
                float(fuzz.ratio(query, row.code)),
                weight,
            )

        query_packed = minhash_pack(code_create_minhash(query, ngram_size=3, num_perm=128))
        candidate_count, matches = snippet_find_matches(
            session, query, top_n=len(rows), threshold=0.0, jaccard_weight=weight
        )
        full_sorted = sorted(rows, key=lambda row: -scalar_hybrid(row))
        # Non-candidates (no shared LSH band) are the tail rows the
        # find loop never scores; the reference keeps exactly the
        # rows find returned, in checksum (discovery) order, so a
        # flipped tie heap cannot hide behind its own output order.
        returned_checksums = {snippet.checksum for snippet, _score in matches}
        reference = [row for row in full_sorted if row.checksum in returned_checksums]
        assert len(reference) == candidate_count == len(matches), (
            f"candidate count {candidate_count} != returned {len(matches)}; "
            "reference set would be vacuous"
        )
        assert len(reference) < len(
            rows
        ), "every row became a candidate; LSH filtering untested here"
        reference_scores = [scalar_hybrid(row) for row in reference]
        assert any(
            0.0 < value < 100.0 for value in reference_scores
        ), "no interior hybrid lane; ranking bit check would be vacuous"
        assert len(reference_scores) > len(
            set(reference_scores)
        ), "no tied hybrid lane in fixture; tie-break check would be vacuous"
        assert [row.names for row, _s in matches] == [
            row.names for row in reference
        ], "find ranking diverged from scalar stable sort over the candidates"
        assert [bits(score) for _row, score in matches] == [
            bits(value) for value in reference_scores
        ], "find hybrid lanes diverged from scalar score_hybrid bits"

        # Cuts through ties: top_n=2 keeps the earliest tied leader
        # and drops the later one; top_n=6 cuts the bottom tied pair
        # the same way.  A heap keyed by plain index (or a sort keyed
        # the same wrong way) flips both cuts while the full ranking
        # above still agrees.
        for cut_n in (2, 6):
            _count_cut, cut = snippet_find_matches(
                session, query, top_n=cut_n, threshold=0.0, jaccard_weight=weight
            )
            assert [row.names for row, _s in cut] == [
                row.names for row in reference[:cut_n]
            ], f"tied cut at top_n={cut_n} diverged from the scalar stable order"
            assert [bits(score) for _row, score in cut] == [
                bits(value) for value in reference_scores[:cut_n]
            ], f"hybrid lanes at top_n={cut_n} diverged from scalar bits"

        # snippet_compare agrees bit-for-bit with the scalar reference.
        other = rows[1]
        compared = snippet_compare(session, rows[0].checksum, other.checksum, jaccard_weight=weight)
        assert compared is not None
        want_hybrid = score_hybrid(
            minhash_jaccard(rows[0].minhash, other.minhash),
            float(fuzz.ratio(rows[0].code, other.code)),
            weight,
        )
        assert bits(compared["comparison"]["hybrid_score"]) == bits(
            want_hybrid
        ), "compare hybrid lane diverged from scalar score_hybrid bits"
        assert bits(compared["comparison"]["jaccard_similarity"]) == bits(
            minhash_jaccard(rows[0].minhash, other.minhash)
        ), "compare jaccard lane diverged from scalar bits"
        self_cmp = snippet_compare(
            session, rows[0].checksum, rows[0].checksum, jaccard_weight=weight
        )
        assert self_cmp is not None
        assert bits(self_cmp["comparison"]["hybrid_score"]) == bits(
            100.0
        ), "self-compare hybrid must snap to exactly 100.0"


def test_hybrid_score_endpoints_snap_exactly() -> None:
    """A perfect or zero match scores exactly its documented endpoint.

    Pre-fix ``score_hybrid(1.0, 100.0, w)`` is ``100*w + 100*(1-w)`` in
    binary float: the clamp lifts the overshoot (w=0.0004) but not the
    undershoot (w=0.00011: 99.99999999999999, one ulp short; 246 of the
    10001 weights ``i/10000`` miss), so a perfect match shipped below
    100 beside the promised ``[0, 100]`` ceiling and the replicated
    bound arithmetic in ``core`` ranked against a different value.
    Genuine interior scores beside the snap must stay bit-identical to
    the weighted sum (48.0 at the defaults), so only the endpoints move.
    """
    import struct

    from resembl.core import _hybrid_upper_bound
    from resembl.scoring import score_hybrid

    for index in range(10001):
        weight = index / 10000
        assert (
            score_hybrid(1.0, 100.0, weight) == 100.0
        ), f"perfect match at weight {weight} must score exactly 100"
        assert (
            _hybrid_upper_bound(1.0, weight) == 100.0
        ), f"upper bound at weight {weight} must stay bit-identical to score_hybrid"
    assert score_hybrid(1.0, 100.0, 0.00011) == 100.0, "the one-ulp undershoot must snap"
    assert score_hybrid(1, 100, 0) == 100.0, "integer endpoints must snap"
    assert score_hybrid(0.0, 0.0, 0.00011) == 0.0, "zero match must score exactly 0"
    assert struct.pack(">d", score_hybrid(-0.0, -0.0, 0.4)) == struct.pack(
        ">d", 0.0
    ), "signed-zero inputs must not ship a -0.0 score"
    assert score_hybrid(0.9, 20.0) == 48.0, "genuine interior score must stay exact"
    assert score_hybrid(0.6, 80.0, 0.5) == 70.0, "genuine interior score must stay exact"
    # The ``/score`` lane inlined the same weighted sum without the
    # snap: an identical candidate at weight 0.00011 shipped
    # 99.99999999999999 beside ``snippet_compare``'s exact 100.0 for
    # the same pair.  Drive the real payload entry point so a lane
    # that drops the snap again fails from a wheel.
    from resembl.config import ResemblConfig
    from resembl.server import _score_payload

    text = "mov eax, ebx\nret\n"
    payload = _score_payload(
        {"source": text, "candidates": [text], "jaccard_weight": 0.00011},
        ResemblConfig(),
    )
    assert payload["scores"] == [
        100.0
    ], f"/score perfect match must snap to exactly 100.0, got {payload['scores']!r}"


def test_score_payload_interior_lanes_match_scalar_bits() -> None:
    """``/score`` interior lanes equal scalar ``score_hybrid`` bits.

    The endpoint pin in :func:`test_hybrid_score_endpoints_snap_exactly`
    drives ``_score_payload`` only at the perfect-match corner, where
    the snap hides the lane arithmetic.  The production ``/score``
    loop inlines the weighted sum (reassociating it as
    ``jaccard * (100 * w)`` would still snap and still pass that pin),
    so an interior regrouping would ship ``/score`` scores a few ulps
    off ``snippet_compare``'s for the same pair and weight while the
    wheel check passes.  Drive the real payload entry point over
    candidate texts whose jaccards are interior counts over 128
    (0 < j < 1, lev strictly inside (0, 100)) at the pinned weight
    below, where the regrouped form is asserted to differ from
    scalar ``score_hybrid`` on this fixture (non-vacuity), and
    compare every lane as raw float64 bits.  A blank candidate and
    the floor cut ride along so the verdict lanes beside the
    interior lanes stay pinned too.
    """
    from rapidfuzz import fuzz

    from resembl.config import ResemblConfig
    from resembl.scoring import (
        code_create_minhash,
        minhash_jaccard,
        minhash_pack,
        score_hybrid,
    )
    from resembl.server import _score_payload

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
    # Pinned below from a seeded search: at this weight the regrouped
    # product differs from scalar score_hybrid on the first interior
    # candidate, so the bit compare cannot pass over that fault.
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

    interior: list[str] = []
    for text in texts[1:]:
        jaccard = minhash_jaccard(query_packed, packed(text))
        if 0.0 < jaccard < 1.0:
            interior.append(text)
    assert interior, "no interior-jaccard candidate; /score bit check would be vacuous"
    candidates = [*interior[:3], source, "   "]
    expected: list[float | None] = []
    regrouped_differs = False
    for text in candidates:
        if not text.strip():
            expected.append(0.0)
            continue
        jaccard = minhash_jaccard(query_packed, packed(text))
        levenshtein = float(fuzz.ratio(source, text))
        expected.append(score_hybrid(jaccard, levenshtein, weight))
        regrouped = min(
            100.0,
            max(0.0, (jaccard * (100 * weight)) + (levenshtein * (1 - weight))),
        )
        want_lane = expected[-1]
        assert want_lane is not None
        if _float_bits([regrouped]) != _float_bits([want_lane]):
            regrouped_differs = True
    assert regrouped_differs, (
        "regrouped /score sum already matches scalar bits on this fixture; "
        "interior bit check would be vacuous"
    )
    assert any(
        value is not None and 0.0 < value < 100.0 for value in expected
    ), "no interior expected lane; /score bit check would be vacuous"
    payload = _score_payload(
        {"source": source, "candidates": candidates, "jaccard_weight": weight},
        config,
    )
    scores = payload["scores"]
    assert len(scores) == len(expected), f"/score lanes dropped: {scores!r} vs {expected!r}"
    for index, (got, want) in enumerate(zip(scores, expected, strict=True)):
        assert want is not None and got is not None, f"/score lane {index} nulled unexpectedly"
        assert _float_bits([got]) == _float_bits([want]), (
            f"/score lane {index}: interior bits diverged from scalar score_hybrid "
            f"(got {got!r}, want {want!r}, weight {weight!r})"
        )
    # Floor cut: a positive floor nulls the lanes below it and leaves
    # the perfect-match lane exact beside them.
    floored = _score_payload(
        {
            "source": source,
            "candidates": candidates,
            "jaccard_weight": weight,
            "jaccard_floor": 0.999,
        },
        config,
    )
    assert floored["scores"][-2] == 100.0, "perfect-match lane must stay exact under the floor"
    assert floored["scores"][-1] is None, "blank candidate under a floor must stay None"


def test_content_length_parse_refuses_only_unusable_lengths() -> None:
    """Zero-padded lengths parse; unbounded digit runs refuse cleanly.

    Pre-fix ``int()`` refused any digit run past
    ``sys.get_int_max_str_digits`` (4300) with ``ValueError``, so a
    zero-padded header (5001 chars naming length 5) was ruled
    malformed and its connection closed over padding, not over size.
    A genuine 5000-digit run names a length over every body cap and
    must still refuse as ``ValueError`` (the callers' malformed/close
    path), never materialize, and genuine lengths beside the refusals
    must stay exact.
    """
    from resembl.server import _content_length_parse

    assert _content_length_parse("0005") == 5, "genuine zero-padded length must parse"
    assert (
        _content_length_parse("0" * 5000 + "5") == 5
    ), "length padded past the digit limit must parse by value"
    assert _content_length_parse(" 42\t") == 42, "genuine padded length must parse"
    for bad in ("9" * 5000, "18446744073709551616", "-1", "", "1_0"):
        try:
            _content_length_parse(bad)
        except ValueError:
            continue
        raise AssertionError(f"unusable length {bad[:12]!r} must be refused as ValueError")


def test_serve_port_file_out_of_range_reads_as_no_server() -> None:
    """A planted out-of-range port file cannot wedge ``serve``.

    Pre-fix ``serve`` read the advertisement with a bare ``int()``
    (accepting ``1_024``/``+1024``/``-1``) and probed whatever came
    back: a negative value failed closed on the probe's ``gaierror``
    instead of reading as the malformed file it is, and an
    out-of-range value wedged every later start behind a foreign
    listener.  Beside each such file, a genuine live peer must still
    refuse the second start, so treating every advertisement as
    stale would fail here.  The refusal must also release the
    advertisement lock: a restart in this process after the peer
    exits succeeds only if the refused start did not leak it.
    """
    import os
    import socket
    import tempfile

    from sqlmodel import SQLModel, create_engine

    import resembl.models  # noqa: F401  (registers every table)
    from resembl.paths import cache_dir_get, server_port_path
    from resembl.server import serve

    db_dir = tempfile.mkdtemp()
    db_url = f"sqlite:///{db_dir}/serve.db"
    bootstrap = create_engine(db_url)
    SQLModel.metadata.create_all(bootstrap)
    bootstrap.dispose()
    port_file = server_port_path(db_url, cache_dir_get())
    os.makedirs(os.path.dirname(port_file), exist_ok=True)

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    foreign_port = int(listener.getsockname()[1])
    try:
        with open(port_file, "w", encoding="utf-8") as f:
            f.write(str(foreign_port))
        try:
            serve(db_url, port=0)
        except ValueError:
            pass
        else:
            raise AssertionError("a listening peer must still refuse a second serve")
    finally:
        listener.close()
    os.remove(port_file)
    httpd = serve(db_url, port=0)
    httpd.server_close()
    for malformed in ("-1", "22", "1_024", "+2048", "99999", "not-a-port"):
        with open(port_file, "w", encoding="utf-8") as f:
            f.write(malformed)
        httpd = serve(db_url, port=0)
        httpd.server_close()


def test_worker_band_count_respects_affinity_cap() -> None:
    """Band sizing caps at affinity CPUs, falls through, never below 1.

    Every pooled form sizes its pool from ``available_cpu_count``
    (import, ``db_reindex``, the auto-reindex in find/serve startup).
    A machine-wide ``cpu_count`` sizing would still pass the
    banded-byte pins (they inject their own job counts) while a
    pinned process (``taskset -c 0-1`` on a many-core box) spawned
    far more bands than cores.  Pin the fallback chain the
    ``tests/`` suite pins, from a wheel: affinity-aware count first,
    a ``None`` answer falls through to the affinity mask (ahead of
    ``cpu_count``), a raising/empty mask falls through to
    ``cpu_count``, and 0/empty answers floor at 1 so no caller gets
    a zero-sized pool.  ``adaptive_worker_count`` then caps at that
    count with its ~100-items-per-worker threshold (99 items stay
    single-process, 100 earn a second band), floored at 1 even for
    a zero-CPU caller.  Non-vacuity: the machine-wide counts in the
    fixtures (64/9) differ from every expected cap, so a
    ``cpu_count``-first or no-fallthrough sizing fails.
    """
    from resembl.core import adaptive_worker_count, available_cpu_count

    # Zero from the preferred source floors at 1, never a 0-band pool.
    with patch("resembl.core.os.process_cpu_count", return_value=0, create=True):
        assert available_cpu_count() == 1, "zero affinity count must floor at 1 band"
    # Missing process_cpu_count: the affinity mask wins over cpu_count.
    with (
        patch("resembl.core.os.process_cpu_count", None, create=True),
        patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2}, create=True),
        patch("resembl.core.os.cpu_count", return_value=64),
    ):
        assert available_cpu_count() == 3, "affinity mask must cap bands, not cpu_count"
    # Indeterminable (None) preferred count falls through to the mask.
    with (
        patch("resembl.core.os.process_cpu_count", return_value=None, create=True),
        patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2, 3}, create=True),
        patch("resembl.core.os.cpu_count", return_value=64),
    ):
        assert available_cpu_count() == 4, "None affinity count must fall through to the mask"
    # Raising/empty mask falls through to cpu_count; zero floors at 1.
    with (
        patch("resembl.core.os.process_cpu_count", None, create=True),
        patch("resembl.core.os.sched_getaffinity", side_effect=OSError("no affinity"), create=True),
        patch("resembl.core.os.cpu_count", return_value=9),
    ):
        assert available_cpu_count() == 9, "failed affinity mask must fall through to cpu_count"
    with (
        patch("resembl.core.os.process_cpu_count", None, create=True),
        patch("resembl.core.os.sched_getaffinity", return_value=set(), create=True),
        patch("resembl.core.os.cpu_count", return_value=0),
    ):
        assert available_cpu_count() == 1, "empty mask and zero cpu_count must floor at 1"
    # Threshold and cap: one worker per ~100 items, capped, floored.
    assert adaptive_worker_count(10_000, 3) == 3, "band count must cap at the CPU count"
    assert adaptive_worker_count(99, 8) == 1, "below ~100 items must stay single-process"
    assert adaptive_worker_count(100, 8) == 2, "100 items must earn a second band"
    assert adaptive_worker_count(0, 8) == 1, "no work must still floor at 1 band"
    assert adaptive_worker_count(10_000, 0) == 1, "zero-CPU caller must floor at 1 band"
    # Explicit ``--jobs`` caps at the same affinity count in both pools:
    # ``--jobs 64`` under a 2-CPU mask must not spawn 64 bands, while
    # ``jobs <= 0`` keeps its sequential meaning and a genuine small
    # request stays exact.  Driven through the shipped entry points
    # with a recording pool, so a machine-wide ``cpu_count`` sizing or
    # an uncapped explicit request fails here.
    import resembl.cli as cli_module

    seen: dict[str, int] = {}

    class _FakeSession:
        def rollback(self) -> None:
            return None

        def commit(self) -> None:
            return None

        def expunge_all(self) -> None:
            return None

    class _RecordingPool:
        def __init__(  # pylint: disable=unused-argument
            self,
            max_workers: int | None = None,
            mp_context: object = None,
            **_kw: object,
        ) -> None:
            seen["workers"] = int(max_workers or 0)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def map(self, fn: Callable[[object], object], items: list[object]) -> list[object]:
            return [fn(x) for x in items]

        def submit(self, fn: Callable[..., object], *args: object) -> object:
            from concurrent.futures import Future

            fut: Future[object] = Future()
            try:
                fut.set_result(fn(*args))
            except BaseException as exc:  # pylint: disable=broad-except
                fut.set_exception(exc)
            return fut

    with (
        patch("resembl.core.os.process_cpu_count", return_value=2, create=True),
        patch.object(cli_module, "ProcessPoolExecutor", _RecordingPool),
    ):
        # reindex: capture the pool size db_reindex receives.
        captured: dict[str, object] = {}

        def _fake_reindex(_session: object, **kw: object) -> dict[str, object]:
            captured.update(kw)
            return {"num_reindexed": 0, "time_elapsed": 0.0}

        with (
            patch.object(cli_module, "_confirm", lambda *a, **k: None),
            patch.object(cli_module, "db_reindex", _fake_reindex),
            patch.object(cli_module.state, "session", object(), create=True),
            patch.object(cli_module.state, "format", "table"),
            patch.object(cli_module.state, "quiet", True),
        ):
            cli_module.reindex(force=True, jobs=64)
            assert captured.get("jobs") == 2, "explicit reindex jobs must cap at affinity CPUs"
            cli_module.reindex(force=True, jobs=1)
            assert captured.get("jobs") == 1, "genuine small reindex jobs must stay exact"
            cli_module.reindex(force=True, jobs=0)
            assert captured.get("jobs") == 0, "jobs=0 must keep its sequential meaning"
        # Import pool: same cap, driven through the shipped command
        # with a recording pool over a real 3-file directory.
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            for i in range(3):
                Path(tmp, f"f{i}.asm").write_text("NOP\nRET\n", encoding="utf-8")
            flushed: list = []

            def _fake_add_batch(
                _session: object, rows: list[object], **_kw: object
            ) -> dict[str, object]:
                flushed.extend(rows)
                return {"added": len(rows), "aliased": 0}

            with (
                patch.object(cli_module, "snippet_add_batch", _fake_add_batch),
                patch.object(cli_module.state, "session", _FakeSession(), create=True),
                patch.object(cli_module.state, "format", "table"),
                patch.object(cli_module.state, "quiet", True),
            ):
                cli_module.import_cmd(path=tmp, force=True, jobs=64)
            assert seen.get("workers") == 2, "explicit import jobs must cap at affinity CPUs"


def test_request_seconds_decides_nothing_under_pinned_or_poisoned_clock() -> None:
    """Pinned/backwards request durations ship no figure, genuine stays exact.

    Pre-fix ``request_seconds`` returned ``monotonic_now() - start``
    unconditionally: under ``RESEMBL_NOW`` that is 0.0 by construction,
    so ``log_request`` printed ``in 0.000s`` as a measured instant
    answer (and the find-batch failure log printed ``after 0.000s``)
    beside genuine measurements — the same false-fast verdict
    ``_health_latency`` refuses and ``record_request`` counts unknown.
    A backwards/non-finite reading likewise shipped a negative/``inf``
    figure to ``%.3fs`` instead of the unknown form.  Each refusal is
    driven at the real entry point with a genuine reading beside it,
    so flattening every duration to ``None`` fails here as well.
    """
    import os

    from resembl import server as server_module
    from resembl.server import _FindHandler

    handler = object.__new__(_FindHandler)
    handler._request_start = 100.0  # pylint: disable=protected-access
    previous = os.environ.get("RESEMBL_NOW")
    try:
        os.environ["RESEMBL_NOW"] = "2024-01-01T00:00:00+00:00"
        assert handler.request_seconds() is None, "pinned request duration must decide nothing"
    finally:
        if previous is None:
            os.environ.pop("RESEMBL_NOW", None)
        else:
            os.environ["RESEMBL_NOW"] = previous
    for bad_now in (float("nan"), float("inf"), 50.0):
        with patch.object(server_module, "monotonic_now", return_value=bad_now):
            assert (
                handler.request_seconds() is None
            ), f"unusable request reading {bad_now!r} must decide nothing"
    with patch.object(server_module, "monotonic_now", return_value=101.5):
        assert handler.request_seconds() == 1.5, "genuine request duration must stay exact"
    handler._request_start = None  # pylint: disable=protected-access
    with patch.object(server_module, "monotonic_now", return_value=101.5):
        assert handler.request_seconds() is None, "unstarted clock must decide nothing"


def test_signed_zero_durations_decide_nothing_in_server_paths() -> None:
    """``-0.0`` elapsed decides nothing everywhere a duration ships.

    ``-0.0 >= 0`` is true, so a bare ``isfinite and >= 0`` probe counted a
    ``-0.0`` clock reading as a genuine fastest verdict: ``/health``
    shipped ``-0.0`` ms, metrics rendered ``uptime -0.000``, and
    ``record_request(-0.0)`` bucketed it as an instant answer.  The CLI
    text lanes already refused it (``_usable_duration`` sign probe); the
    server producers now match.  A genuine ``+0.0`` stays exact beside
    each refusal.
    """
    from resembl import server as server_module
    from resembl.server import _FindHandler, _health_latency, _ServerMetrics

    with patch.object(server_module, "monotonic_now", return_value=-0.0):
        assert _health_latency(0.0) is None, "-0.0 health latency must decide nothing"
        metrics = _ServerMetrics()
        metrics._started = 0.0  # pylint: disable=protected-access
        assert metrics.uptime_seconds() is None, "-0.0 uptime must decide nothing"
        assert not any(
            line.startswith("resembl_server_uptime_seconds ")
            for line in metrics.render().splitlines()
        ), "signed-zero uptime must be omitted, not rendered -0.000"
        handler = _FindHandler.__new__(_FindHandler)
        handler._request_start = 0.0  # pylint: disable=protected-access
        assert handler.request_seconds() is None, "-0.0 request duration must decide nothing"
    with patch.object(server_module, "monotonic_now", return_value=0.0):
        assert _health_latency(0.0) == 0.0, "genuine +0.0 health latency must stay exact"
    signed = _ServerMetrics()
    signed.record_request("/find", 200, -0.0)
    body = signed.render()
    assert (
        "resembl_server_request_latency_unknown_total 1" in body
    ), "-0.0 recorded duration must count unknown, never an instant answer"
    assert (
        'resembl_server_request_duration_seconds_count{path="/find"}' not in body
    ), "-0.0 must not enter any duration bucket"
    genuine = _ServerMetrics()
    genuine.record_request("/find", 200, 0.0)
    assert (
        'resembl_server_request_duration_seconds_count{path="/find"} 1' in genuine.render()
    ), "genuine +0.0 duration must still bucket exactly"


_CHECKS = (
    test_fingerprint_constants_match_golden_lanes,
    test_minhash_new_template_lanes_match_fresh_draw,
    test_pack_refuses_out_of_uint32_lanes_and_numpy_scalars_score,
    test_normalized_find_jaccards_chunk_independent_and_bit_exact,
    test_banded_reindex_matches_one_thread_bytes_every_job_once,
    test_banded_reindex_at_cap_applies_bands_in_submission_order,
    test_minhash_batch_fold_matches_scalar_packed_bytes,
    test_banded_import_matches_one_thread_bytes_every_job_once,
    test_raw_find_jaccards_chunk_independent_and_bit_exact,
    test_jaccard_batch_lanes_match_scalar_bits_on_tied_lanes,
    test_jaccard_batch_refuses_malformed_candidates_like_scalar,
    test_candidate_blobs_scorable_refuses_unusable_counts_like_scalar,
    test_batch_refuses_malformed_candidate_in_later_chunk_like_scalar,
    test_packed_lane_forms_match_scalar_bits_at_uint32_extremes,
    test_object_jaccard_lanes_match_scalar_bits,
    test_optimal_param_lanes_match_scalar_fsum_reference,
    test_quad_nodes_weights_lanes_match_golden_bits,
    test_similarity_estimate_width_tie_keeps_earliest_width,
    test_similarity_estimate_lanes_match_exact_rational_mean,
    test_similarity_estimate_mixed_sample_skips_corrupt_and_stale_lanes,
    test_update_batch_multipass_matches_scalar_update_bits,
    test_band_buckets_slice_lanes_exactly_including_tail,
    test_query_bands_past_chunk_seam_return_exact_candidate_set,
    test_server_latency_figures_never_render_inf,
    test_no_verdict_duration_figures_are_nulled_or_omitted,
    test_text_duration_rows_never_render_non_finite_figures,
    test_backup_refuses_non_integer_keep_before_any_work,
    test_add_batch_refuses_unusable_batch_size_and_inserts_genuine_rows,
    test_snippet_list_clamps_window_bounds_to_sql_int_range,
    test_fetch_bounds_refuse_non_integers_and_clamp_huge_ints,
    test_score_color_refuses_non_numbers_and_find_threshold_exits,
    test_verdictless_figures_null_every_poisoned_shape,
    test_pinned_uptime_omitted_from_health_and_metrics,
    test_unusable_uptime_and_pinned_text_rows_decide_nothing,
    test_no_work_producers_ship_no_duration_verdict,
    test_stored_counts_are_never_truncated_to_identity,
    test_serve_port_file_out_of_range_reads_as_no_server,
    test_numeric_parsers_refuse_non_decimal_spellings,
    test_hybrid_score_endpoints_snap_exactly,
    test_score_payload_interior_lanes_match_scalar_bits,
    test_hybrid_bound_and_find_ranking_match_scalar_bits,
    test_content_length_parse_refuses_only_unusable_lengths,
    test_worker_band_count_respects_affinity_cap,
    test_request_seconds_decides_nothing_under_pinned_or_poisoned_clock,
    test_signed_zero_durations_decide_nothing_in_server_paths,
)


def main() -> int:
    """Run every lane-contract check; return 0 only if all pass."""
    for check in _CHECKS:
        check()
        print(f"PASS {check.__name__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
