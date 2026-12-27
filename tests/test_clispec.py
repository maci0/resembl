"""clispec 0.3 contract for resembl and resembl-find."""

import json
import os
import subprocess
import sys
import unittest

from typer.testing import CliRunner

from resembl import cli
from tests.test_cli import BaseCLITest


#: The in-process schema/help drives below invoke the Typer app through
#: typer's own CliRunner (which builds the Click command per drive).
#: The schema/help tests used to spawn a fresh
#: ``python -m resembl.cli`` per drive for a minimal-env guarantee:
#: ``schema`` returns before config/database open (see ``app_callback``)
#: and ``--help`` is eager, so neither reads that env -- the in-process
#: drive with an empty env, as below, proves the same no-config property
#: for ~0.002 s instead of ~0.52 s of interpreter startup per drive.
#: The external-click drive stays a subprocess: it must run against an
#: interpreter where ``click`` was never imported, which only a fresh
#: process can show.
def _run(
    module: str, args: list[str], env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    if env is not None:
        # Windows socket initialization requires its OS location even without config.
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ} | env
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        stdin=subprocess.DEVNULL,
        check=False,
        timeout=60,
    )


class TestSchema(unittest.TestCase):
    """schema is a JSON document and needs no config or database."""

    @classmethod
    def setUpClass(cls) -> None:
        # One drive and one parse serve both schema-document tests: the
        # document is the same under the minimal env and the inherited
        # one (it needs no config either way), so re-running it per test
        # only re-pays the drive, and re-parsing only re-pays the decode.
        # Empty env: no DATABASE_URL, no config dir.
        cls._schema_result = CliRunner().invoke(cli.app, ["schema"], env={}, catch_exceptions=False)
        cls._schema_document = json.loads(cls._schema_result.stdout)

    def test_resembl_schema_needs_no_config(self) -> None:
        result = self._schema_result
        self.assertEqual(result.exit_code, 0, result.stderr)
        document = self._schema_document
        self.assertEqual(document["clispec"], "0.3")
        self.assertEqual(document["name"], "resembl")
        self.assertEqual(document["output"], {"tty": "text", "piped": "text"})
        # Pin the full command and error-kind sets: a bare truthiness
        # gate passes if every command but one is dropped, or if the
        # error catalogue shrinks to any single entry.
        self.assertEqual(
            [command["name"] for command in document["commands"]],
            [
                "serve",
                "add",
                "export",
                "export-yara",
                "import",
                "list",
                "show",
                "rm",
                "stats",
                "verify",
                "reindex",
                "find",
                "find-batch",
                "search",
                "compare",
                "clean",
                "backup",
                "verify-backup",
                "restore",
                "merge",
                "name add",
                "name remove",
                "tag add",
                "tag remove",
                "collection create",
                "collection delete",
                "collection list",
                "collection show",
                "collection add",
                "collection remove",
                "version",
                "config path",
                "config list",
                "config get",
                "config set",
                "config unset",
                "schema",
            ],
        )
        self.assertEqual(
            [error["kind"] for error in document["errors"]],
            ["usage", "failure", "confirmation_required"],
        )
        names = [arg["name"] for arg in document["global_args"]]
        self.assertIn("--output", names)
        for command in document["commands"]:
            self.assertIn(command["effects"], {"read_only", "idempotent", "non_idempotent"})

    def test_confirmation_required_names_every_command_that_asks(self) -> None:
        # Same refusal as test_resembl_schema_needs_no_config: a drive
        # that died (traceback on stderr, no JSON on stdout) must fail
        # here naming its exit and stderr, not as a JSONDecodeError
        # that reads as a malformed schema document.
        self.assertEqual(self._schema_result.exit_code, 0, self._schema_result.stderr)
        document = self._schema_document
        (error,) = [e for e in document["errors"] if e["kind"] == "confirmation_required"]
        asking = [c["name"] for c in document["commands"] if "confirmation_bypass_arg" in c]
        self.assertIn("restore", asking)
        named = error["description"].split(" need a terminal")[0].replace(", and ", ", ")
        self.assertEqual(named.split(", "), asking)

    def test_root_help_mentions_schema(self) -> None:
        result = CliRunner().invoke(cli.app, ["--help"], env={}, catch_exceptions=False)
        self.assertEqual(result.exit_code, 0, result.stderr)
        self.assertIn("schema", result.stdout)

    def test_root_help_does_not_require_external_click(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['click'] = None; from resembl.cli import main; main()",
                "--help",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("schema", result.stdout)

    def test_schema_filters_a_command_path(self) -> None:
        result = CliRunner().invoke(
            cli.app, ["schema", "collection"], env={}, catch_exceptions=False
        )
        self.assertEqual(result.exit_code, 0, result.stderr)
        names = [command["name"] for command in json.loads(result.stdout)["commands"]]
        self.assertIn("collection list", names)
        self.assertNotIn("find", names)
        # Exact set: membership alone passes if the filter leaks a
        # neighbouring group or drops all but the asserted member.
        self.assertEqual(
            names,
            [
                "collection create",
                "collection delete",
                "collection list",
                "collection show",
                "collection add",
                "collection remove",
            ],
        )
        # A leaf path selects exactly that command, not its prefix group.
        leaf = CliRunner().invoke(
            cli.app, ["schema", "name", "add"], env={}, catch_exceptions=False
        )
        self.assertEqual(leaf.exit_code, 0, leaf.stderr)
        self.assertEqual(
            [command["name"] for command in json.loads(leaf.stdout)["commands"]],
            ["name add"],
        )
        # A partial word is not a command path: it selects nothing and
        # the CLI refuses it as usage, not an empty schema document.
        partial = CliRunner().invoke(cli.app, ["schema", "collect"], env={}, catch_exceptions=False)
        self.assertEqual(partial.exit_code, 2, partial.stderr)
        self.assertIn("no command matches 'collect'", partial.stdout + partial.stderr)

    def test_find_client_schema_needs_no_server(self) -> None:
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
        result = _run("resembl.find_client", ["schema"], env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        document = json.loads(result.stdout)
        self.assertEqual(document["clispec"], "0.3")
        self.assertEqual(document["name"], "resembl-find")
        self.assertEqual(document["output"], {"tty": "text", "piped": "text"})
        names = [arg["name"] for arg in document["global_args"]]
        self.assertIn("--output", names)
        self.assertIn("--json", names)
        # Pin the find-client's two commands and two error kinds: a
        # truthiness gate passes with either list shrunk to one entry.
        self.assertEqual([command["name"] for command in document["commands"]], ["query", "schema"])
        self.assertEqual([error["kind"] for error in document["errors"]], ["usage", "failure"])


class TestDeclaredEffects(BaseCLITest):
    """``read_only`` is declared exactly for the commands that leave the database unchanged."""

    def _dump(self) -> bytes:
        # ``iterdump`` renders the whole database (schema + every row)
        # as text, and the caller compares two dumps per command (14
        # commands), so the full render was paid 28 times. A raw file
        # hash is the same unchanged-database verdict for far less
        # work: any write changes the bytes (a read-only command
        # leaves the file untouched), so hash the file instead.
        import hashlib

        digest = hashlib.sha256()
        with open(self.db_name, "rb") as handle:
            for chunk in iter(lambda: handle.read(64 << 10), b""):
                digest.update(chunk)
        return digest.digest()

    def test_every_read_only_command_leaves_the_database_unchanged(self) -> None:
        workdir = os.path.dirname(self.db_name)
        backups = os.path.join(workdir, "backups")
        judged = 0
        for setup in (
            "add other_snippet 'MOV EBX, 2'",
            "collection create kept",
            f"backup {backups} --force --allow-shared-volume",
        ):
            judged += 1
            result = self.run_command(setup)
            self.assertEqual(result.returncode, 0, setup + result.stderr)
        self.assertEqual(judged, 3, f"judged {judged} setups, want 3 (table truncated?)")
        list_result = self.run_command("-o json list")
        self.assertEqual(list_result.returncode, 0, list_result.stderr)
        listed = json.loads(list_result.stdout)["items"]
        # The ``add`` setup must have landed: returncode alone passes if
        # it became a no-op success, leaving the read-only commands below
        # judging only the setUp snippet instead of both.
        listed_names = {name for item in listed for name in item["names"]}
        self.assertIn("other_snippet", listed_names, listed)
        self.assertEqual(len(listed), 2, listed)
        checksum = listed[0]["checksum"]
        # Filter to the database copies: bare ``min`` over the directory
        # would pick the ``.config.toml`` sidecar whenever a live config
        # file exists (``.c`` sorts before ``.d``), sending verify-backup
        # at a TOML file instead of the retained ``.db``.
        backup_candidates = [name for name in os.listdir(backups) if name.endswith(".db")]
        self.assertEqual(len(backup_candidates), 1, backup_candidates)
        backup = os.path.join(backups, backup_candidates[0])
        arguments = {
            "list": "",
            "show": checksum,
            "stats": "",
            "verify": "",
            "search": "snippet",
            "compare": f"{checksum} {checksum}",
            "verify-backup": backup,
            "collection list": "",
            "collection show": "kept",
            "version": checksum,
            "config path": "",
            "config list": "",
            "config get": "top_n",
            "schema": "",
        }
        schema_result = self.run_command("schema")
        self.assertEqual(schema_result.returncode, 0, schema_result.stderr)
        document = json.loads(schema_result.stdout)
        read_only = [c["name"] for c in document["commands"] if c["effects"] == "read_only"]
        self.assertEqual(sorted(read_only), sorted(arguments))
        # No index and no stamp: a command that builds one writes. Clean
        # once before the loop (each read-only command is asserted to write
        # nothing, so the state stays clean); cleaning per command re-ran a
        # VACUUM over the whole file 14 times for an identical state.
        self.assertEqual(self.run_command("clean --force").returncode, 0)
        for name in read_only:
            with self.subTest(command=name):
                before = self._dump()
                result = self.run_command(f"{name} {arguments[name]}")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self._dump(), before, f"{name} wrote to the database")


class TestOutputMode(BaseCLITest):
    """-o json is the items document; -o text is not JSON; failures use the envelope."""

    def test_list_json_is_an_items_document(self) -> None:
        result = self.run_command("-o json list")
        self.assertEqual(result.returncode, 0, result.stderr)
        document = json.loads(result.stdout)
        self.assertEqual(document["total"], 1)
        self.assertEqual(document["items"][0]["names"], ["test_snippet"])

    def test_text_list_is_not_json(self) -> None:
        result = self.run_command("-o text list")
        self.assertEqual(result.returncode, 0, result.stderr)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(result.stdout)

    def test_text_output_wins_over_format_json_on_failure(self) -> None:
        """Explicit ``-o text`` wins over ``--format json`` for the error envelope."""
        result = self.run_command("--format json -o text show deadbeef")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("No snippet found", result.stderr)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(result.stderr.strip().splitlines()[-1])

    def test_json_failure_is_the_stderr_envelope(self) -> None:
        result = self.run_command("-o json show deadbeef")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        envelope = json.loads(result.stderr.strip().splitlines()[-1])
        self.assertEqual(envelope["error"]["kind"], "failure")
        self.assertIn("No snippet found", envelope["error"]["message"])
        self.assertIn("hint", envelope["error"])

    def test_confirmation_off_a_tty_names_force(self) -> None:
        result = self.run_command("-o json reindex", input_data="")
        self.assertEqual(result.returncode, 1, result.stderr)
        envelope = json.loads(result.stderr.strip().splitlines()[-1])
        self.assertEqual(envelope["error"]["kind"], "confirmation_required")
        self.assertIn("--force", envelope["error"]["hint"])

    def test_find_client_json_failure_is_the_stderr_envelope(self) -> None:
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
        result = _run("resembl.find_client", ["-o", "json"], env=env)
        self.assertEqual(result.returncode, 2, result.stderr)
        envelope = json.loads(result.stderr.strip().splitlines()[-1])
        self.assertEqual(envelope["error"]["kind"], "usage")
        self.assertIn("hint", envelope["error"])

    def test_find_client_text_is_not_json_on_failure(self) -> None:
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
        result = _run("resembl.find_client", ["-o", "text"], env=env)
        self.assertEqual(result.returncode, 2, result.stderr)
        # Pin the failure envelope's first line, not a bare prefix: any
        # stderr starting "Error:" (a traceback header, a stray log)
        # passes a prefix gate while the text failure shape regresses.
        self.assertTrue(result.stderr.startswith("Error: "), result.stderr)
        self.assertEqual(
            result.stderr.splitlines()[0],
            "Error: No query provided (--query, --file, or stdin).",
        )
        with self.assertRaises(json.JSONDecodeError):
            json.loads(result.stderr.strip().splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
