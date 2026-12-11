#!/usr/bin/env python3
"""A fuzzer for the CFG extraction and similarity entry points.

``cfg_extract`` parses assembly text that reaches it from a stored
snippet's ``code`` column (``snippet_compare``) — that is, from a
database an untrusted ``merge`` source or a hand-edited file can
write — and ``cfg_similarity`` combines the two extracted graphs into
the score the CLI prints.  Neither has a fuzz target today, so a
label, comment, or branch shape that escapes the block splitter
turns a hostile row into a crash or a phantom edge instead of a
score in ``[0, 1]``.

The harness drives the real entry points with structure-aware
inputs and asserts the invariants the callers rely on, not just the
absence of a crash:

* ``cfg_extract`` never raises for any text, including labels with
  no following block, a branch as the last line, and comment-only
  lines;
* an extracted graph is well-formed: ``num_blocks`` counts the
  blocks, ``adj`` keys are exactly ``range(num_blocks)``, every
  successor index is in range, ``num_edges`` is the successor
  total, and ``block_sizes`` has one non-negative entry per block;
* ``cfg_similarity`` of a graph against itself is exactly ``1.0``
  and of any two graphs is in ``[0, 1]`` and symmetric;
* extraction is deterministic: the same text twice yields the same
  graph, so a reindex cannot change a stored comparison.

Inputs are generated structure-aware: realistic assembly lines
(mnemonics, labels, branches, comments, segment overrides) drawn
from the committed corpus shapes, plus raw unicode and junk bytes.
"""

import math
import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.scoring import cfg_extract, cfg_similarity

#: Assembly lines worth spending runs on: labels (leading, trailing,
#: chained, segment-override lookalikes), branches and returns, both
#: comment spellings, and blank lines — the shapes the block splitter
#: treats specially.
_INTERESTING_LINES = (
    "",
    "   ",
    "ret",
    "retn",
    "retf",
    "mov eax, 1",
    "mov eax, [fs:0]",
    "push ebp",
    "pop ebp",
    "jmp foo",
    "jz foo",
    "jnz probe_top",
    "call foo",
    "foo:",
    "foo: ret",
    "foo: bar: baz:",
    "label:",
    "; comment",
    "# comment",
    "mov eax, 1 ; trailing",
    "mov eax, 1 # trailing",
    "#foo: not a label",
    "a" * 512,
    "\x00\x01\x02",
    "héllo wörld — ünïcode",
    "ＡＢＣ１２３",  # noqa: RUF001 - fullwidth forms stress normalization
    "jmp",
    "jz",
)


def _text(fdp: atheris.FuzzedDataProvider) -> str:
    """Return fuzzer-chosen assembly text from the interesting set or raw unicode."""
    mode = fdp.ConsumeIntInRange(0, 3)
    if mode == 0:
        lines = [
            _INTERESTING_LINES[fdp.ConsumeIntInRange(0, len(_INTERESTING_LINES) - 1)]
            for _ in range(fdp.ConsumeIntInRange(0, 32))
        ]
        return "\n".join(lines)
    if mode == 1:
        line = _INTERESTING_LINES[fdp.ConsumeIntInRange(0, len(_INTERESTING_LINES) - 1)]
        return line * fdp.ConsumeIntInRange(1, 64)
    if mode == 2:
        return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 256))
    raw = fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 256))
    return raw.decode("utf-8", errors="replace")


def _check_graph(graph: dict) -> None:
    """Assert an extracted graph is well-formed and self-consistent."""
    num_blocks = graph["num_blocks"]
    num_edges = graph["num_edges"]
    block_sizes = graph["block_sizes"]
    adj = graph["adj"]
    assert isinstance(num_blocks, int) and num_blocks >= 0
    assert isinstance(num_edges, int) and num_edges >= 0
    assert len(block_sizes) == num_blocks, "block_sizes disagrees with num_blocks"
    assert all(isinstance(s, int) and s >= 0 for s in block_sizes), "negative block size"
    # Key identity and range: the ``index`` each adjacency entry is
    # visited under must be a valid block, and there must be one entry
    # per block -- together exactly ``range(num_blocks)`` without
    # building a second set of the same indices.
    assert len(adj) == num_blocks, "adj keys are not range(num_blocks)"
    # One pass counts edges as it validates them: a second walk over
    # ``adj.values()`` to sum successor lengths re-read every list.
    edge_total = 0
    for index, successors in adj.items():
        assert isinstance(index, int) and 0 <= index < num_blocks
        edge_total += len(successors)
        for successor in successors:
            assert 0 <= successor < num_blocks, f"edge to non-existent block {successor}"
    assert num_edges == edge_total, "num_edges disagrees with adj"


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


def _check_control() -> None:
    """Assert fixed texts extract and score as documented, every run.

    ``cfg_extract`` answers a well-formed empty graph for empty
    text and a one-block graph for ``"ret"``, and ``cfg_similarity``
    is symmetric there; without this an extractor that answered the
    empty graph (or a similarity that answered ``1.0``) for every
    input would pass the well-formedness and self-similarity
    asserts alone, as would a splitter that collapsed every text to
    the empty graph on fuzzed texts that never reach a second block.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        assert cfg_extract("") == {
            "num_blocks": 0,
            "num_edges": 0,
            "block_sizes": [],
            "adj": {},
        }, "control empty extraction drifted"
        assert cfg_extract("ret")["num_blocks"] == 1, "control single-block extraction drifted"
        graph = cfg_extract("foo:\n mov eax, 1\n jmp foo\nret")
        assert (
            graph["num_blocks"] == 2 and graph["num_edges"] == 1
        ), f"control graph drifted: {graph!r}"
        other = cfg_extract("mov eax, 1\nret")
        assert cfg_similarity(graph, other) < 1.0, "control similarity collapsed to self-score"
        graph = cfg_extract("foo:\nmov eax, 1\njmp bar\nbar:\nret")
        other = cfg_extract("ret")
        assert graph["num_blocks"] == 2 and graph["adj"] == {
            0: [1],
            1: [],
        }, f"control two-block extraction drifted: {graph!r}"
        similarity = cfg_similarity(graph, other)
        assert (
            math.isfinite(similarity) and 0.0 < similarity < 1.0
        ), f"control similarity drifted: {similarity!r}"
        assert cfg_similarity(other, graph) == similarity, "control similarity is not symmetric"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    text = _text(fdp)
    other_text = _text(fdp)

    graph = cfg_extract(text)
    _check_graph(graph)
    # Determinism is a documented invariant above: a second extract
    # of the same text must answer the same graph, or a reindex
    # could store a different comparison for the same row.
    assert cfg_extract(text) == graph, "extraction is not deterministic"

    other = cfg_extract(other_text)
    _check_graph(other)
    assert cfg_extract(other_text) == other, "extraction is not deterministic"

    self_similarity = cfg_similarity(graph, graph)
    assert self_similarity == 1.0, f"self-similarity is {self_similarity}, not 1.0"
    forward = cfg_similarity(graph, other)
    backward = cfg_similarity(other, graph)
    # Finiteness before range: ``0.0 <= nan <= 1.0`` is False, so a
    # range assert first would misname a NaN similarity as out of range.
    assert math.isfinite(forward), f"similarity is not finite: {forward}"
    assert 0.0 <= forward <= 1.0, f"similarity out of range: {forward}"
    assert forward == backward, f"similarity is not symmetric: {forward} vs {backward}"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
