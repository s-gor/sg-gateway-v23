from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hostd"))

from app.db import connect, init_db
from sg_hostd import client_runtime as runtime


def _seed_dirty(engine: str) -> None:
    init_db()
    with connect() as connection:
        connection.execute(
            "INSERT INTO runtime_dirty_engines(engine) VALUES (?)",
            (engine,),
        )


def _dirty() -> set[str]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT engine FROM runtime_dirty_engines"
        ).fetchall()
    return {str(row["engine"]) for row in rows}


def _sandbox_runtime(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runtime, "CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(runtime, "LOCK_FILE", tmp_path / "clients.lock")
    monkeypatch.setattr(runtime, "_repair_deployment_configs", lambda: None)


def test_changed_apply_rebuilds_only_dirty_engine_and_clears_success(monkeypatch, tmp_path):
    _sandbox_runtime(monkeypatch, tmp_path)
    _seed_dirty("xray")
    calls = []

    monkeypatch.setattr(
        runtime,
        "_apply_xray",
        lambda: (calls.append("xray") or runtime.EngineResult("xray", True, "xray ok", 1)),
    )
    monkeypatch.setattr(
        runtime,
        "_apply_sgclient",
        lambda: (calls.append("sgclient") or runtime.EngineResult("sgclient", True, "sg ok", 1)),
    )
    monkeypatch.setattr(runtime, "_apply_awg", lambda: (_ for _ in ()).throw(AssertionError("AWG2 must not run")))
    monkeypatch.setattr(runtime, "_apply_awg31_runtime", lambda: (_ for _ in ()).throw(AssertionError("AWG31 must not run")))
    monkeypatch.setattr(runtime, "_apply_mihomo", lambda: (_ for _ in ()).throw(AssertionError("Mihomo must not run")))
    monkeypatch.setattr(runtime, "_apply_singbox", lambda: (_ for _ in ()).throw(AssertionError("sing-box must not run")))

    result = runtime.apply_changed_clients()

    assert result["ok"] is True
    assert result["changed_engines"] == ["xray"]
    assert calls == ["xray", "sgclient"]
    assert _dirty() == set()


def test_failed_targeted_engine_stays_dirty_for_retry(monkeypatch, tmp_path):
    _sandbox_runtime(monkeypatch, tmp_path)
    _seed_dirty("xray")

    monkeypatch.setattr(
        runtime,
        "_apply_xray",
        lambda: runtime.EngineResult("xray", False, "xray failed", 1),
    )
    monkeypatch.setattr(
        runtime,
        "_apply_sgclient",
        lambda: runtime.EngineResult("sgclient", True, "sg ok", 1),
    )

    result = runtime.apply_changed_clients()

    assert result["ok"] is False
    assert _dirty() == {"xray"}


def test_deleted_credential_tombstone_is_still_seen_as_changed(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _seed_dirty("xray")
    # No device_credentials row exists at all: the journal itself must carry
    # the engine identity after deletion.
    assert runtime._changed_engines() == {"xray"}
