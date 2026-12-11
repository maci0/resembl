"""The backend's dispatch contract for resembl, held against the stateless server.

``tests/fixtures/dispatch/resembl.schema.json`` is the backend's schema, copied
byte for byte (``NOTE.txt`` there names the commit and digest).  The backend's
adapter sends each op's request as the body of one ``resembl serve`` endpoint
and answers the endpoint's reply as the op's reply, so a request valid under
the schema has to be accepted and its reply has to be valid under it.
"""

import hashlib
import json
import math
import os
import re
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from typing import Any
from unittest.mock import patch

from resembl.config import ResemblConfig

FIXTURES = Path(__file__).parent / "fixtures" / "dispatch"
_SHA256_RE = re.compile(r"SHA-256: ([0-9a-f]{64})")
CONTRACT_BYTES = (FIXTURES / "resembl.schema.json").read_bytes()
CONTRACT = json.loads(CONTRACT_BYTES)

#: Each op's endpoint on ``resembl serve`` (the backend's
#: internal/engines/resembl/target.go) and a request the backend could send.
OPS: dict[str, tuple[str, str, dict[str, Any]]] = {
    "resembl.scheme": ("GET", "/scheme", {}),
    "resembl.score": (
        "POST",
        "/score",
        {
            "source": "push ebx\nmov eax, 1\npop ebx\nret",
            "candidates": [
                "push ebx\nmov eax, 2\npop ebx\nret",
                "xor ecx, ecx\nlea esi, [edi+8]\ncall dword ptr [eax]\nleave\nret 8",
                "  ",
            ],
            "jaccard_floor": 0.2,
            "jaccard_weight": 0.5,
        },
    ),
    "resembl.band_keys": (
        "POST",
        "/band-keys",
        {
            "texts": ["push ebx\nmov eax, 1\npop ebx\nret", "xor ecx, ecx\nleave\nret 8"],
            "bands": 16,
            "rows": 8,
            "num_permutations": 128,
        },
    ),
}

_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}
_KEYWORDS = {
    "$schema",
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "oneOf",
}


def _float64_exact_int(value: int) -> bool:
    """Whether *value* survives a float64 round-trip unchanged.

    Every integer up to ``2**53`` is exact; beyond it only multiples of
    the binade spacing are (``2**53 + 2`` as well as ``2**54``), so a flat
    ``abs(value) > 2**53`` cut rejects exact evens past the boundary.
    ``float(value)`` on a huge int raises ``OverflowError`` rather than
    returning ``inf`` -- that is inexact for this purpose too.
    """
    try:
        return int(float(value)) == value
    except OverflowError:
        return False


def _number_errors(value: Any, path: str = "$") -> list[str]:
    """Where *value* holds a number JSON/the backend cannot carry exactly.

    The schema-free counterpart of the inline checks in the schema
    checker below, for values under a property no schema declares:
    non-finite floats (``json.dumps`` emits bare ``NaN``/``Infinity``
    the Go decoder rejects) and integers a float64 consumer cannot
    carry exactly (``2**53 + 1`` reads back as ``2**53``). Booleans are
    not numbers here either.
    """
    if isinstance(value, bool):
        return []
    if isinstance(value, float) and not math.isfinite(value):
        return [f"{path}: {value!r} is not a finite number"]
    if isinstance(value, int) and not _float64_exact_int(value):
        return [f"{path}: {value!r} exceeds the float64-exact integer range"]
    found: list[str] = []
    if isinstance(value, dict):
        for name, item in value.items():
            found += _number_errors(item, f"{path}.{name}")
    if isinstance(value, list):
        for index, item in enumerate(value):
            found += _number_errors(item, f"{path}[{index}]")
    return found


