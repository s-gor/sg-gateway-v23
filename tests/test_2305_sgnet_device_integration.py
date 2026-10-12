from __future__ import annotations
import base64
import json
from pathlib import Path
from types import SimpleNamespace

from app.clients import exports, repository
from app.engines import provisioning
from sg_hostd import sgnet_runtime


ROOT = Path(__file__).resolve().parents[1]


def test_sgnet_shown_after_naive_in_all_client_forms():
    for name in ("_client_edit_dialogs.html", "clients.html", "client_detail.html"):
        source = (ROOT / "app/web/templates" / name).read_text(encoding="utf-8")
        assert 'name="protocols" value="sgnet"' in source
        assert source.index('value="naiveproxy"') < source.index('value="sgnet"')
    edit = (ROOT / "app/web/templates/_client_edit_dialogs.html").read_text(encoding="utf-8")
    assert edit.count('name="protocols" value="sgnet"') == 2


def test_sgnet_credentials_per_device_are_unique(monkeypatch):
    monkeypatch.setattr(provisioning, "_tls_endpoint", lambda: ("dc1.casacam.net", "dc1.casacam.net"))
    name1, raw1 = provisioning.build_engine_config("sgnet", 13, "Desktop")
    name2, raw2 = provisioning.build_engine_config("sgnet", 14, "Mobile")
    c1, c2 = json.loads(raw1), json.loads(raw2)
    assert name1 == c1["device_id"] == "sggw-13"
    assert name2 == c2["device_id"] == "sggw-14"
    assert c1["secret_base64"] != c2["secret_base64"]
    assert len(base64.b64decode(c1["secret_base64"], validate=True)) == 32
    assert c1["alpn"] == "sg-net/1"
    assert c1["server"] == "dc1.casacam.net:443"


def test_client_access_selects_sgnet_and_requires_running_addon(monkeypatch):
    engines, _, _ = repository._parse_access("sgnet")
    assert engines == ["sgnet"]
    monkeypatch.setattr(repository, "tls_overview", lambda: {"https_ready": True})
    import app.sgnet_status as status_mod
    monkeypatch.setattr(status_mod, "sgnet_status", lambda: {"status": "unavailable"})
    assert "SG-Net" in repository._validate_access(["sgnet"], ["sgnet"])
    monkeypatch.setattr(status_mod, "sgnet_status", lambda: {"status": "ok"})
    assert repository._validate_access(["sgnet"], ["sgnet"]) is None


def test_server_config_apply_is_transactional_preserves_legacy_and_is_idempotent(tmp_path, monkeypatch):
    secret = base64.b64encode(b"A" * 32).decode("ascii")
    legacy = base64.b64encode(b"B" * 32).decode("ascii")
    config = tmp_path / "server.json"
    unit = tmp_path / "sg-gateway-sgnet.service"
    unit.write_text("existing")
    before = {"listen": "127.0.0.1:18443", "cert_file": "/cert", "key_file": "/key",
              "devices": {"sgnet-windows-test": {"secret_base64": legacy, "revoked": False}}}
    config.write_text(json.dumps(before))
    monkeypatch.setattr(sgnet_runtime, "CONFIG", config)
    monkeypatch.setattr(sgnet_runtime, "UNIT", unit)
    monkeypatch.setattr(sgnet_runtime, "_status_snapshot", lambda engine: {17: "creating"})
    states = []
    monkeypatch.setattr(sgnet_runtime, "_set_engine_status", lambda *args: states.append(args))
    monkeypatch.setattr(sgnet_runtime, "_set_failure_status", lambda *args, **kwargs: states.append(("failed",)))
    current = [{"client_id": 17, "config_json": json.dumps({
        "device_id": "sggw-17", "secret_base64": secret})}]
    monkeypatch.setattr(sgnet_runtime, "_deployment_rows", lambda engine: current)
    restarts = []
    monkeypatch.setattr(sgnet_runtime, "_run_service", lambda: (restarts.append(1) or True))
    first = sgnet_runtime.apply_sgnet()
    assert first.ok and len(restarts) == 1
    now = json.loads(config.read_text())
    assert now["devices"]["sgnet-windows-test"]["secret_base64"] == legacy
    assert now["devices"]["sggw-17"]["secret_base64"] == secret
    # Unchanged SG-Net credentials must not restart an active connection.
    class Active:
        returncode = 0
    monkeypatch.setattr(sgnet_runtime.subprocess, "run", lambda *args, **kwargs: Active())
    second = sgnet_runtime.apply_sgnet()
    assert second.ok and len(restarts) == 1
    current.clear()
    third = sgnet_runtime.apply_sgnet()
    assert third.ok and len(restarts) == 2
    assert json.loads(config.read_text())["devices"] == before["devices"]


def test_bad_sgnet_credentials_never_mutate_config(tmp_path, monkeypatch):
    path = tmp_path / "server.json"
    before = {"listen": "127.0.0.1:18443", "devices": {}}
    path.write_text(json.dumps(before))
    unit = tmp_path / "sg-gateway-sgnet.service"
    unit.write_text("unit")
    monkeypatch.setattr(sgnet_runtime, "CONFIG", path)
    monkeypatch.setattr(sgnet_runtime, "UNIT", unit)
    monkeypatch.setattr(sgnet_runtime, "_status_snapshot", lambda engine: {})
    monkeypatch.setattr(sgnet_runtime, "_set_failure_status", lambda *args, **kwargs: None)
    monkeypatch.setattr(sgnet_runtime, "_deployment_rows", lambda engine: [{
        "client_id": 17,
        "config_json": json.dumps({"device_id": "sggw-17", "secret_base64": "invalid!"})
    }])
    result = sgnet_runtime.apply_sgnet()
    assert not result.ok
    assert json.loads(path.read_text()) == before


def test_link_and_json_are_compatible_with_sgnet_windows_runtime(monkeypatch):
    secret = base64.b64encode(b"Z" * 32).decode("ascii")
    payload = {"device_id": "sggw-17", "secret_base64": secret,
               "server": "dc1.casacam.net:443", "server_name": "dc1.casacam.net"}
    monkeypatch.setattr(exports, "_deployment_config", lambda *args, **kwargs: payload)
    client = SimpleNamespace(id=2, name="Test")
    uri = exports.build_sgnet_link(client).body
    assert uri.startswith("sgnet://dc1.casacam.net:443?")
    assert "device_id=sggw-17" in uri
    assert "v=1" in uri
    data = json.loads(exports.build_sgnet_json(client).body)
    assert data == {"listen": "127.0.0.1:10888", **payload}
