"""``docs/http_api.md`` names the metric labels and error statuses the server uses."""

import ast
import re
import threading
import unittest
from pathlib import Path

from resembl import server
from resembl.server import _METRIC_PATHS

_DOC = (Path(__file__).resolve().parents[1] / "docs" / "http_api.md").read_text(encoding="utf-8")
_FUSED_PATHS_RE = re.compile(r"`(/[^`]*)`")
# ``\d+``, not ``\d{3}``: a documented four-digit status (``1000``)
# would otherwise vanish from the documented set while the server
# never answers it, and the equality below would pass over a promise
# the handler cannot keep (and vice versa for an answered ``1000``).
_ERROR_STATUS_RE = re.compile(r"^\| `(\d+)` \|", re.MULTILINE)
_METRICS_SENTENCE_RE = re.compile(r"a path outside (.*?) is folded into", re.DOTALL)


def _server_tree():
    """Parse ``server.py`` once; the errors test is its only caller, so a
    module-global parse avoids re-reading/re-parsing on repeat runs.

    The check-then-set runs under a lock: two threads racing the first
    call would otherwise both parse (and, off the GIL, could publish
    interleaved). The parsed tree is immutable in practice — callers
    only walk it — so one publication serves every caller.
    """
    global _SERVER_TREE
    # The read stays under the lock too: an unlocked ``is None`` check
    # (double-checked locking) races the locked publication below on a
    # free-threaded build and can observe the global mid-publication.
    with _SERVER_TREE_LOCK:
        if _SERVER_TREE is None:
            _SERVER_TREE = ast.parse(Path(server.__file__).read_text(encoding="utf-8"))
        return _SERVER_TREE


_SERVER_TREE = None
_SERVER_TREE_LOCK = threading.Lock()


def _section(heading: str) -> str:
    start = _DOC.index(f"\n{heading}\n")
    end = _DOC.find("\n## ", start + 1)
    return _DOC[start : end if end != -1 else len(_DOC)]


class TestHttpApiDoc(unittest.TestCase):
    """The page is the backend's reference for the server's answers."""

    def test_metrics_section_names_every_labelled_path(self):
        sentence = _METRICS_SENTENCE_RE.search(_section("### `GET /metrics`"))
        assert sentence is not None
        documented_paths = sorted(_FUSED_PATHS_RE.findall(sentence.group(1)))
        # Vacuity guards, as in the errors test below: an emptied
        # ``_METRIC_PATHS`` on both sides (or a reworded sentence whose
        # fused-path group scans nothing) passes the equality having
        # judged no labelled path -- a case never reaching the work.
        self.assertTrue(
            documented_paths,
            "no labelled paths scanned in the metrics sentence; check would be vacuous",
        )
        self.assertTrue(_METRIC_PATHS, "no labelled paths in _METRIC_PATHS; check would be vacuous")
        self.assertEqual(documented_paths, sorted(_METRIC_PATHS))

    def test_errors_table_lists_every_error_status_the_handler_answers(self):
        documented = {int(s) for s in _ERROR_STATUS_RE.findall(_section("## Errors"))}
        tree = _server_tree()
        # One walk collects both the answered statuses and the
        # send_error definitions below: each extra ast.walk re-traverses
        # every node in server.py (~11k nodes) for the same tree.
        answered: set[int] = set()
        non_int_statuses: list[object] = []
        send_error_bodies = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "send_error":
                send_error_bodies.append(node)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                # Split from the argument checks: one boolean chain here
                # held seven expressions (pylint R0916/ruff PLR0916 cap 5).
                if node.func.attr != "_respond":
                    continue
                # The status may ride positionally or as ``status=`` (the
                # parameter name on ``_respond``): a keyword call such as
                # ``_respond(status=599, ...)`` carries no positional
                # arg, so skipping arg-less calls left that spelling
                # unscanned and an undocumented 599 passed the equality
                # below.  Resolve the keyword form onto the same checks.
                status_kw = next((kw.value for kw in node.keywords if kw.arg == "status"), None)
                if node.args:
                    first = node.args[0]
                elif status_kw is not None:
                    first = status_kw
                else:
                    continue
                if isinstance(first, ast.Constant):
                    # Exact int only: bool is an int subclass, and a float
                    # such as 599.9 would vanish from this scan while the
                    # stdlib ``%d`` status formatting truncates it to the
                    # wire status 599 -- the doc equality below would then
                    # pass with 599 undocumented.  Collect any non-int
                    # constant status and fail on it explicitly below.
                    # pylint: disable-next=unidiomatic-typecheck
                    if type(first.value) is int:
                        if first.value >= 400:
                            answered.add(first.value)
                    else:
                        non_int_statuses.append(first.value)
                elif not (isinstance(first, ast.Name) and first.id == "code"):
                    # A negative literal (``-500`` parses as unary minus
                    # over a constant), an arithmetic expression such as
                    # ``40 * 10``, or any other non-variable status also
                    # vanishes above while the wire ``%d`` keeps its
                    # value -- collect it for the same refusal.  The one
                    # variable status, ``send_error``'s ``code``, is
                    # pinned by signature below.
                    non_int_statuses.append(ast.unparse(first))
        # ``send_error`` is the stdlib hook for a malformed request line
        # (no handler runs); it forwards its code to ``_respond`` as a
        # variable, so the constant scan above cannot see it.  A status
        # only that path answers would be missing from ``answered`` and
        # the equality below would pass while the table omitted it.
        # Name the forwarder explicitly and require its body to pass
        # ``code`` through, so renaming or hard-coding it fails here
        # instead of silently uncoupling.
        self.assertEqual(len(send_error_bodies), 1, "send_error override missing or duplicated")

        def _forwards_code(node: ast.AST) -> bool:
            """Whether *node* is a ``_respond`` call passing ``code`` as status."""
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_respond"
            ):
                return False
            status_node = node.args[0] if node.args else None
            if status_node is None:
                status_node = next((kw.value for kw in node.keywords if kw.arg == "status"), None)
            return isinstance(status_node, ast.Name) and status_node.id == "code"

        forwards_code = any(_forwards_code(node) for node in ast.walk(send_error_bodies[0]))
        self.assertTrue(forwards_code, "send_error must forward its code argument to _respond")
        self.assertEqual(
            non_int_statuses,
            [],
            "_respond called with a non-integer constant status; the stdlib "
            "status formatting truncates it, so it must be an int literal",
        )
        # Both directions: an answered-but-undocumented status hides a
        # verdict from readers, and a documented-but-never-answered one
        # promises an error the server cannot produce.
        self.assertEqual(answered - documented, set())
        self.assertEqual(documented - answered, set())
        # Vacuity guards: a renamed _respond shape or a reworded table
        # row that empties either side would pass the equalities above
        # having judged no status -- a case never reaching the work.
        self.assertTrue(answered, "no _respond statuses scanned; check would be vacuous")
        self.assertTrue(
            documented, "no status rows parsed from the Errors table; check would be vacuous"
        )


if __name__ == "__main__":
    unittest.main()
