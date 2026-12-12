"""Guard the reordered NASM lexer in ``resembl.scoring``.

``resembl.scoring._reordered_nasm_lexer`` moves NasmLexer's
``instruction-args`` whitespace/comment rules to the front of the state so a
space does not fail ~14 regexes before matching (measured 1.55x faster
lexing, 39% fewer regex attempts).  The reorder is exact for the patterns
Pygments currently defines — the moved rules can only match whitespace, ``;``
or ``#``, which no other rule in that state can begin with — but it depends
on that rule set.  These tests fail loudly if a Pygments upgrade invalidates
the assumption, rather than silently changing every stored fingerprint:
token output is diffed against the stock NasmLexer over the corpus, and the
reorder is checked to have actually applied (a silent no-op would only cost
the speedup, but should still be visible).
"""

# pylint: disable=protected-access  # the test pins private Pygments layout

import os
import sys
import threading
import unittest
from itertools import zip_longest

from pygments.lexers.asm import NasmLexer
from pygments.token import Comment, Token, Whitespace

from resembl import scoring
from resembl.scoring import get_lexer

_TEST_DATA = os.path.join(os.path.dirname(__file__), "test_data")


def _sample_files() -> list[str]:
    """The committed real-world ``.asm`` corpus, sorted for determinism."""
    return sorted(name for name in os.listdir(_TEST_DATA) if name.endswith(".asm"))


class TestReorderedLexerEquivalence(unittest.TestCase):
    """The reorder must be invisible in the token stream."""

    def test_token_stream_matches_stock_nasmlexer(self):
        stock = NasmLexer()
        fast = get_lexer()
        files = _sample_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        # Stream both token sequences pairwise instead of materializing two
        # lists per file: the corpus peaks at ~13 MB of token tuples held
        # at once that way, versus a bounded two-token window here, and the
        # comparison still covers every token (the work is the lexing).
        # ``zip_longest`` with a sentinel also pins equal lengths, which a
        # bare ``zip`` would silently truncate.
        missing = object()
        assert_equal = self.assertEqual
        for name in files:
            with open(os.path.join(_TEST_DATA, name), encoding="utf-8", errors="replace") as f:
                code = f.read()
            # Hoist the per-file message verbatim out of the per-token loop:
            # ``assertEqual`` evaluates its ``msg`` argument before the call,
            # so an f-string there paid a format per token for a string read
            # only on mismatch.  Built once per file here and passed only
            # when tokens differ; compared tokens and failure text unchanged.
            mismatch_msg = f"token mismatch in {name}"
            for fast_token, stock_token in zip_longest(
                fast.get_tokens(code), stock.get_tokens(code), fillvalue=missing
            ):
                if fast_token != stock_token:
                    assert_equal(fast_token, stock_token, mismatch_msg)

    def test_whitespace_rules_are_tried_first(self):
        """The reorder must have applied, or the speedup silently disappears."""
        rules = get_lexer()._tokens["instruction-args"]
        actions = [action for _match, action, _state in rules]
        early = [action for action in actions if action in (Whitespace, Comment.Single)]
        self.assertGreater(len(early), 0, "no whitespace/comment rules found to reorder")
        self.assertEqual(actions[: len(early)], early, "whitespace rules are not at the front")

    def test_every_action_survives_the_reorder(self):
        """Reordering must not drop or duplicate any rule — except the one
        shadowed bare-newline rule ``_reordered_nasm_lexer`` drops.

        Stock ``instruction-args`` carries a ``\n`` Text.Whitespace rule
        (no state change) behind the ``[\r\n]+`` rule (pops to ``root``).
        The earlier rule matches every input the bare one can, and the
        lexer stops at the first match, so the bare rule is unreachable:
        measured on the corpus it was tried tens of thousands of times and
        matched never.  Exactly that one rule may be missing; every other
        stock rule must survive exactly once, in neither order nor
        multiplicity changed beyond the whitespace/comment rules moving to
        the front (positions are pinned by the test above and by the
        token-stream diff).
        """
        stock = NasmLexer()
        fast = get_lexer()
        stock_rules = stock._tokens["instruction-args"]
        fast_rules = fast._tokens["instruction-args"]
        self.assertEqual(len(fast_rules), len(stock_rules) - 1)

        def _is_shadowed_newline(rule) -> bool:
            match, action, new_state = rule
            if action is not Whitespace or new_state is not None:
                return False
            pattern = getattr(getattr(match, "__self__", None), "pattern", None)
            return pattern == "\\n"

        shadowed = [rule for rule in stock_rules if _is_shadowed_newline(rule)]
        self.assertEqual(len(shadowed), 1, "stock lexer lost its shadowed newline rule")

        # The fast table is the stock multiset minus that one rule: compare
        # by identity of the (match-callable, action, new_state) triples'
        # pattern sources, actions and transitions, order aside (the
        # reorder legitimately permutes the whitespace/comment rules).
        def _key(rule) -> tuple[object, object, object]:
            match, action, new_state = rule
            pattern = getattr(getattr(match, "__self__", None), "pattern", None)
            return (pattern, action, new_state)

        from collections import Counter

        self.assertEqual(
            Counter(map(_key, fast_rules)),
            Counter(map(_key, stock_rules)) - Counter(map(_key, shadowed)),
        )


