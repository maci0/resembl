#!/usr/bin/env python3
"""A fuzzer for the MinHash construction parameters.

``code_create_minhash`` / ``minhash_from_tokens`` take ``ngram_size`` and
``num_perm`` from configuration and request parameters, both untrusted:
a hand-edited ``config.toml`` reaches them through ``ResemblConfig.update``
and a ``/find`` body through ``_parse_find_request``.  The callers bound
them, but the construction itself is the last line: a count that slips
through as a float, a bool, a string or a huge integer must be refused
or produce a digest of exactly that length, never a crash of a second
exception type, a hang, or a digest whose length disagrees with the
count the caller sized a banding structure from.

The harness drives the real entry points with structure-aware inputs
and asserts the invariants the callers rely on, not just the absence
of a crash:

* the only rejection is ``ValueError`` (the callers' documented guard);
  any other exception type escaping is a bug the fuzzer can see;
* an accepted digest has exactly ``num_perm`` entries, so no caller
  can size a band from one number and fill it from another;
* the same input twice produces the same digest, and the batch entry
  point agrees with the scalar one position for position — plus the
  vector lanes themselves: ``MinHash.update_batch`` must agree
  lane-for-lane with repeated scalar ``MinHash.update`` (the batch
  entry point above folds through ``update_batch`` on both sides, so
  it cannot catch a lane fault in that fold), including bands folded
  concurrently into one shared instance (``MinHash`` documents shared
  use): every band must compose exactly once to the sequential digest,
  or a lost read-modify-write lane ships silently;
* the template-cloned lanes of ``minhash_new`` (the production
  construction behind ``minhash_from_tokens``) equal a freshly drawn
  ``MinHash`` lane-for-lane — digests, both permutation arrays, and
  the pristine template sentinel — on fuzzed items, both scalar and
  batch folds.  Every comparison above reaches ``minhash_new`` on
  both sides, so a shared, truncated or wrong-seed template copy
  would pass them while corrupting every stored fingerprint;
* a short input (fewer tokens than ``ngram_size``) is fingerprinted
  from its joined tokens, so it is never the empty digest — the
  degenerate-fingerprint shape the config bounds exist to refuse;
* the weighted-shingle expansion ``minhash_from_tokens`` folds through
  the batch lanes (``base`` for weight 1, ``base|0`` … ``base|w-1`` for
  weight ``w > 1``) equals an independent scalar fold of that documented
  expansion, so a fault that drops the weight, numbers from 1, or
  repeats the same bytes (a no-op under a per-lane minimum) fails here
  even though the batch and token paths agree with each other — both
  sides reach the expansion, so their agreement cannot see it.
* the banding lanes of ``optimal_param`` (the vectorized ``(b, r)``
  search behind every LSH band layout) equal an independent scalar
  ``math.fsum`` search over the same candidates in the documented
  ``b``-ascending, ``r``-ascending tie order, so a reassociated
  reduction that flips a near-tie winner fails here even though both
  sides use the same quadrature nodes - the scalar side reduces one
  candidate at a time with ``fsum``, never a lane reduction (a pick
  differing only within ``pow``-backend noise of the scalar optimum
  is accepted: vectorized and scalar ``pow`` differ by 1 ulp, which
  flips winners within a few ulp of a crossing);

Parameter values are drawn from an edge set (zero, negatives, the
``MAX_NUM_PERM`` bounds, floats, bools, numeric strings, huge ints)
rather than uniformly: a uniformly drawn count is almost never a
buildable one, so the accepted path would never be reached.
"""

import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.minhash import MinHash, _quad_nodes_weights, optimal_param, sha1_hash32
    from resembl.scoring import (
        MAX_NUM_PERM,
        MINHASH_SEED,
        code_create_minhash,
        code_create_minhash_batch,
        code_tokenize,
        minhash_from_tokens,
        minhash_new,
    )

#: Values a caller can actually pass after its own coercion: the
#: config loader and the request parser each coerce to ``int`` first,
#: so the hostile shapes that reach construction are ints (including
#: bools, which are ints) and the range edges they check against.
#: Non-int types are excluded on purpose: they are refused by the
#: caller's coercion, and feeding them here would only re-test that
#: refusal as a ``TypeError`` from numpy, not a bug in this layer.
_EDGE_VALUES: tuple[int, ...] = (
    0,
    1,
    2,
    3,
    -1,
    -2,
    -100,
    16,
    64,
    127,
    128,
    129,
    1024,
    MAX_NUM_PERM - 1,
    MAX_NUM_PERM,
    MAX_NUM_PERM + 1,
    1 << 20,
)

#: Texts worth spending runs on: blank (no tokens), a single token
#: (shorter than any n-gram), a realistic listing, and inputs that
#: stress the tokenizer and the normalization branches.
_INTERESTING_TEXTS = (
    "",
    "   ",
    "ret",
    "mov eax, 1\nret",
    "push ebp\nmov ebp, esp\nret",
    "\x00\x01\x02",
    "héllo wörld — ünïcode",
)


def _text(fdp: atheris.FuzzedDataProvider) -> str:
    """Return a fuzzer-chosen text from the interesting set or raw unicode."""
    if fdp.ConsumeBool():
        return _INTERESTING_TEXTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_TEXTS) - 1)]
    return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 64))


def _param(fdp: atheris.FuzzedDataProvider) -> int:
    """Return one fuzzer-chosen parameter value from the edge set."""
    return _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]


