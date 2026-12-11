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

- ``minhash_new`` (template-cloned lanes) equals a freshly drawn
  ``MinHash`` lane-for-lane, including the permutation tables, at
  odd and boundary permutation counts.  A clone that shared or
  truncated the template's hashvalues/permutation arrays, or drew
  them at the wrong seed, would corrupt every fingerprint built
  through :func:`resembl.scoring.minhash_from_tokens` while the
  template-cache tests (which only check boundedness/reuse) pass.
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
- The server latency figures never render ``inf``: a finite elapsed
  above ~1.8e305 s overflows the seconds-to-milliseconds conversion
  (``resembl.server._health_latency_ms`` / ``_health_latency``), and two
  finite near-max readings overflow a float latency sum
  (``_ServerMetrics.record_request`` / ``render``).  Both docstrings
  promise no ``inf`` verdict (JSON cannot represent it; Prometheus
  would read it as a measurement), so the pins drive the real entry
  points at those thresholds and keep a normal reading exact beside
  them, proving the refusal did not flatten real measurements.

Run directly, the module prints one line per check and exits
non-zero on the first failure; under pytest it is collected as
ordinary ``test_*`` functions.
"""

from __future__ import annotations

import struct
import sys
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


_CHECKS = (
    test_minhash_new_template_lanes_match_fresh_draw,
    test_raw_find_jaccards_chunk_independent_and_bit_exact,
    test_server_latency_figures_never_render_inf,
)


def main() -> int:
    """Run every lane-contract check; return 0 only if all pass."""
    for check in _CHECKS:
        check()
        print(f"PASS {check.__name__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
