from sqlmodel import Session

from resembl.core import snippet_add, snippet_get
from tests import require_value
from tests.test_cli import BaseCLITest


class TestCLITags(BaseCLITest):
    """Tests for the tag command group."""

    def test_tag_add_and_remove(self):
        """Test adding and removing a tag from a snippet."""
        with Session(self.engine) as session:
            snippet = require_value(snippet_add(session, "test_func", "MOV EAX, 1\\nRET"))
            checksum = snippet.checksum

        result = self.run_command(f"tag add {checksum} 'malware'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("now has the tag malware", result.stdout)
        with Session(self.engine) as session:
            snippet = snippet_get(session, checksum)
            assert snippet is not None
            self.assertEqual(snippet.tag_list, ["malware"])

        result = self.run_command(f"tag remove {checksum} 'malware'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("now has no tags", result.stdout)
        self.assertNotIn("malware", result.stdout)
        with Session(self.engine) as session:
            snippet = snippet_get(session, checksum)
            assert snippet is not None
            self.assertEqual(snippet.tag_list, [])

    def test_tag_list_corrupt_tags_raise_like_name_list(self):
        """Corrupt stored tags raise ValueError, as corrupt names do."""
        from resembl.models import Snippet

        judged = 0
        for stored in ("not-json", '{"a": 1}', '["ok", 1]'):
            judged += 1
            with self.subTest(stored=stored):
                snippet = Snippet(
                    checksum="0" * 64, names='["x"]', code="RET", minhash=b"", tags=stored
                )
                with self.assertRaises(ValueError):
                    _ = snippet.tag_list
        self.assertEqual(judged, 3, f"judged {judged} corrupt tag forms, want 3")

    def test_tag_invalid_snippet(self):
        """Test adding a tag to a non-existent snippet."""
        result = self.run_command("tag add invalid_checksum 'malware'")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No snippet found matching", result.stderr)
