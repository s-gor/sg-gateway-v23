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
    assert "/connections/sgnet/recover" in panel
    assert "/connections/sgnet/restart" in page
    assert "restart_required" in recovery
    assert 'systemctl", "daemon-reload"' in recovery
    assert 'systemctl", "restart", SERVICE' in recovery
    assert "sg-gateway-sgnet.service" not in script  # RUN12 must not restart it
    assert "sgnet-before-run12" in script
    assert "http://127.0.0.1:18080/health" in script


def test_recovery_stages_new_files_without_restart_and_restores_autostart(monkeypatch, tmp_path):
    """Simulate a deleted /etc/sg-gateway/sgnet directory without touching systemd."""
    import json
    import os
    import sg_hostd.client_runtime as clients

    cert = tmp_path / "cert-source.pem"
    key = tmp_path / "key-source.pem"
    cert.write_text("dummy-cert")
    key.write_text("dummy-key")
    binary = tmp_path / "sgnet-server"
    binary.write_bytes(b"test")
    binary.chmod(0o755)
    stream = tmp_path / "sg-gateway-443.conf"
    stream.write_text("map ALPN { sg-net/1 127.0.0.1:18443; }")
    cfgdir = tmp_path / "sgnet"
    unit = tmp_path / "sg-gateway-sgnet.service"
    for name, value in {
        "CERT": cert, "KEY": key, "BINARY": binary, "STREAM": stream,
        "CONFIG": cfgdir / "server.json", "TLS_DIR": cfgdir / "tls",
        "RESTART_MARKER": cfgdir / ".restart-required", "UNIT": unit,
    }.items():
        monkeypatch.setattr(recovery, name, value)

    class FakeSSLContext:
        def load_cert_chain(self, certfile, keyfile):
            assert Path(certfile).is_file() and Path(keyfile).is_file()

    monkeypatch.setattr(recovery.ssl, "SSLContext", lambda *a, **kw: FakeSSLContext())
    monkeypatch.setattr(recovery.pwd, "getpwnam", lambda *_: SimpleNamespace(pw_gid=os.getgid()))
    monkeypatch.setattr(recovery.os, "chown", lambda *a: None)
    monkeypatch.setattr(recovery.os, "fchown", lambda *a: None)
    monkeypatch.setattr(clients, "_deployment_rows", lambda engine: [])
    commands = []
    monkeypatch.setattr(recovery, "_cmd", lambda *args, **kwargs: commands.append(args) or True)
    monkeypatch.setattr(recovery, "_listener", lambda: True)
    restored = recovery.recover_sgnet()
    assert restored["restart_required"]
    assert json.loads(recovery.CONFIG.read_text())["devices"] == {}
    assert recovery.RESTART_MARKER.is_file() and unit.is_file()
    assert ("systemctl", "daemon-reload") in commands
    assert ("systemctl", "enable", recovery.SERVICE) in commands
    assert not any(args[:2] == ("systemctl", "restart") for args in commands)
    state = recovery.inspect_sgnet()
    assert not state["ready"] and state["restart_required"]
    monkeypatch.setattr(recovery, "_tls_ready", lambda: True)
    result = recovery.restart_sgnet()
    assert result["restarted"]
    assert not recovery.RESTART_MARKER.exists()
    assert recovery.inspect_sgnet()["ready"]


def test_run12_installer_ends_before_self_extracting_payload():
    script = (ROOT / "deploy/sgnet-recovery-panel-run12.sh").read_text(encoding="utf-8")
    assert script.rstrip().endswith("exit 0  # Do not execute the appended self-extracting payload marker.")

def test_restart_waits_until_tls_alpn_ready(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setattr(recovery, "inspect_sgnet", lambda: {
        "config_valid": True, "unit_present": True, "binary_present": True})
    marker = tmp_path / ".restart-required"
    marker.touch()
    monkeypatch.setattr(recovery, "RESTART_MARKER", marker)
    calls = []
    monkeypatch.setattr(recovery, "_cmd", lambda *a, **k: calls.append(a) or True)
    iterations = iter((False, False, True))
    monkeypatch.setattr(recovery, "_tls_ready", lambda: next(iterations))
    monkeypatch.setattr(recovery.time, "sleep", lambda n: None)
    result = recovery.restart_sgnet()
    assert result["restarted"] is True
    assert len(calls) == 1
    assert not marker.exists()


def test_restart_does_not_clear_marker_if_tls_alpn_still_fails(monkeypatch, tmp_path):
    import pytest
    monkeypatch.setattr(recovery, "inspect_sgnet", lambda: {
        "config_valid": True, "unit_present": True, "binary_present": True})
    marker = tmp_path / ".restart-required"
    marker.touch()
    monkeypatch.setattr(recovery, "RESTART_MARKER", marker)
    monkeypatch.setattr(recovery, "_cmd", lambda *a, **k: True)
    monkeypatch.setattr(recovery, "_tls_ready", lambda: False)
    t = [0.0]
    monkeypatch.setattr(recovery.time, "monotonic", lambda: (t.__setitem__(0, t[0]+10) or t[0]))
    monkeypatch.setattr(recovery.time, "sleep", lambda n: None)
    with pytest.raises(RuntimeError, match="25 секунд"):
        recovery.restart_sgnet()
    assert marker.exists()


def test_run13_waits_for_alpn_protocol_instead_of_tcp_port():
    source = (ROOT / "hostd/sg_hostd/sgnet_recovery.py").read_text()
    assert 'ctx.set_alpn_protocols(["sg-net/1"])' in source
    assert 'tls.selected_alpn_protocol() == "sg-net/1"' in source
    assert 'time.monotonic() + 25' in source
