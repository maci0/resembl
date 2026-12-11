"""The opt-in snapshot stays fenced from identity through execution."""

# pylint: disable=protected-access  # tests exercise private internals

import json
import threading
import urllib.error
import urllib.request
from unittest.mock import patch

import pytest
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, SQLModel, create_engine

import resembl.models  # noqa: F401
from resembl import runtime_attestation, server
from resembl.pinned_snapshot import index_digest


def test_pinned_query_blocks_writer_and_rejects_changed_snapshot(tmp_path, monkeypatch):
    db = tmp_path / "index.db"
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RESEMBL_RUNTIME_MANIFEST", str(manifest))
    monkeypatch.setattr(runtime_attestation, "verify_runtime", lambda *_: None)
    engine = create_engine(f"sqlite:///{db}")
    SQLModel.metadata.create_all(engine)
    httpd = server.serve(f"sqlite:///{db}", port=0)
    # poll_interval=0.01: shutdown() blocks until the serve loop notices, so
    # the 0.5s default added ~0.5s of teardown to every server test here.
    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        with Session(httpd.engine) as session:
            expected = index_digest(session.connection())
        entered = threading.Event()
        release = threading.Event()
        result = []
        errors = []

        def fake_find(_session, _query, _request):
            entered.set()
            assert release.wait(5)
            return {"lsh_candidates": 0, "matches": []}

        def post():
            request = urllib.request.Request(
                f"http://127.0.0.1:{httpd.server_address[1]}/find-pinned",
                data=json.dumps(
                    {
                        "query": "ret",
                        "index_sha256": expected,
                        "artifact_sha256": "a" * 64,
                        "generation": httpd.runtime_generation,
                    }
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=10) as response:
                    result.append(json.load(response))
            except Exception as exc:  # surfaced in the main thread below
                errors.append(exc)

        with patch.object(server, "_find_uncached", fake_find):
            client = threading.Thread(target=post, daemon=True)
            client.start()
            writer = create_engine(f"sqlite:///{db}", connect_args={"timeout": 0})
            try:
                assert entered.wait(5)

                # No busy wait: a write the fence blocks fails at once instead of
                # waiting out a window that a loaded host could also exceed.
                def write():
                    with writer.begin() as conn:
                        conn.exec_driver_sql(
                            "INSERT INTO app_meta (key,value) VALUES ('test-write','1')"
                        )

                with pytest.raises(OperationalError, match="database is locked"):
                    write()
            finally:
                # Releasing the fence unblocks fake_find on every path: an
                # assertion above must not strand the handler thread in
                # release.wait() while the outer finally's shutdown() waits
                # for it, nor leave the client thread in urlopen().
                release.set()
                client.join(5)
                # join() returning on timeout leaves the client still
                # appending to `result` (its urlopen allows 10s); assert it
                # finished before reading the list it races, and surface
                # a client failure here instead of a masked IndexError.
                assert not client.is_alive(), "pinned query client never finished"
                assert not errors, errors
            write()
            writer.dispose()
            assert result, "pinned query produced no result"
            assert result[0]["index_sha256"] == expected
        request = urllib.request.Request(
            f"http://127.0.0.1:{httpd.server_address[1]}/find-pinned",
            data=json.dumps(
                {
                    "query": "ret",
                    "index_sha256": expected,
                    "artifact_sha256": "a" * 64,
                    "generation": httpd.runtime_generation,
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            with urllib.request.urlopen(request, timeout=5):
                pass
        assert exc.value.code == 409
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
        assert not thread.is_alive(), "pinned query serve loop never finished"
        engine.dispose()


def test_pinned_query_executes_real_engine(tmp_path, monkeypatch):
    db = tmp_path / "real.db"
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RESEMBL_RUNTIME_MANIFEST", str(manifest))
    monkeypatch.setattr(runtime_attestation, "verify_runtime", lambda *_: None)
    engine = create_engine(f"sqlite:///{db}")
    SQLModel.metadata.create_all(engine)
    httpd = server.serve(f"sqlite:///{db}", port=0)
    # poll_interval=0.01: shutdown() blocks until the serve loop notices, so
    # the 0.5s default added ~0.5s of teardown to every server test here.
    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        with Session(httpd.engine) as session:
            digest = index_digest(session.connection())
        request = urllib.request.Request(
            f"http://127.0.0.1:{httpd.server_address[1]}/find-pinned",
            data=json.dumps(
                {
                    "query": "ret",
                    "index_sha256": digest,
                    "artifact_sha256": "a" * 64,
                    "generation": httpd.runtime_generation,
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            body = json.load(response)
        assert body["index_sha256"] == digest
        assert isinstance(body["result"]["matches"], list)
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
        assert not thread.is_alive(), "pinned query serve loop never finished"
        engine.dispose()


def test_pinned_query_rejects_other_process_generation(tmp_path, monkeypatch):
    db = tmp_path / "generation.db"
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RESEMBL_RUNTIME_MANIFEST", str(manifest))
    monkeypatch.setattr(runtime_attestation, "verify_runtime", lambda *_: None)
    engine = create_engine(f"sqlite:///{db}")
    SQLModel.metadata.create_all(engine)
    httpd = server.serve(f"sqlite:///{db}", port=0)
    # poll_interval=0.01: shutdown() blocks until the serve loop notices, so
    # the 0.5s default added ~0.5s of teardown to every server test here.
    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        with Session(httpd.engine) as session:
            digest = index_digest(session.connection())
        request = urllib.request.Request(
            f"http://127.0.0.1:{httpd.server_address[1]}/find-pinned",
            data=json.dumps(
                {
                    "query": "ret",
                    "index_sha256": digest,
                    "artifact_sha256": "a" * 64,
                    "generation": "stale",
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            with urllib.request.urlopen(request, timeout=5):
                pass
        assert exc.value.code == 503
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
        assert not thread.is_alive(), "pinned query serve loop never finished"
        engine.dispose()


def test_warm_restart_rejects_previous_generation(tmp_path, monkeypatch):
    db = tmp_path / "restart.db"
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RESEMBL_RUNTIME_MANIFEST", str(manifest))
    monkeypatch.setattr(runtime_attestation, "verify_runtime", lambda *_: None)
    engine = create_engine(f"sqlite:///{db}")
    SQLModel.metadata.create_all(engine)
    first = server.serve(f"sqlite:///{db}", port=0)
    old = first.runtime_generation
    first.server_close()
    second = server.serve(f"sqlite:///{db}", port=0)
    thread = threading.Thread(
        target=second.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        assert second.runtime_generation != old
        with Session(second.engine) as session:
            digest = index_digest(session.connection())
        request = urllib.request.Request(
            f"http://127.0.0.1:{second.server_address[1]}/find-pinned",
            data=json.dumps(
                {
                    "query": "ret",
                    "index_sha256": digest,
                    "artifact_sha256": "a" * 64,
                    "generation": old,
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            with urllib.request.urlopen(request, timeout=5):
                pass
        assert exc.value.code == 503
    finally:
        second.shutdown()
        second.server_close()
        thread.join(5)
        assert not thread.is_alive(), "pinned query serve loop never finished"
        engine.dispose()


def _reset_sample_rng(diagnostics) -> tuple:
    """Save and clear the process-wide sampling RNG under its lock.

    ``sample_rng``/``sample_randbytes`` hold ``diagnostics._SAMPLE_LOCK``
    across construction and draws, so a bare ``_SAMPLE_RNG = None`` here
    races a concurrent handler draw: the pair can be observed torn
    (generator rebuilt from one seed, the other thread restoring the old
    pair over it), and the seeded replay below then draws from a stream
    another thread silently replaced. Taking the same RLock for the
    save/clear and for the restore makes the reset atomic against draws.
    """
    with diagnostics._SAMPLE_LOCK:
        saved = (diagnostics._SAMPLE_RNG, diagnostics._SAMPLE_SEED)
        diagnostics._SAMPLE_RNG = None
        diagnostics._SAMPLE_SEED = None
    return saved


def _restore_sample_rng(diagnostics, saved) -> None:
    """Restore a ``(rng, seed)`` pair saved by :func:`_reset_sample_rng`, under its lock."""
    with diagnostics._SAMPLE_LOCK:
        diagnostics._SAMPLE_RNG, diagnostics._SAMPLE_SEED = saved


def test_seeded_server_ids_replay_byte_for_byte(tmp_path, monkeypatch):
    """RESEMBL_SEED pins request and generation ids for replay.

    Two servers started with the same seed draw the same generation, and a
    request handler draws the same first request_id, so a recorded server
    run can be replayed byte-for-byte instead of leaking OS entropy into
    the generation endpoint and log correlation ids.
    """
    from resembl import diagnostics
    from resembl.diagnostics import SEED_ENV_VAR

    db = tmp_path / "seeded.db"
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))

    def _run() -> tuple[str, str]:
        saved = _reset_sample_rng(diagnostics)
        try:
            with patch.dict("os.environ", {SEED_ENV_VAR: "1234"}):
                engine = create_engine(f"sqlite:///{db}")
                SQLModel.metadata.create_all(engine)
                httpd = server.serve(f"sqlite:///{db}", port=0)
                try:
                    gen = httpd.runtime_generation
                    first_id = server._seeded_uuid_hex()[:12]
                    return gen, first_id
                finally:
                    httpd.server_close()
                    engine.dispose()
        finally:
            _restore_sample_rng(diagnostics, saved)

    first_gen, first_id = _run()
    second_gen, second_id = _run()
    assert first_gen == second_gen
    assert first_id == second_id
    # unseeded path still unique
    with patch.dict("os.environ"):
        import os as _os

        _os.environ.pop(SEED_ENV_VAR, None)
        saved = _reset_sample_rng(diagnostics)
        try:
            a = server._seeded_uuid_hex()
            b = server._seeded_uuid_hex()
            assert a != b
        finally:
            _restore_sample_rng(diagnostics, saved)


def test_blank_seed_uses_os_randomness_not_sampling_stream():
    """RESEMBL_SEED="" counts as unset in _seeded_uuid_hex.

    ``sample_rng`` already treats a blank seed as unset (OS-drawn sampling
    seed); ``_seeded_uuid_hex`` used to treat it as set, so ids were drawn
    from the sampling generator while it had been built from an OS seed —
    replay used the wrong stream.  A blank seed must leave that generator
    untouched and take the uuid4 path like the unset case.
    """
    from resembl import diagnostics
    from resembl.diagnostics import SEED_ENV_VAR

    for blank in ("", "   "):
        with patch.dict("os.environ", {SEED_ENV_VAR: blank}):
            saved = _reset_sample_rng(diagnostics)
            try:
                a = server._seeded_uuid_hex()
                b = server._seeded_uuid_hex()
                assert a != b
                with diagnostics._SAMPLE_LOCK:
                    assert diagnostics._SAMPLE_RNG is None
            finally:
                _restore_sample_rng(diagnostics, saved)


def test_snapshot_distinguishes_blob_from_text(tmp_path):
    db = tmp_path / "types.db"
    engine = create_engine(f"sqlite:///{db}")
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
            "VALUES ('type-test', '[]', 'ret', X'6162', '[]', NULL)"
        )
        blob_digest = index_digest(connection)
        connection.exec_driver_sql(
            "UPDATE snippet SET minhash = '6162' WHERE checksum = 'type-test'"
        )
        assert index_digest(connection) != blob_digest
    engine.dispose()


@pytest.fixture(name="pinned_server")
def pinned_server_fixture(tmp_path, monkeypatch):
    """A warm engine on an empty SQLite index, with runtime verification stubbed."""
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RESEMBL_RUNTIME_MANIFEST", str(manifest))
    monkeypatch.setattr(runtime_attestation, "verify_runtime", lambda *_: None)
    engine = create_engine(f"sqlite:///{tmp_path / 'fixture.db'}")
    SQLModel.metadata.create_all(engine)
    httpd = server.serve(f"sqlite:///{tmp_path / 'fixture.db'}", port=0)
    # poll_interval=0.01: shutdown() blocks until the serve loop notices, so
    # the 0.5s default added ~0.5s of teardown to every server test here.
    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    with Session(httpd.engine) as session:
        digest = index_digest(session.connection())
    yield httpd, digest
    httpd.shutdown()
    httpd.server_close()
    thread.join(5)
    assert not thread.is_alive(), "pinned query serve loop never finished"
    engine.dispose()


def _request(httpd, path, body=None, method="POST"):
    """Return (status, parsed JSON, headers) for one request."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{httpd.server_address[1]}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.load(response), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc), exc.headers


def _pinned_body(httpd, digest, **overrides):
    body = {
        "query": "ret",
        "index_sha256": digest,
        "artifact_sha256": "a" * 64,
        "generation": httpd.runtime_generation,
    }
    body.update(overrides)
    return body


def test_runtime_generation_endpoint_reports_process_generation(pinned_server):
    httpd, _digest = pinned_server
    status, body, _headers = _request(httpd, "/runtime-generation", method="GET")
    assert status == 200
    assert body == {"generation": httpd.runtime_generation}


def test_find_pinned_rejects_get(pinned_server):
    httpd, _digest = pinned_server
    status, _body, headers = _request(httpd, "/find-pinned", method="GET")
    assert status == 405
    assert headers["Allow"] == "POST"


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"index_sha256": "xyz"}, "index_sha256"),
        ({"index_sha256": "A" * 64}, "index_sha256"),
        ({"index_sha256": 5}, "index_sha256"),
        ({"query": 5}, "query"),
        ({"query": "   "}, "query"),
    ],
)
def test_find_pinned_rejects_malformed_request(pinned_server, overrides, field):
    httpd, digest = pinned_server
    status, body, _headers = _request(
        httpd, "/find-pinned", _pinned_body(httpd, digest, **overrides)
    )
    assert status == 400
    assert field in body["error"]


def test_find_pinned_without_manifest_env_is_unavailable(pinned_server, monkeypatch):
    httpd, digest = pinned_server
    monkeypatch.delenv("RESEMBL_RUNTIME_MANIFEST")
    status, body, _headers = _request(httpd, "/find-pinned", _pinned_body(httpd, digest))
    assert status == 503
    assert body == {"error": "runtime identity unavailable"}


def test_find_pinned_runtime_mismatch_is_unavailable(pinned_server, monkeypatch):
    httpd, digest = pinned_server

    def refuse(*_args):
        raise ValueError("runtime file mismatch")

    monkeypatch.setattr(runtime_attestation, "verify_runtime", refuse)
    status, body, _headers = _request(httpd, "/find-pinned", _pinned_body(httpd, digest))
    assert status == 503
    assert body == {"error": "pinned index unavailable"}


def test_snapshot_refuses_non_sqlite_connection():
    class Dialect:
        name = "postgresql"

    class Connection:
        dialect = Dialect()

    with pytest.raises(ValueError, match="require SQLite"):
        index_digest(Connection())


def test_snapshot_rejects_non_finite_real(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'inf.db'}")
    SQLModel.metadata.create_all(engine)
    # The `ck_lsh_meta_threshold` CHECK refuses a non-finite threshold
    # through the model schema, so seed the corrupt row on a legacy
    # unconstrained table — the shape a pre-constraint database (or a
    # hand-edited one) presents to the snapshot.
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE lsh_meta")
        connection.exec_driver_sql(
            "CREATE TABLE lsh_meta (id INTEGER NOT NULL, threshold FLOAT NOT NULL, "
            "num_perm INTEGER NOT NULL, PRIMARY KEY (id))"
        )
        connection.exec_driver_sql(
            "INSERT INTO lsh_meta (id,threshold,num_perm) VALUES (1, ?, 128)", (float("inf"),)
        )
        with pytest.raises(ValueError, match="unsupported SQLite snapshot value"):
            index_digest(connection)
    engine.dispose()


def test_snapshot_enforces_row_limit(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'limit.db'}")
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO app_meta (key,value) VALUES ('a','1'),('b','2')")
        monkeypatch.setattr("resembl.pinned_snapshot.MAX_SNAPSHOT_ROWS", 1)
        with pytest.raises(ValueError, match="qualification limit"):
            index_digest(connection)
    engine.dispose()
