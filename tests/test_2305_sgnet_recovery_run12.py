"""SG-Net RUN12: exercise safe recovery decisions without root/systemd."""
from pathlib import Path
from types import SimpleNamespace

from app import sgnet_status
from sg_hostd import sgnet_recovery as recovery

ROOT = Path(__file__).resolve().parents[1]


def test_missing_config_and_unit_never_report_ready(monkeypatch, tmp_path):
    monkeypatch.setattr(recovery, "UNIT", tmp_path / "no-unit")
    monkeypatch.setattr(recovery, "CONFIG", tmp_path / "no-server.json")
    monkeypatch.setattr(recovery, "BINARY", tmp_path / "sgnet-server")
    monkeypatch.setattr(recovery, "RESTART_MARKER", tmp_path / ".restart-required")
    (tmp_path / "sgnet-server").write_text("mock")
    monkeypatch.setattr(recovery, "_cmd", lambda *args, **kwargs: True)
    monkeypatch.setattr(recovery, "_listener", lambda: True)
    state = recovery.inspect_sgnet()
    assert state["service_active"] and state["port_listening"]
    assert not state["ready"]
    assert state["needs_recovery"]
    assert set(state["missing"]) == {"unit", "config"}


def test_restart_refuses_missing_config_without_stopping_process(monkeypatch, tmp_path):
    monkeypatch.setattr(recovery, "UNIT", tmp_path / "not-installed")
    monkeypatch.setattr(recovery, "CONFIG", tmp_path / "missing.json")
    monkeypatch.setattr(recovery, "BINARY", tmp_path / "server")
    monkeypatch.setattr(recovery, "RESTART_MARKER", tmp_path / ".restart-required")
    monkeypatch.setattr(recovery, "_listener", lambda: True)
    called = []
    monkeypatch.setattr(recovery, "_cmd", lambda *args, **kwargs: called.append(args) or True)
    import pytest
    with pytest.raises(RuntimeError, match="заблокирован"):
        recovery.restart_sgnet()
    assert not any("restart" in args for args in called)


def test_pending_restart_is_not_usable_even_with_files(monkeypatch, tmp_path):
    config = tmp_path / "server.json"
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert.write_text("dummy")
    key.write_text("dummy")
    config.write_text(__import__("json").dumps({
        "listen": "127.0.0.1:18443", "devices": {},
        "cert_file": str(cert), "key_file": str(key),
    }))
    unit, binary = tmp_path / "sgnet.service", tmp_path / "sgnet-server"
    unit.touch()
    binary.touch()
    marker = tmp_path / ".restart-required"
    marker.touch()
    for keyname, value in {"UNIT": unit, "CONFIG": config, "BINARY": binary, "RESTART_MARKER": marker}.items():
        monkeypatch.setattr(recovery, keyname, value)
    monkeypatch.setattr(recovery, "_cmd", lambda *a, **k: True)
    monkeypatch.setattr(recovery, "_listener", lambda: True)
    state = recovery.inspect_sgnet()
    assert state["restart_required"]
    assert not state["ready"]
    assert not state["needs_recovery"]


def test_panel_distinguishes_recovery_from_running(monkeypatch):
    monkeypatch.setattr(sgnet_status, "run_hostd_command", lambda *a, **k: SimpleNamespace(
        status="ok",
        payload={"ready": False, "needs_recovery": True,
                 "missing": ["unit", "config"], "service_active": True,
                 "port_listening": True}))
    state = sgnet_status.sgnet_status()
    assert state["status"] == "unavailable"
    assert "unit" in state["message"]


def test_run12_ui_and_installer_contract():
    recovery = (ROOT / "hostd/sg_hostd/sgnet_recovery.py").read_text()
    panel = (ROOT / "app/web/templates/_sgnet_panel.html").read_text()
    page = (ROOT / "app/web/templates/connections.html").read_text()
    script = (ROOT / "deploy/sgnet-recovery-panel-run12.sh").read_text()
    assert "data-sgnet-repair-form" in panel
    assert "sgnet_recover" in panel
    assert "sgnet_restart" in page
    assert "restart_required" in recovery
    assert 'systemctl", "daemon-reload"' in recovery
    assert 'systemctl", "restart", SERVICE' in recovery
    assert "sg-gateway-sgnet.service" not in script  # RUN12 must not restart it
    assert "sgnet-before-run12" in script
    assert "http://127.0.0.1:18080/health" in script
