"""``docs/http_api.md`` names the metric labels and error statuses the server uses."""

import ast
import re
import unittest
from pathlib import Path

from resembl import server
from resembl.server import _METRIC_PATHS

_DOC = (Path(__file__).resolve().parents[1] / "docs" / "http_api.md").read_text(encoding="utf-8")
_FUSED_PATHS_RE = re.compile(r"`(/[^`]*)`")
_ERROR_STATUS_RE = re.compile(r"^\| `(\d{3})` \|", re.MULTILINE)
_METRICS_SENTENCE_RE = re.compile(r"a path outside (.*?) is folded into", re.DOTALL)


def _server_tree():
    """Parse ``server.py`` once; the errors test is its only caller, so a
    module-global parse avoids re-reading/re-parsing on repeat runs."""
    global _SERVER_TREE
    if _SERVER_TREE is None:
        _SERVER_TREE = ast.parse(Path(server.__file__).read_text(encoding="utf-8"))
    return _SERVER_TREE


_SERVER_TREE = None


def _section(heading: str) -> str:
    start = _DOC.index(f"\n{heading}\n")
    end = _DOC.find("\n## ", start + 1)
    return _DOC[start : end if end != -1 else len(_DOC)]


class TestHttpApiDoc(unittest.TestCase):
    """The page is the backend's reference for the server's answers."""

    def test_metrics_section_names_every_labelled_path(self):
        sentence = _METRICS_SENTENCE_RE.search(_section("### `GET /metrics`"))
        assert sentence is not None
        self.assertEqual(sorted(_FUSED_PATHS_RE.findall(sentence.group(1))), sorted(_METRIC_PATHS))

    def test_errors_table_lists_every_error_status_the_handler_answers(self):
        documented = {int(s) for s in _ERROR_STATUS_RE.findall(_section("## Errors"))}
        tree = _server_tree()
        answered = {
            node.args[0].value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_respond"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, int)
            and node.args[0].value >= 400
        }
        # Both directions: an answered-but-undocumented status hides a
        # verdict from readers, and a documented-but-never-answered one
        # promises an error the server cannot produce.
        self.assertEqual(answered - documented, set())
        self.assertEqual(documented - answered, set())


if __name__ == "__main__":
    unittest.main()