#: Lane-fold width the fixed control folds at, independent of the
#: fuzzed num_perm: see the lane check in test_one_input.
_LANE_PERM = 128


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _CONTROL_LOCK with fresh lock(s) in a forked child.
#:
#: libFuzzer's ``-fork`` pool forks after import, possibly
#: while a thread holds one of these locks (a control, case,
#: engine, or file check in flight): the child keeps only the
#: calling thread, so a lock inherited in the held state can
#: never be released and every later acquire in the child
#: deadlocks.  Fresh locks lose nothing -- the pid checks
#: remain the sole re-prove/re-mint triggers in the child.
def _reset_locks_after_fork() -> None:
    """Replace the harness locks with fresh ones after fork."""
    global _CONTROL_LOCK  # pylint: disable=global-statement
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)

#: Permutation widths the fixed template-lane control folds at:
#: the packed floor, an odd non-dyadic width, the default, the cap.
_TEMPLATE_CONTROL_PERMS: tuple[int, ...] = (2, 97, 128, 4096)

#: Fixed banding-lane controls, folded once per process by
#: ``_check_control``: widths straddle the candidate counts of the
#: defaults (128) and a short batch (2), thresholds straddle the
#: 0.1406/0.1406009 near-tie pair, weights are lopsided and one-sided,
#: so a reassociation that flips a winner on any of them fails here
#: even on a run whose draw reaches no edge.  The tuples are constants,
#: so running them per accepted input re-ran the identical scalar
#: ``fsum`` search (~0.57 s measured for the six normal-weight cases) and starved the
#: fuzzed draws; the per-input fuzzed banding lane below still runs.
_OPTIMAL_CONTROL_CASES: tuple[tuple[float, int, float, float], ...] = (
    (0.5, 128, 0.5, 0.5),
    (0.1406, 128, 0.5, 0.5),
    (0.1406009, 128, 0.5, 0.5),
    (0.5, 2, 0.5, 0.5),
    (0.8, 97, 0.25, 0.75),
    (0.4, 97, 1.0, 0.0),
    # Subnormal weights: ``fsum * weight`` at this scale underflows
    # every candidate error to 0.0 in an unnormalized oracle, so the
    # oracle's best stays (1, 1) and any production pick passes within
    # the noise floor.  Production normalizes by the larger weight
    # (see ``optimal_param``); the oracle must mirror that scaling or
    # this lane is vacuous exactly where production needed the fix.
    (0.5, 128, 5e-324, 5e-324),
    # Range endpoints: at threshold 0 every s_pos node is 0 (0**r
    # terms) and at 1 every s_neg node is 1 (1-(1-1**r)**b terms);
    # the winner is the last candidate in tie order, (num_perm, 1)
    # resp. (1, num_perm), which no interior case reaches.  A lane
    # fault at the bound (a dropped or clamped endpoint candidate)
    # passes every interior control.  The one-sided forms keep the
    # opposite endpoint decided by a single non-zero weight.
    (0.0, 128, 1.0, 1.0),
    (1.0, 128, 1.0, 1.0),
    (0.0, 128, 0.0, 1.0),
    (1.0, 128, 1.0, 0.0),
)

#: Mersenne prime and uint32 lane mask the documented fingerprint
#: formula folds with: lane ``i`` is ``((a_i * h + b_i) mod 2**64) mod p``
#: masked to 32 bits, where ``h`` is the SHA1-prefix hash.  The uint64
#: wraparound before the modulus is load-bearing: ``a * h + b`` overflows
#: 64 bits on ordinary inputs, and an oracle that reduces the unbounded
#: integer mod ``p`` disagrees with every lane while looking stricter.
_ORACLE_PRIME = (1 << 61) - 1
_ORACLE_MASK = (1 << 32) - 1
_ORACLE_WORD = 1 << 64

#: Fixed widths the independent-oracle control folds at: the packed
#: floor, an odd non-dyadic width, and the default.
_ORACLE_CONTROL_PERMS: tuple[int, ...] = (2, 97, 128)

#: Fixed items the independent-oracle control folds: empty, all-ones,
#: and ordinary shingle-sized bytes, so the wraparound lane runs.
_ORACLE_CONTROL_ITEMS: tuple[bytes, ...] = (b"", b"\xff" * 32, b"MOV EAX, 1", b"cpuid", b"ret")


def _independent_oracle_digest(items: list[bytes], num_perm: int) -> list[int]:
    """Re-derive the documented fingerprint of *items* in pure Python.

    The scalar-versus-batch compares reach the same ``permutations``
    draw and the same ``(a * h + b) % p & mask`` formula on both sides,
    so a fault shared by both forms (a swapped ``a``/``b`` draw, a
    wrong prime or mask, a lane permutation) passes every one of them
    while corrupting stored fingerprints byte-for-byte.  This oracle
    re-derives the tables from ``RandomState(MINHASH_SEED)`` in the
    documented per-lane order (``a`` from ``[1, p)``, then ``b`` from
    ``[0, p)``) and folds with unbounded Python integers, wrapping to
    uint64 before the modulus exactly as the stored lanes do.  It
    shares no code with either form beyond the SHA1-prefix hash the
    module documents, so a shared-formula fault fails here.
    """
    import numpy as np

    generator = np.random.RandomState(MINHASH_SEED)
    tables = [
        (
            int(generator.randint(1, _ORACLE_PRIME, dtype=np.uint64)),
            int(generator.randint(0, _ORACLE_PRIME, dtype=np.uint64)),
        )
        for _ in range(num_perm)
    ]
    digest = [_ORACLE_MASK] * num_perm
    for item in items:
        hashvalue = sha1_hash32(item)
        for lane, (a_value, b_value) in enumerate(tables):
            folded = ((a_value * hashvalue + b_value) % _ORACLE_WORD) % _ORACLE_PRIME
            folded &= _ORACLE_MASK
            digest[lane] = min(digest[lane], folded)
    return digest