def _errors(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Where *value* breaks *schema*; refuses a keyword this checker does not read."""
    unknown = set(schema) - _KEYWORDS
    if unknown:
        raise AssertionError(f"{path}: the contract uses keywords this check ignores: {unknown}")
    if "oneOf" in schema:
        matching = [option for option in schema["oneOf"] if not _errors(value, option, path)]
        return [] if len(matching) == 1 else [f"{path}: matches {len(matching)} oneOf options"]
    expected = _TYPES[schema["type"]]
    if isinstance(value, bool) and bool not in expected:
        return [f"{path}: {value!r} is not {schema['type']}"]
    if not isinstance(value, expected):
        return [f"{path}: {value!r} is not {schema['type']}"]
    # JSON cannot represent NaN/Infinity (``json.dumps`` emits the bare
    # literals Python's decoder accepts, which the Go backend's decoder
    # rejects), and a JSON consumer reading numbers as float64 corrupts
    # integers past 2**53.  Both pass a bare type check, so the contract
    # checker has to refuse them itself: ``float("nan")`` as a score and
    # ``2**53 + 1`` as a seed would otherwise green-light a reply the
    # backend cannot parse, or parses as a different integer.
    if isinstance(value, float) and not math.isfinite(value):
        return [f"{path}: {value!r} is not a finite {schema['type']}"]
    if isinstance(value, int) and not isinstance(value, bool) and not _float64_exact_int(value):
        return [f"{path}: {value!r} exceeds the float64-exact integer range"]
    found: list[str] = []
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        found += [
            f"{path}: missing {name}" for name in schema.get("required", []) if name not in value
        ]
        if schema.get("additionalProperties") is False:
            found += [f"{path}: unexpected {name}" for name in value if name not in properties]
        for name, item in value.items():
            if name in properties:
                found += _errors(item, properties[name], f"{path}.{name}")
            else:
                # An undeclared property has no schema to recurse into, but
                # its numbers still cross the wire: without this scan a
                # schema that omits ``additionalProperties: false`` would
                # green-light ``{"bogus": NaN}`` or a seed past 2**53 that
                # the checks above exist to refuse.
                found += _number_errors(item, f"{path}.{name}")
    if isinstance(value, list):
        if "items" in schema:
            for index, item in enumerate(value):
                found += _errors(item, schema["items"], f"{path}[{index}]")
        else:
            # An array schema without ``items`` declares nothing about its
            # elements, but their numbers still cross the wire: without
            # this scan ``[NaN]`` or ``[2**53 + 1]`` under a bare
            # ``{"type": "array"}`` (or nested under one) would pass the
            # finite/range checks above, mirroring the undeclared-property
            # scan for objects.
            for index, item in enumerate(value):
                found += _number_errors(item, f"{path}[{index}]")
    return found


class TestDispatchContract(unittest.TestCase):
    """Every op the backend's schema names, through the server the backend deploys."""

    @classmethod
    def setUpClass(cls) -> None:
        # One stateless server for the whole class: the endpoints under test
        # hold no per-test state, so starting one per test only re-paid the
        # bind + thread + serve_forever startup. Teardown mirrors the old
        # per-test LIFO order: shutdown, join, check, close (see
        # test_server._start_server), then env and workdir cleanup.
        cls._workdir = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        env = patch.dict(
            os.environ,
            {
                "RESEMBL_CACHE_DIR": os.path.join(cls._workdir.name, "cache"),
                "DATABASE_URL": f"sqlite:///{os.path.join(cls._workdir.name, 'missing', 'a.db')}",
            },
        )
        cls._env = env
        env.start()
        from resembl.server import serve

        with patch("resembl.config.load_config", return_value=ResemblConfig()):
            httpd = serve(None, port=0)
        cls._httpd = httpd
        thread = threading.Thread(
            target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        cls._thread = thread
        thread.start()
        cls._port = httpd.server_address[1]

    @classmethod
    def tearDownClass(cls) -> None:
        """Stop the shared server, then restore env and remove the workdir."""
        cls._httpd.shutdown()
        cls._thread.join(10)
        assert not cls._thread.is_alive(), "the serve loop is still running"
        cls._httpd.server_close()
        cls._env.stop()
        cls._workdir.cleanup()

    def _call(self, method: str, path: str, body: dict[str, Any]) -> Any:
        request = urllib.request.Request(
            f"http://127.0.0.1:{self._port}{path}",
            # allow_nan=False: JSON cannot represent NaN/Infinity, and
            # json.dumps' default silently emits the bare literals the
            # Go backend rejects. Fail here instead of on the wire.
            data=json.dumps(body, allow_nan=False).encode() if method == "POST" else None,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)
            return json.loads(response.read())

    def test_the_copy_is_the_one_its_note_names(self) -> None:
        note = (FIXTURES / "NOTE.txt").read_text(encoding="utf-8")
        named = _SHA256_RE.search(note)
        self.assertIsNotNone(named)
        assert named is not None
        self.assertEqual(hashlib.sha256(CONTRACT_BYTES).hexdigest(), named.group(1))

    def test_every_op_of_the_contract_is_exercised(self) -> None:
        self.assertEqual(set(CONTRACT["ops"]), set(OPS))

    def test_requests_and_replies_follow_the_contract(self) -> None:
        # An empty OPS would loop over nothing and pass while no op
        # was checked against the contract; the sibling test pins
        # OPS == CONTRACT ops, but this test must not rely on order.
        self.assertGreater(len(OPS), 0, "no dispatch ops exercised")
        for op, (method, path, request) in OPS.items():
            with self.subTest(op=op):
                schema = CONTRACT["ops"][op]
                self.assertEqual(_errors(request, schema["request"]), [])
                reply = self._call(method, path, request)
                self.assertEqual(_errors(reply, schema["response"]), [], reply)

    def test_checker_rejects_non_finite_and_float64_unsafe_numbers(self) -> None:
        """Non-finite floats and integers past 2**53 break the contract.

        ``float("nan")`` passed the bare ``number`` type check while
        ``json.dumps`` renders it as a bare ``NaN`` the Go backend cannot
        parse, and ``2**53 + 1`` passed ``integer`` while a float64
        consumer reads it back as ``2**53``.  Both are errors now.
        Exact integers past ``2**53`` (evens such as ``2**53 + 2``)
        still pass: the boundary is float64 exactness, not magnitude.
        """
        for bad in (float("nan"), float("inf"), float("-inf")):
            self.assertTrue(_errors(bad, {"type": "number"}), bad)
        for bad in (2**53 + 1, -(2**53 + 1), 2**54 + 2, 2**63 + 1):
            self.assertTrue(_errors(bad, {"type": "integer"}), bad)
            self.assertTrue(_errors(bad, {"type": "number"}), bad)
        # 2**53 is not the largest exact integer: float64 spacing past
        # it is 2, so evens survive the round-trip and must pass --
        # including under the undeclared/bare scans below.
        for exact in (2**53, -(2**53), 2**53 + 2, -(2**53 + 2), 2**54):
            self.assertEqual(_errors(exact, {"type": "integer"}), [], exact)
            self.assertEqual(_number_errors(exact), [], exact)
        self.assertEqual(_errors(1.5, {"type": "number"}), [])
        # Undeclared properties have no schema to recurse into; their
        # numbers still cross the wire, so a schema omitting
        # ``additionalProperties: false`` must not green-light them.
        undeclared = {"type": "object", "properties": {"seed": {"type": "integer"}}}
        for bad in (float("nan"), float("inf"), 2**53 + 1):
            self.assertTrue(_errors({"bogus": bad}, undeclared), bad)
            self.assertTrue(_errors({"bogus": [bad]}, undeclared), bad)
            self.assertTrue(_errors({"bogus": {"x": bad}}, undeclared), bad)
        self.assertEqual(_errors({"bogus": 2**53}, undeclared), [])
        self.assertEqual(_errors({"bogus": 2**53 + 2}, undeclared), [])
        self.assertEqual(_errors({"bogus": True}, undeclared), [])
        # An array schema without ``items`` likewise declares nothing
        # about its elements, so a bare ``{"type": "array"}`` (or one
        # nested under a declared ``items``) must not green-light a
        # non-finite float or an integer past 2**53 either.
        bare_array = {"type": "array"}
        for bad in (float("nan"), float("inf"), 2**53 + 1):
            self.assertTrue(_errors([bad], bare_array), bad)
            self.assertTrue(_errors([[bad]], bare_array), bad)
            self.assertTrue(_errors([[bad]], {"type": "array", "items": bare_array}), bad)
            self.assertTrue(
                _errors({"seed": [bad]}, {"type": "object", "properties": {"seed": bare_array}}),
                bad,
            )
        self.assertEqual(_errors([2**53], bare_array), [])
        self.assertEqual(_errors([2**53 + 2], bare_array), [])
        self.assertEqual(_errors([True], bare_array), [])
        # The wire encoding refuses non-finite numbers instead of
        # emitting the bare NaN/Infinity literals the Go decoder rejects.
        with self.assertRaises(ValueError):
            json.dumps({"x": float("nan")}, allow_nan=False)

    def test_a_score_below_the_floor_is_null_in_the_reply(self) -> None:
        method, path, request = OPS["resembl.score"]
        scores = self._call(method, path, request)["scores"]
        self.assertIsInstance(scores[0], float)
        self.assertIsNone(scores[2])
