from sg_hostd import commands
from pathlib import Path
from unittest.mock import patch

def test_barrier_does_not_restart_applied_services(monkeypatch):
    calls = []
    monkeypatch.setattr(commands, "_service_is_active", lambda unit: calls.append(unit) or True)
    monkeypatch.setattr(commands.time, "sleep", lambda _: None)
    monkeypatch.setattr(commands.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("unexpected restart")))
    units = ["xray.service", "sg-gateway-cascade-awg-ingress.service"]
    assert commands._verify_cascade_ingress_units(units)["ok"]
    assert calls == units * 2

def test_barrier_reports_failed_required_unit(monkeypatch):
    monkeypatch.setattr(commands, "_service_is_active", lambda unit: unit != "xray.service")
    result = commands._verify_cascade_ingress_units(["xray.service", "mihomo.service"], timeout=0)
    assert not result["ok"]
    assert result["failed"] == ["xray.service"]

def test_cascade_path_does_not_run_blanket_restart():
    source = (Path(__file__).resolve().parents[1] / "hostd/sg_hostd/commands.py").read_text()
    body = source.split("def _cascade_ingress_refresh()", 1)[1].split("def _cascade_service(", 1)[0]
    assert "_restart_active_protocol_runtimes()" not in body
    assert '_verify_cascade_ingress_units(required)' in body
    assert 'if not split.get("ok"):' in body
    assert '"runtime.restart.all": _restart_active_protocol_runtimes' in source
