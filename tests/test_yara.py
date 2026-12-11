import os
import re
import tempfile

from sqlmodel import Session

from resembl.core import snippet_add
from tests.test_cli import BaseCLITest

# pylint: disable=protected-access  # tests exercise private internals

#: Compiled once at module level: the identifier check below ran per rule,
#: and ``re.findall``/``assertRegex`` with string patterns re-parse (via the
#: re cache) on every rule. Same patterns, same verdicts, one compile.
_RULE_NAME_RE = re.compile(r"^rule (\S+) \{", re.MULTILINE)
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class TestYaraExport(BaseCLITest):
    def test_export_yara_rule_names_are_valid_identifiers(self):
        """Digit-led and non-ASCII names still yield valid rule names.

        A YARA identifier must not start with a digit: ``3dcode`` needs the
        ``r_`` prefix, and a non-ASCII letter collapses to ``_`` (which
        needs no prefix). The existing export test only adds letter-led
        names, so dropping the prefix guard passed while emitting
        uncompilable rules. (An empty name never reaches the rule builder:
        ``_snippet_primary_name`` substitutes a checksum placeholder.)
        """

        with Session(self.engine) as session:
            # Distinct code per snippet: identical code merges names onto
            # the seeded ``test_snippet`` row, whose primary name wins.
            snippet_add(session, "3dcode", "PUSH EBP\nMOV EBP, ESP")
            snippet_add(session, "héllo", "MOV ECX, 3")
            snippet_add(session, "_ok", "MOV EDX, 4")
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "rules.yara")
            result = self.run_command(f"export-yara --force {out_file}")
            self.assertEqual(result.returncode, 0, result.stderr)
            with open(out_file, encoding="utf-8") as f:
                content = f.read()
        # Digit-led names are prefixed; "héllo" collapses to "h_llo"
        # (letter-led, no prefix); "_ok" keeps its underscore.
        self.assertIn("rule resembl_r_3dcode_", content)
        self.assertNotIn("rule resembl_3dcode_", content)
        self.assertIn("rule resembl_h_llo_", content)
        self.assertIn("rule resembl__ok_", content)
        # Every emitted rule name is a valid identifier (letter or
        # underscore first) -- pinned by shape, not by the cases above.
        for rule_name in _RULE_NAME_RE.findall(content):
            self.assertRegex(rule_name, _IDENTIFIER_RE)

    def test_export_yara(self):
        with Session(self.engine) as session:
            snippet_add(session, "test_func", "MOV EAX, 1\nRET")
            snippet_add(session, "test_func2", 'PUSH EBP\nMOV EBP, ESP\n\\weird"quote')

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "rules.yara")
            result = self.run_command(f"export-yara --force {out_file}")
            self.assertEqual(result.returncode, 0)

            with open(out_file, encoding="utf-8") as f:
                content = f.read()

            self.assertIn("rule resembl_test_func_", content)
            self.assertIn("rule resembl_test_func2_", content)
            self.assertIn('$asm = "MOV EAX, 1\\nRET"', content)
            self.assertIn('$asm = "PUSH EBP\\nMOV EBP, ESP\\n\\\\weird\\"quote"', content)
            self.assertIn("nocase ascii wide", content)

    def test_failed_export_leaves_no_partial_rule_file(self):
        """A mid-export failure publishes nothing and leaves no temp files.

        The rules stream into a same-directory temp published by one atomic
        rename: a failure halfway (disk full, encoding, bug) must not leave
        a truncated rule file at the requested path looking complete.
        """
        import glob
        from unittest.mock import patch

        import resembl.core as core

        with Session(self.engine) as session:
            snippet_add(session, "test_func", "MOV EAX, 1\nRET")
            snippet_add(session, "test_func2", "RET")

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "rules.yara")
            calls = {"n": 0}

            def failing_escape(text):
                # Fail on the second snippet's code escape: by then the
                # first full rule is already written to the temp file, so
                # a regression that published the temp (or wrote straight
                # to the target) leaves a truncated artifact the asserts
                # below must catch. Failing on the second call overall
                # fired while the first rule was still being built --
                # nothing written yet, an empty path timed.
                calls["n"] += 1
                if text == "RET" and calls["n"] > 2:
                    raise RuntimeError("simulated mid-export failure")
                return core._yara_string_escape(text)

            with patch.object(core, "_yara_string_escape", side_effect=failing_escape):
                with Session(self.engine) as session:
                    with self.assertRaises(RuntimeError):
                        core.snippet_export_yara(session, out_file)
            # No truncated artifact at the target path, no temp leftovers.
            self.assertFalse(os.path.exists(out_file))
            self.assertEqual(glob.glob(os.path.join(tmpdir, "*.tmp")), [])