class TestTokenTypeFlagsConcurrency(unittest.TestCase):
    """The classification cache is published, never mutated in place.

    ``serve`` runs one handler thread per request and every request lexes, so
    this cache is written from several threads while others read it.  Writers
    publish a fresh dict and rebind the name rather than inserting into the
    dict readers hold, so a reader that looked the name up before a
    publication keeps answering from a complete snapshot and can never observe
    one mid-update.  Mutating in place instead would put every reader's lookup
    in a data race with every other thread's insert.
    """

    #: Racers enough to exercise the publication path from several threads at
    #: once; each asks for a type no other racer asks for, so every one of them
    #: takes the publish branch.
    _THREADS = 8

    def setUp(self):
        # One cleanup that joins any racer the test body left running
        # BEFORE it restores the shared snapshot or the switch interval:
        # cleanups run LIFO, so registering the restores separately (and
        # the snapshot restore first) ran them while a hung racer was
        # still live -- it then published into the restored snapshot
        # (or read the interval another test had since narrowed),
        # corrupting the next test's cache.  Joining first, here, under
        # the narrowed interval the racer was started with, bounds that
        # to this test: a racer that will not finish fails the test
        # instead of leaking into its successor.
        self._racers: list[threading.Thread] = []

        def _restore_snapshot_and_interval() -> None:
            for thread in self._racers:
                thread.join(timeout=60)
            hung = [thread.name for thread in self._racers if thread.is_alive()]
            # Restore only once no racer is live: a hung racer that is
            # restored under publishes into the restored snapshot when
            # it eventually runs (``_token_type_flags`` rebinds the
            # global from whatever it reads under the lock), corrupting
            # the next test's cache.  Daemon racers (see
            # ``test_cap_holds_when_threads_publish_together``) cannot
            # wedge process exit on this path, and the interval stays
            # narrowed only while such a racer could still read it.
            # The verdict still names the hung racer.
            if not hung:
                # Rebind under the publication lock: an unlocked rebind can
                # land between a publisher's read of the current snapshot
                # and its locked rebind, silently losing the restore (the
                # publisher's dict, built from the test's seeded snapshot,
                # becomes the process-wide cache).
                with scoring._TYPE_FLAGS_LOCK:
                    scoring._type_flags = saved_flags
                sys.setswitchinterval(previous_interval)
            self.assertFalse(
                hung,
                f"racer thread(s) outlived their test: {hung}",
            )

        saved_flags = scoring._type_flags
        # A thread switch per bytecode, so the racers genuinely interleave
        # rather than happening to run one at a time.  The interval is
        # process-wide, so it is restored by the cleanup above only after
        # every racer has joined: restoring it under live racers would
        # silently de-fang the interleaving they were started to prove.
        previous_interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        self.addCleanup(_restore_snapshot_and_interval)
        # A private, empty starting snapshot, so the test neither depends on
        # nor disturbs the process-wide cache.  Under the publication lock
        # for the same reason as the restore in the cleanup above.
        with scoring._TYPE_FLAGS_LOCK:
            scoring._type_flags = {}

    def test_publication_leaves_the_previous_snapshot_intact(self):
        """A reader holding the old dict must not see the new entry appear."""
        held = scoring._type_flags
        scoring._token_type_flags(Token.Name.First)
        self.assertIsNot(scoring._type_flags, held, "the cache was mutated in place")
        self.assertNotIn(
            Token.Name.First,
            held,
            "a publication wrote into a dict another thread may be reading",
        )
        self.assertIn(Token.Name.First, scoring._type_flags)

    def test_cap_holds_when_threads_publish_together(self):
        """Racing publishers must not push the cache past its bound."""
        # Seed one entry short of the cap directly instead of publishing
        # MAX-1 entries one at a time: each publication copies the whole
        # snapshot, so the per-entry fill was O(MAX**2) copy work
        # (~0.16s) to reach a state this test only reads. The seeded
        # values are exactly what _token_type_flags computes for a novel
        # Token.Name subtype (a probe matches Name and nothing else),
        # and the racers below still exercise the locked publish path
        # against the cap, as does the publication test above.
        with scoring._TYPE_FLAGS_LOCK:
            scoring._type_flags = {
                getattr(Token.Name, f"Probe{i}"): scoring._TT_NAME
                for i in range(scoring._TYPE_FLAGS_MAX - 1)
            }
        self.assertEqual(len(scoring._type_flags), scoring._TYPE_FLAGS_MAX - 1)

        barrier = threading.Barrier(self._THREADS)
        reached = 0
        reached_lock = threading.Lock()
        publish_errors: list[BaseException] = []

        def publish(index: int) -> None:
            nonlocal reached
            # Bounded wait: an unbounded barrier wait deadlocks the
            # whole wave if one start fails part-way (the started
            # racers wait forever for a peer that never arrives),
            # leaving live racers for the cleanup to restore under.
            # A broken barrier is recorded, not returned through: the
            # wave then never published together, so the cap verdict
            # below must fail instead of passing on fewer racers.
            # Any publish failure is likewise captured here: unguarded
            # it dies in this daemon thread (stderr only), the joins
            # still return, and the length verdict below passes over
            # survivors -- a broken publish reads as a held cap.
            try:
                barrier.wait(timeout=60)
            except threading.BrokenBarrierError:
                return
            with reached_lock:
                reached += 1
            try:
                scoring._token_type_flags(getattr(Token.Name, f"Racer{index}"))
            except BaseException as exc:  # surfaced in the main thread
                with reached_lock:
                    publish_errors.append(exc)

        # Daemon: a racer that outlives its join timeout must not block
        # process exit; the setUp cleanup names it and leaves the
        # snapshot unrestored rather than publishing under it.
        threads = [
            threading.Thread(target=publish, args=(i,), name=f"type-flags-{i}", daemon=True)
            for i in range(self._THREADS)
        ]
        # Registered before start so the setUp cleanup joins every racer
        # even when a start fails part-way or an assertion below fires.
        self._racers.extend(threads)
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
            self.assertFalse(thread.is_alive(), f"{thread.name} did not finish")

        # Every racer must have published: a wave that broke short of
        # the barrier (a start never arrived, a wait timed out) did
        # not exercise the cap concurrently, so a passing length over
        # the survivors would be a verdict about nobody racing.
        self.assertEqual(reached, self._THREADS, "publish wave broke before every racer arrived")
        self.assertEqual(publish_errors, [], "publish racer failed; cap verdict unchallenged")
        self.assertLessEqual(len(scoring._type_flags), scoring._TYPE_FLAGS_MAX)
        # The pre-filled entries stay readable: publication copies, it never
        # drops what a snapshot already held.
        self.assertEqual(
            scoring._token_type_flags(Token.Name.Probe0),
            scoring._type_flags[Token.Name.Probe0],
        )

    def test_every_racer_still_gets_its_own_answer(self):
        """A publication that finds the cache full must not cost the answer."""
        # Seed a full snapshot directly (see the cap test above): the
        # per-entry publish loop paid O(MAX**2) snapshot copies to reach
        # the full state, which is the precondition, not the subject.
        with scoring._TYPE_FLAGS_LOCK:
            scoring._type_flags = {
                getattr(Token.Name, f"Filler{i}"): scoring._TT_NAME
                for i in range(scoring._TYPE_FLAGS_MAX)
            }
        flags = {}
        for index in range(self._THREADS):
            flags[index] = scoring._token_type_flags(getattr(Token.Name, f"Racer{index}"))
        # Judge every racer, not whatever the dict happened to hold:
        # iterating ``flags`` alone passes vacuously if the loop above
        # ever stops filling it (a renamed range, a shrunken
        # ``_THREADS``), so a full-cache misclassification that only
        # some racers hit would read as a pass over zero verdicts.
        self.assertEqual(len(flags), self._THREADS, "every racer must produce an answer")
        for index, value in flags.items():
            self.assertEqual(value, scoring._TT_NAME, f"racer{index} was misclassified")


if __name__ == "__main__":
    unittest.main()
