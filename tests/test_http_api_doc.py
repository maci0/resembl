"""``docs/http_api.md`` names the metric labels and error statuses the server uses."""

import ast
import re
import unittest
from pathlib import Path

from resembl import server
from resembl.server import _METRIC_PATHS

_DOC = (Path(__file__).resolve().parents[1] / "docs" / "http_api.md").read_text(encoding="utf-8")


def _section(heading: str) -> str:
    start = _DOC.index(f"\n{heading}\n")
    end = _DOC.find("\n## ", start + 1)
    return _DOC[start : end if end != -1 else len(_DOC)]


class TestHttpApiDoc(unittest.TestCase):
    """The page is the backend's reference for the server's answers."""

    def test_metrics_section_names_every_labelled_path(self):
        sentence = re.search(
            r"a path outside (.*?) is folded into", _section("### `GET /metrics`"), re.DOTALL
        )
        assert sentence is not None
        self.assertEqual(
            sorted(re.findall(r"`(/[^`]*)`", sentence.group(1))), sorted(_METRIC_PATHS)
        )

    def test_errors_table_lists_every_error_status_the_handler_answers(self):
        documented = {
            int(s) for s in re.findall(r"^\| `(\d{3})` \|", _section("## Errors"), re.MULTILINE)
        }
        tree = ast.parse(Path(server.__file__).read_text(encoding="utf-8"))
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
        self.assertEqual(answered - documented, set())


if __name__ == "__main__":
    unittest.main()