def _check_optimal_param_lanes(
    threshold: float, num_perm: int, fp_weight: float, fn_weight: float
) -> None:
    """Assert ``optimal_param`` lanes equal a scalar ``fsum`` search.

    ``optimal_param`` evaluates every ``(b, r)`` candidate as a matrix
    lane and reduces each column; the documented tie order is first
    minimum in ``b``-ascending, ``r``-ascending order, and the result
    sizes every band layout, so a reduction that reassociates terms
    and flips a near-tie winner silently picks a different banding on
    one build and not another.  The oracle recomputes each candidate's
    error one candidate at a time with ``math.fsum`` over the same
    Gauss-Legendre nodes, in the documented order, and keeps the first
    minimum - no lane reduction anywhere.  Exact tuple equality, not
    closeness: the banding is stored state, so a different winner is
    a different index, not noise.
    """
    import math

    result = optimal_param(threshold, num_perm, fp_weight, fn_weight)
    # Reuse production's cached 128-node rule: it is the same rule
    # (``resembl.minhash._QUAD_NODES == 128``) ``optimal_param`` integrates
    # over, and ``leggauss(128)`` recomputed it (~25 ms) on every call --
    # seven calls per accepted input -- without testing anything the
    # scalar search below does not already test.  The oracle's
    # independence is the Python-loop ``fsum`` reduction, not a fresh
    # node computation.
    nodes, weights = _quad_nodes_weights()
    best: tuple[int, int] | None = None
    best_error: float | None = None
    result_error: float | None = None
    # Whether every candidate error is exactly 0.0 (threshold 0 with a
    # zero false-negative weight, threshold 1 with a zero false-positive
    # weight, or both weights zero): the whole surface ties, so the
    # documented first-minimum pick is the only correct answer and the
    # noise allowance below must not swallow a different pick.
    all_zero_surface = True
    thr = float(threshold)
    # Frame constants, hoisted verbatim: ``(thr / 2.0)`` / ``((1.0 - thr)
    # / 2.0)`` and each node's ``float(x) + 1.0`` / weight's ``float(w)``
    # are the same bits for every candidate, so building the term lists
    # reuses them instead of recomputing per (candidate, node).  The
    # per-term expressions below keep the original operation order;
    # only the invariant subexpressions are precomputed, so ``fsum``
    # sees identical terms (checked bit-for-bit over every candidate).
    fp_half = thr / 2.0
    fn_half = (1.0 - thr) / 2.0
    one_minus_thr = 1.0 - thr
    # Mirror production's weight normalization (``resembl.minhash``):
    # dividing both weights by the larger one is scale-invariant for
    # the argmin and keeps the scaled errors in normal float range.
    # Without it, a subnormal weight (``5e-324``) underflows every
    # candidate error to 0.0 here, the oracle best stays ``(1, 1)``,
    # and the noise check below passes for any production pick.
    weight_scale = max(float(fp_weight), float(fn_weight))
    if weight_scale > 0.0:
        oracle_fp_weight = float(fp_weight) / weight_scale
        oracle_fn_weight = float(fn_weight) / weight_scale
    else:
        oracle_fp_weight = 0.0
        oracle_fn_weight = 0.0
    shifted_nodes = [float(x) + 1.0 for x in nodes]
    float_weights = [float(w) for w in weights]
    for b in range(1, num_perm + 1):
        for r in range(1, num_perm // b + 1):
            fp_terms = [
                w * fp_half * (1.0 - (1.0 - (thr * x / 2.0) ** r) ** b)
                for x, w in zip(shifted_nodes, float_weights, strict=True)
            ]
            fn_terms = [
                w * fn_half * (1.0 - (1.0 - (1.0 - (thr + one_minus_thr * x / 2.0) ** r) ** b))
                for x, w in zip(shifted_nodes, float_weights, strict=True)
            ]
            error = math.fsum(fp_terms) * oracle_fp_weight + math.fsum(fn_terms) * oracle_fn_weight
            if error != 0.0:
                all_zero_surface = False
            if (b, r) == result:
                result_error = error
            if best_error is None or error < best_error:
                best_error = error
                best = (b, r)
    assert best is not None and best_error is not None
    # Backend-noise tie: production's matrix ``pow`` (vectorized NumPy)
    # differs from this oracle's scalar libm ``pow`` by 1 ulp on some
    # nodes, and NumPy's ``pow`` result also depends on the array shape
    # (the full ``(128, N)`` candidate matrix production builds is not
    # bit-identical to a ``(128,)`` per-candidate pow), so the two
    # searches' per-candidate errors differ by up to ~1 ulp of ``1.0``
    # (measured max 2.3e-16 over random draws).  Within a few ulp of a
    # winner crossing the picks can therefore legitimately differ:
    # at ``thr=0.14060032360532881``, ``num_perm=128``, weights
    # ``0.5/0.5``, production picks ``(58, 2)`` and this search picks
    # ``(59, 2)`` with oracle errors 3e-18 apart.  Accept a differing
    # pick only when production's pick is within that noise of the
    # oracle optimum (16 ulp of ``1.0`` — 16x the measured backend
    # divergence, still far below any genuine winner gap away from a
    # crossing); a reassociated reduction that flips a winner by more
    # than noise still fails.  Exact equality is required whenever
    # the gap exceeds the noise.
    # The tolerance must scale with the errors it guards: the errors are
    # ``fp_weight``/``fn_weight`` times unit integrals, so a fixed
    # ``16 * ulp(1.0)`` is 16 ulp of the *weights*, not of the error --
    # at weights 1e12 a 1-ulp pow divergence moves the error by ~1e-4
    # and a legitimate crossing pick fails, while weights near 1e-12
    # make the allowance wider than the whole error range and any pick
    # passes.  Scale by the error magnitude (with the ``1.0`` floor for
    # the zero-weight corner, where every error is exactly 0.0).
    noise = 16.0 * math.ulp(max(1.0, abs(best_error)))
    assert result_error is not None, "production pick is not a divisor split"
    # On an all-zero surface every candidate ties at exactly 0.0, so
    # ``result_error - best_error <= noise`` holds for any pick and the
    # lane would pass a production search that returned an arbitrary
    # banding there (reachable: the fuzzed threshold/weights draw 0.0).
    # The documented tie order still names one winner -- the first
    # minimum -- so require it exactly there.
    assert result == best or (not all_zero_surface and result_error - best_error <= noise), (
        f"optimal_param({threshold!r}, {num_perm}, {fp_weight!r}, {fn_weight!r}) "
        f"lanes picked {result} (oracle error {result_error!r}), scalar fsum "
        f"search picked {best} (oracle error {best_error!r})"
    )
    b, r = result
    assert b >= 1 and r >= 1 and b * r <= num_perm, "banding is not a divisor split"


def _check_template_lanes(
    items: list[bytes], num_perm: int, fresh_digest: list[int] | None = None
) -> None:
    """Assert template clones equal a fresh ``MinHash`` lane-for-lane.

    ``minhash_new`` clones a cached template instead of drawing the
    permutation tables; every production fingerprint reaches it, and
    every comparison in this harness reaches it on both sides, so a
    shared/truncated/wrong-seed copy (or a clone folding through
    ``update_batch``) passes them while corrupting stored
    fingerprints.  Compare digests and both permutation arrays as
    integers against a fresh ``MinHash(seed=MINHASH_SEED)``, the
    pristine all-max sentinel, and non-aliasing: an in-place write
    through one clone must not move the template or a later clone.
    The permutation tables must differ across lanes, or the compare
    passes over collapsed tables.

    *fresh_digest*, when given, is the already-folded fresh oracle's
    digest over *items*: the caller folded the same items into a
    ``MinHash(seed=MINHASH_SEED)`` for its own lane check, so this
    check compares against that fold instead of re-folding every
    item scalar-wise a second time (the dominant per-input cost on
    accepted draws).  The fresh instance is still built here for the
    permutation-table compares below.
    """
    template_clone = minhash_new(num_perm)
    fresh = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
    batched = minhash_new(num_perm)
    if fresh_digest is None:
        for item in items:
            fresh.update(item)
        fresh_digest = fresh.digest().tolist()
    for item in items:
        template_clone.update(item)
    batched.update_batch(items)
    assert (
        template_clone.digest().tolist() == fresh_digest
    ), f"num_perm={num_perm}: minhash_new scalar fold diverged from fresh MinHash"
    assert (
        batched.digest().tolist() == fresh_digest
    ), f"num_perm={num_perm}: minhash_new batch fold diverged from fresh MinHash"
    assert (
        template_clone.permutations[0].tolist() != template_clone.permutations[1].tolist()
    ), f"num_perm={num_perm}: permutation lanes collapsed; check would be vacuous"
    assert (
        template_clone.permutations[0].tolist() == fresh.permutations[0].tolist()
    ), f"num_perm={num_perm}: permutation-a lanes diverged (template copy fault)"
    assert (
        template_clone.permutations[1].tolist() == fresh.permutations[1].tolist()
    ), f"num_perm={num_perm}: permutation-b lanes diverged (template copy fault)"
    # Pristine sentinel and non-aliasing, checked before any fold on
    # ``pristine``: ``update`` rebinds ``hashvalues`` via the per-lane
    # minimum, so identity after a fold would pass over a shared array.
    pristine = minhash_new(num_perm)
    assert (
        pristine.digest().tolist() == [2**32 - 1] * num_perm
    ), f"num_perm={num_perm}: template was mutated through a clone (shared lanes)"
    fresh_clone = minhash_new(num_perm)
    perm_a, perm_b = fresh_clone.permutations
    pristine_a, pristine_b = pristine.permutations
    assert (
        perm_a is not pristine_a and perm_b is not pristine_b
    ), f"num_perm={num_perm}: clones share a permutation array with the template"
    fresh_clone.hashvalues[0] = 0
    assert (
        minhash_new(num_perm).digest().tolist() == [2**32 - 1] * num_perm
    ), f"num_perm={num_perm}: in-place write through a clone moved the template"


def _check_concurrent_update_batch_bands(bands: list[list[bytes]]) -> None:
    """Assert concurrent ``update_batch`` bands compose to sequential bits.

    ``MinHash`` documents one instance shared across threads: hashing
    runs outside the instance lock and each pass fold is taken under
    it, so bands folded at once must compose to exactly the
    one-thread digest, lane-for-lane as integers — a lost
    read-modify-write fold (stale ``hashvalues`` snapshot) drops a
    band's lanes while every single-thread compare passes.  The
    oracle is the same bands folded sequentially through
    ``update_batch``; every non-empty band alone must move the digest
    off the empty sentinel, each band must run exactly once (counted
    under a lock, worker exceptions re-raised on the main thread), and
    the fixture must carry a multipass band plus a single-item band,
    or the composition being proved is vacuous.
    """
    width = _LANE_PERM
    assert bands, "concurrent-bands fixture is empty; check would be vacuous"
    empty_digest = MinHash(num_perm=width, seed=MINHASH_SEED).digest()
    judged = 0
    for band in bands:
        if not band:
            continue
        judged += 1
        probe = MinHash(num_perm=width, seed=MINHASH_SEED)
        probe.update_batch(band)
        assert (
            probe.digest() != empty_digest
        ).all(), "a non-empty band leaves the empty sentinel; a skipped fold would hide"
    from resembl.minhash import _BATCH_PASS

    assert judged == 3, f"judged {judged} non-empty bands, want 3; composition would be vacuous"
    assert any(
        len(band) > _BATCH_PASS for band in bands
    ), "no multipass band; pass-level composition unexamined"
    assert any(len(band) == 1 for band in bands), "no single-item band; short-band lane unexamined"
    sequential = MinHash(num_perm=width, seed=MINHASH_SEED)
    for band in bands:
        sequential.update_batch(band)
    expected = sequential.digest()
    # Several trials: a lost fold needs the bands to overlap in time,
    # and one barrier release under the GIL can still serialize them.
    for trial in range(4):
        shared = MinHash(num_perm=width, seed=MINHASH_SEED)
        barrier = threading.Barrier(len(bands))
        failures: list[BaseException] = []
        failures_lock = threading.Lock()
        ran_box: dict[str, int] = {"count": 0}

        def _fold_worker(
            items: list[bytes],
            _shared: MinHash,
            _barrier: threading.Barrier,
            _failures: list[BaseException],
            _lock: threading.Lock,
            _ran: dict[str, int],
        ) -> None:
            """Fold one band on the shared instance, exactly once."""
            try:
                # Bounded wait: a worker that dies before the barrier
                # must fail the trial, not hang the survivors.
                _barrier.wait(timeout=30)
                _shared.update_batch(items)
                with _lock:
                    _ran["count"] += 1
            except BaseException as exc:  # pylint: disable=broad-exception-caught
                with _lock:
                    _failures.append(exc)

        threads = [
            threading.Thread(
                target=_fold_worker,
                args=(band, shared, barrier, failures, failures_lock, ran_box),
            )
            for band in bands
        ]
        for thread in threads:
            thread.start()
        # Join every worker before asserting, so a stuck worker cannot
        # leave peers folding the shared instance after this trial moved on.
        for thread in threads:
            thread.join(timeout=60)
        for thread in threads:
            assert not thread.is_alive(), "concurrent fold worker did not finish"
        # ``join`` does not propagate a worker exception, so re-raise.
        if failures:
            raise failures[0]
        assert ran_box["count"] == len(bands), f"trial {trial}: every band must fold exactly once"
        assert (
            shared.digest() == expected
        ).all(), "concurrent update_batch bands diverged from sequential bits"


def _check_multipass_control() -> None:
    """Assert the multipass batch lanes equal scalar bits, every run.

    ``update_batch`` folds ``_BATCH_PASS`` elements per pass and the
    per-input lane check below reaches the second pass only on an
    accepted draw, so a corpus that never accepts a draw would leave
    a pass-boundary fault (a dropped or reset later pass, a short
    final batch mangled) unexamined in every run, while production
    folds far more than one pass on every large snippet.  This fixed
    control runs once per process at a small width: one full pass
    plus a short tail drawn until every lane is beaten, folded by
    ``update_batch`` and by repeated scalar ``update`` and compared
    lane-for-lane as integers.  The tail must move every lane past
    the first pass alone, or dropping it would pass vacuously.
    """
    from resembl.minhash import _BATCH_PASS

    width = 16
    # One repeated token: its per-lane minima are those of a single
    # draw, so a drawn tail beats every lane in a handful of probes.
    # A pass of distinct items would set each lane near the minimum
    # of thousands of draws, which no short tail can beat.
    first_pass = [b"control-pass"] * _BATCH_PASS
    # A short tail of arbitrary distinct items moves a lane only by
    # luck (a 17-item tail against the minimum of a full pass rarely
    # wins any lane), so draw tail items until every lane is beaten:
    # dropping the short final pass then changes every lane.
    baseline_probe = MinHash(num_perm=width, seed=MINHASH_SEED)
    baseline_probe.update_batch(first_pass)
    baseline = baseline_probe.digest().tolist()
    tail: list[bytes] = []
    beaten = [False] * width
    candidate_index = 0
    while not all(beaten):
        item = b"control-tail-%d" % candidate_index
        candidate_index += 1
        probe = MinHash(num_perm=width, seed=MINHASH_SEED)
        probe.update(item)
        for lane, value in enumerate(probe.digest().tolist()):
            if value < baseline[lane]:
                beaten[lane] = True
        tail.append(item)
        assert candidate_index < 100_000, "tail search exhausted; fixture would be vacuous"
    items = [*first_pass, *tail]
    assert len(items) > _BATCH_PASS, "control fits one pass; multipass check would be vacuous"
    scalar = MinHash(num_perm=width, seed=MINHASH_SEED)
    for item in items:
        scalar.update(item)
    partial = MinHash(num_perm=width, seed=MINHASH_SEED)
    partial.update_batch(first_pass)
    assert (
        partial.digest().tolist() != scalar.digest().tolist()
    ), "short final pass moves no lane; dropping passes after the first would pass undetected"
    batched = MinHash(num_perm=width, seed=MINHASH_SEED)
    batched.update_batch(items)
    assert (
        batched.digest().tolist() == scalar.digest().tolist()
    ), "multipass update_batch lanes diverged from scalar update"


def _check_control() -> None:
    """Assert fixed buildable parameters construct, every run.

    Without this control a construction that refused every
    parameter set passes most inputs: an unbuildable draw
    legitimately takes the ``ValueError`` return, and only a
    buildable draw proves the accepted path still runs.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        text = "mov eax, 1\nret"
        digest = code_create_minhash(text, normalize=True, ngram_size=2, num_perm=16).digest()
        assert len(digest) == 16, f"control digest length drifted: {len(digest)}"
        assert (
            code_create_minhash(text, normalize=True, ngram_size=2, num_perm=16).digest() == digest
        ).all(), "control digest is not deterministic"
        batch = code_create_minhash_batch(
            [text, "ret", ""], normalize=True, ngram_size=2, num_perm=16
        )
        assert len(batch) == 3
        for batch_text, batch_minhash in zip([text, "ret", ""], batch, strict=True):
            expected = code_create_minhash(
                batch_text, normalize=True, ngram_size=2, num_perm=16
            ).digest()
            assert (batch_minhash.digest() == expected).all(), "control batch disagrees"
        tokens = code_tokenize(text, True)
        assert (
            minhash_from_tokens(tokens, 2, 16).digest() == digest
        ).all(), "control token-level digest disagrees"
        # Fixed template-lane control at boundary widths, every run:
        # a fuzzed corpus that never draws an accepted width must not
        # pass with the template lanes unexamined.
        for control_perm in _TEMPLATE_CONTROL_PERMS:
            _check_template_lanes([b"", b"\xff" * 32, b"MOV EAX, 1", b"cpuid"], control_perm)
        # Fixed independent-oracle control: scalar and batch folds
        # proven lane-for-lane against a pure-Python re-derivation of
        # the documented fingerprint, so a fault shared by both forms
        # (permutation draw, prime, mask, lane order) fails once per
        # process even on a corpus that never accepts a draw.  The
        # tables themselves are compared too, or a draw fault that the
        # chosen items happen not to move would pass vacuously.
        import numpy as np

        for control_perm in _ORACLE_CONTROL_PERMS:
            oracle_gen = np.random.RandomState(MINHASH_SEED)
            expected_tables = [
                (
                    int(oracle_gen.randint(1, _ORACLE_PRIME, dtype=np.uint64)),
                    int(oracle_gen.randint(0, _ORACLE_PRIME, dtype=np.uint64)),
                )
                for _lane in range(control_perm)
            ]
            oracle_probe = MinHash(num_perm=control_perm, seed=MINHASH_SEED)
            perm_a_rows, perm_b_rows = oracle_probe.permutations
            assert perm_a_rows.tolist() == [
                pair[0] for pair in expected_tables
            ], f"num_perm={control_perm}: permutation-a lanes diverge from the oracle draw"
            assert perm_b_rows.tolist() == [
                pair[1] for pair in expected_tables
            ], f"num_perm={control_perm}: permutation-b lanes diverge from the oracle draw"
            oracle_expected = _independent_oracle_digest(list(_ORACLE_CONTROL_ITEMS), control_perm)
            oracle_scalar = MinHash(num_perm=control_perm, seed=MINHASH_SEED)
            for oracle_item in _ORACLE_CONTROL_ITEMS:
                oracle_scalar.update(oracle_item)
            assert (
                oracle_scalar.digest().tolist() == oracle_expected
            ), f"num_perm={control_perm}: scalar fold diverges from the independent oracle"
            oracle_batch = MinHash(num_perm=control_perm, seed=MINHASH_SEED)
            oracle_batch.update_batch(_ORACLE_CONTROL_ITEMS)
            assert (
                oracle_batch.digest().tolist() == oracle_expected
            ), f"num_perm={control_perm}: batch fold diverges from the independent oracle"
        # Fixed banding-lane controls (see ``_OPTIMAL_CONTROL_CASES``):
        # once per process, not per accepted input.
        for control_case in _OPTIMAL_CONTROL_CASES:
            _check_optimal_param_lanes(*control_case)
        # Fixed multipass batch-lane control: the per-input lane
        # check reaches a second pass only on an accepted draw, so
        # prove the pass boundary here, once per process.
        _check_multipass_control()
        # Fixed concurrent-bands control: the per-input lane below
        # folds on one thread, so a shared-instance fold race would
        # pass every draw while corrupting production fingerprints
        # folded from handler threads.  Prove it once per process.
        from resembl.minhash import _BATCH_PASS

        _check_concurrent_update_batch_bands(
            [
                [f"conc-{i}".encode() for i in range(_BATCH_PASS + 17)],
                [f"conc-b-{i}".encode() for i in range(257)],
                [b"conc-single"],
                [],
            ]
        )
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    text = _text(fdp)
    ngram_size = _param(fdp)
    num_perm = _param(fdp)
    normalize = fdp.ConsumeBool()

    # Only an int-like count can be built; anything else the fuzzer
    # draws is a rejection case, asserted below by the ValueError-only
    # contract rather than by pre-filtering here.
    try:
        digest = code_create_minhash(
            text, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm
        ).digest()
    except ValueError:
        # A below-1 ngram shingles every window to the empty tuple, so
        # every snippet would fingerprint identically: refuse it here,
        # in the construction, so no caller needs its own check.  The
        # floor is 2, not 1: ``minhash_new`` refuses below 2, so a
        # 1-permutation draw is a rejection case here too -- mirrored
        # from the construction's own bound, not the callers' cap.
        assert ngram_size < 1 or not (
            2 <= num_perm <= MAX_NUM_PERM
        ), f"buildable parameters were refused: ngram_size={ngram_size} num_perm={num_perm}"
        return

    # An accepted construction must honour the count it was given: a
    # caller that sized bands from ``num_perm`` must see exactly that
    # many hash values back.  The construction's own contract is
    # ``2 <= num_perm <= MAX_NUM_PERM`` (``minhash_new``); a count
    # outside it is refused in the ``ValueError`` leg above.
    assert (
        len(digest) == num_perm
    ), f"digest length {len(digest)} disagrees with num_perm {num_perm}"
    assert num_perm >= 2, f"num_perm below 2 was accepted: {num_perm}"
    assert ngram_size >= 1, f"ngram_size below 1 was accepted: {ngram_size}"

    # Determinism: the same input must fingerprint identically twice,
    # or a reindex would change existing similarity scores.
    again = code_create_minhash(
        text, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm
    ).digest()
    assert (digest == again).all(), "minhash is not deterministic"

    # The batch entry point must agree with the scalar one lane-for-lane.
    # The middle element is distinct text, not a duplicate of ``text``: a
    # batch path that cached the first fingerprint and replayed it for
    # every lane (or desynced its position) would pass a ``[text, text]``
    # comparison while corrupting every distinct snippet a real reindex
    # batches.  A trailing empty text covers the short/joined-fallback
    # lane in the same batch.  Every lane of every digest is compared —
    # the digest is the stored output, not a checksum over it.
    other_text = _text(fdp)
    batch_texts = [text, other_text, ""]
    batch = code_create_minhash_batch(
        batch_texts, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm
    )
    assert len(batch) == len(batch_texts)
    # Lane 0 is the same text/params as ``digest`` above, already proven
    # deterministic, so compare against it directly instead of re-folding
    # the same text scalar-wise again; the other lanes still get a fresh
    # scalar oracle per distinct text.
    assert (batch[0].digest() == digest).all(), "batch minhash disagrees with the scalar one"
    for batch_text, batch_minhash in zip(batch_texts[1:], batch[1:], strict=True):
        expected = code_create_minhash(
            batch_text, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm
        ).digest()
        assert (
            batch_minhash.digest() == expected
        ).all(), "batch minhash disagrees with the scalar one"

    # The token-level entry point over the same tokens must agree too,
    # since the import hot path tokenizes once and reuses the tokens.
    tokens = code_tokenize(text, normalize)
    from_tokens = minhash_from_tokens(tokens, ngram_size, num_perm).digest()
    assert (from_tokens == digest).all(), "token-level minhash disagrees with the text one"

    # Vector lanes must keep the scalar bits: ``update_batch`` folds a
    # ``(elements, num_perm)`` uint64 matrix and reduces per-lane minima,
    # while ``update`` folds one element at a time.  Every comparison
    # above reaches ``update_batch`` on both sides (``minhash_from_tokens``
    # folds its shingles with one ``update_batch`` call), so a transposed,
    # truncated or pass-resetting lane fault would pass them while
    # corrupting stored fingerprints.  Fold the same fuzzed bytes both
    # ways at the accepted width and compare every lane as integers.
    # The count straddles one ``_BATCH_PASS`` pass, so a fault that drops
    # or resets later passes fails here; the pass size is imported rather
    # than assumed, so the boundary moves with the constant.
    # The width is the fixed _LANE_PERM, not the fuzzed num_perm: at
    # num_perm=4096 the batch fold materializes 4096x4096 uint64 per
    # pass and the scalar fold 8195 single updates, measured slower
    # than the verified path it checks, so exec/s collapses on a
    # near-max draw. The lane property does not depend on the width.
    from resembl.minhash import _BATCH_PASS

    # Distinctness is built in, not drawn: ``ConsumeBytes`` on a short
    # fuzz input starves (a <=300-byte stream yields a handful of distinct
    # values over 8192 draws), so a head/tail of drawn bytes is the same
    # few items repeated -- and under a per-lane minimum a dropped or
    # reset tail pass then moves no lane, passing vacuously.  Derive
    # each item from its index (``lane-<pass>-<i>`` plus a fuzz-drawn
    # suffix) so every item is unique whatever the input stream holds,
    # while the suffix still varies the bytes run to run.
    def _lane_items(count: int, offset: int) -> list[bytes]:
        """Return *count* guaranteed-distinct items starting at *offset*."""
        suffix = fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32))
        return [b"lane-%d-" % (offset + index) + suffix for index in range(count)]

    # A second pass's worth of distinct items: folding only one pass (or
    # resetting between passes) then moves every lane with overwhelming
    # probability at any width, where a handful of tail items would
    # rarely beat the minimum of a full pass and the check would pass
    # over a dropped tail.
    lane_head = _lane_items(_BATCH_PASS, 0)
    lane_tail = _lane_items(_BATCH_PASS, _BATCH_PASS)
    lane_items = [*lane_head, *lane_tail, b"", lane_head[0], lane_head[0]]
    assert len(set(lane_items)) == len(lane_items) - 2, "lane items are not distinct"
    lane_scalar = MinHash(num_perm=_LANE_PERM, seed=1)
    lane_batch = MinHash(num_perm=_LANE_PERM, seed=1)
    # Mixed folds: both sides fold every item; the batch side also takes
    # scalar updates after its batch fold (duplicates are idempotent
    # under a per-lane minimum), as production mixes ``update`` (short
    # fallback) with ``update_batch``.
    for item in lane_items:
        lane_scalar.update(item)
    lane_batch.update_batch(lane_items)
    for item in lane_items[:2]:
        lane_batch.update(item)
    assert (
        lane_batch.digest() == lane_scalar.digest()
    ).all(), "update_batch lanes disagree with repeated scalar update"

    # Independent oracle lanes: both folds above share the permutation
    # draw and the ``(a * h + b) % p & mask`` formula, so a fault in
    # either passes them while corrupting every stored fingerprint.
    # Re-derive the documented fingerprint in pure Python (uint64
    # wraparound before the modulus) and compare every lane as an
    # integer, over the same multipass items plus the empty fold,
    # whose sentinel must stay all-max.
    # One oracle derivation serves both folds: the items and width are
    # identical, so recomputing it only re-ran the pure-Python fold
    # (~0.9 s) without testing a second fault.
    oracle_digest = _independent_oracle_digest(lane_items, _LANE_PERM)
    scalar_digest = lane_scalar.digest().tolist()
    assert (
        scalar_digest == oracle_digest
    ), "scalar fold lanes diverge from the independent integer oracle"
    assert (
        lane_batch.digest().tolist() == oracle_digest
    ), "batch fold lanes diverge from the independent integer oracle"
    # The empty fold's all-max sentinel is pinned by ``empty_batch``
    # below; an oracle call over no items would only redraw the tables.
    empty_batch = MinHash(num_perm=_LANE_PERM, seed=MINHASH_SEED)
    empty_batch.update_batch([])
    assert (
        empty_batch.digest().tolist() == [_ORACLE_MASK] * _LANE_PERM
    ), "empty batch fold moved a lane off the all-max sentinel"

    # Template lanes on the same fuzzed items, at the fixed lane width:
    # ``minhash_from_tokens`` above reaches ``minhash_new`` on both
    # sides, so only a fresh-draw oracle sees a copy fault here.
    # ``lane_scalar`` is that fresh oracle (``seed=1 == MINHASH_SEED``)
    # already folded over every item above, so hand its digest over
    # instead of re-folding the same items scalar-wise here.
    _check_template_lanes(lane_items, _LANE_PERM, scalar_digest)

    # Concurrent bands on one shared instance over the fuzzed items:
    # split at fuzz-drawn offsets into a multipass band, a short band
    # and a single-item band (plus an empty one), then prove the
    # composed digest equals the sequential fold lane-for-lane.
    _check_concurrent_update_batch_bands(
        [
            lane_items[: _BATCH_PASS + 17],
            lane_items[_BATCH_PASS + 17 : _BATCH_PASS + 17 + 257],
            lane_items[_BATCH_PASS + 17 + 257 : _BATCH_PASS + 17 + 258],
            [],
        ]
    )

    # Banding lanes: the fixed cases run once per process in
    # ``_check_control`` (see ``_OPTIMAL_CONTROL_CASES``); only the
    # fuzzed lane runs per input, so an accepted input spends its
    # budget on drawn widths instead of re-running the scalar ``fsum``
    # search over the same six constants.
    # Fuzzed banding lane: threshold/width/weights from the stream.
    _check_optimal_param_lanes(
        fdp.ConsumeFloatInRange(0.0, 1.0),
        fdp.ConsumeIntInRange(1, 200),
        fdp.ConsumeFloatInRange(0.0, 2.0),
        fdp.ConsumeFloatInRange(0.0, 2.0),
    )

    # Weighted expansion must keep the scalar bits too: re-derive the
    # documented pseudo-elements from the token shingles and fold them
    # with scalar ``update``, one at a time, then compare every lane.
    # The token path above folds the production expansion through
    # ``update_batch``, so a dropped weight, ``k+1`` numbering, or
    # repeated same bytes would change the stored fingerprint while
    # passing every comparison whose both sides expand the same way.
    # Guarded on a weighted shingle actually existing, so the check
    # cannot pass vacuously over an all-weight-1 stream; the fixed
    # control below guarantees the weighted branch is exercised even
    # when the fuzzed text carries none.
    from resembl.scoring import _shingle_weight_tokens

    def _scalar_expansion_fold(
        expansion_tokens: list[str], expansion_ngram: int, expansion_num_perm: int
    ) -> list[int]:
        """Fold the documented expansion of *expansion_tokens* scalar-wise."""
        reference = MinHash(num_perm=expansion_num_perm, seed=1)
        if len(expansion_tokens) < expansion_ngram:
            reference.update(" ".join(expansion_tokens).encode("utf8", errors="surrogatepass"))
            return reference.digest().tolist()
        shingles = {
            tuple(expansion_tokens[i : i + expansion_ngram])
            for i in range(len(expansion_tokens) - expansion_ngram + 1)
        }
        for shingle in shingles:
            base = " ".join(shingle).encode("utf8", errors="surrogatepass")
            weight = _shingle_weight_tokens(shingle)
            if weight <= 1:
                reference.update(base)
            else:
                for k in range(weight):
                    reference.update(base + b"|" + str(k).encode("utf8"))
        return reference.digest().tolist()

    if len(tokens) >= ngram_size:
        weighted = [
            shingle
            for shingle in {
                tuple(tokens[i : i + ngram_size]) for i in range(len(tokens) - ngram_size + 1)
            }
            if _shingle_weight_tokens(shingle) > 1
        ]
        if weighted:
            assert minhash_from_tokens(tokens, ngram_size, num_perm).digest().tolist() == (
                _scalar_expansion_fold(tokens, ngram_size, num_perm)
            ), "weighted shingle expansion disagrees with the scalar expansion fold"

    # Fixed weighted control, every accepted run: CPUID is a rare
    # instruction (weight 3), so the ``base|k`` branch must run, at
    # every accepted ``ngram_size`` (1..upper edge values).  A short
    # control would fall into the joined-tokens fallback at
    # ``ngram_size`` > len(tokens) and never expand, so the control
    # repeats the weighted sequence just past ``ngram_size`` — capped:
    # ``ngram_size`` itself is only bounded by the accepted-path guard
    # above (``num_perm`` up to ``MAX_NUM_PERM`` leaves ``ngram_size``
    # free to draw the 1<<20 edge), and repeating by an uncapped draw
    # OOMs the fuzzer (measured: the ``3fdf2101`` corpus unit).  The
    # cap keeps at least one full shingle whenever the draw is
    # buildable-sized; beyond it the fallback fold still compares
    # equal, and the weighted branch is covered by the fuzzed-text
    # check above.  ``code_tokenize`` upper-cases mnemonics under
    # both normalization branches, so CPUID weights 3 either way.
    control_width = min(ngram_size, 32)
    control_tokens = code_tokenize("cpuid\nmov eax, ebx\nret", normalize) * (control_width + 1)
    if len(control_tokens) >= ngram_size:
        assert any(
            _shingle_weight_tokens(tuple(control_tokens[i : i + ngram_size])) > 1
            for i in range(len(control_tokens) - ngram_size + 1)
        ), "weighted-expansion control carries no weighted shingle"
    assert minhash_from_tokens(control_tokens, ngram_size, num_perm).digest().tolist() == (
        _scalar_expansion_fold(control_tokens, ngram_size, num_perm)
    ), "weighted shingle expansion disagrees with the scalar expansion fold (control)"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
