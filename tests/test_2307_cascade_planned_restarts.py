from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
import pytest
from app.cascade import service_control

def state(active="active", result="success", loaded="loaded"):
    return SimpleNamespace(returncode=0, stdout=f"LoadState={loaded}\nActiveState={active}\nResult={result}\n")

@pytest.mark.parametrize("active,result,reset", [
    ("active", "success", True),
    ("failed", "start-limit-hit", True),
    ("failed", "exit-code", False),
    ("inactive", "success", False),
    ("activating", "success", False),
])
def test_preparation_does_not_clear_unrelated_failures(monkeypatch, active, result, reset):
    run = Mock(side_effect=[state(active,result), SimpleNamespace(returncode=0)])
    monkeypatch.setattr(service_control.subprocess, "run", run)
    assert service_control.prepare_planned_restart("sg-gateway-cascade.service")
    assert run.call_count == (2 if reset else 1)
    if reset:
        assert run.call_args.args[0] == ["systemctl", "reset-failed", "sg-gateway-cascade.service"]

def test_uninstalled_optional_unit_is_not_reset(monkeypatch):
    run = Mock(return_value=state(loaded="not-found"))
    monkeypatch.setattr(service_control.subprocess, "run", run)
    assert not service_control.prepare_planned_restart("sg-gateway-singbox.service", optional=True)
    assert run.call_count == 1

def test_other_services_are_never_reset(monkeypatch):
    run = Mock()
    monkeypatch.setattr(service_control.subprocess, "run", run)
    with pytest.raises(ValueError):
        service_control.prepare_planned_restart("ssh.service")
    run.assert_not_called()

def test_automatic_crash_loop_guard_remains_enabled():
    root = Path(__file__).resolve().parents[1]
    unit = (root / "deploy/sg-gateway-cascade.service").read_text()
    sidecar = (root / "app/cascade/sidecar.py").read_text()
    assert "Restart=on-failure" in unit
    assert "StartLimitIntervalSec=0" not in unit
    assert "reset-failed" not in sidecar
    assert "prepare_planned_restart" not in sidecar
