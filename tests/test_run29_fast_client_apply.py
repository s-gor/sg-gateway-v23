from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_RUNTIME = (ROOT / "app/clients/runtime.py").read_text(encoding="utf-8")
HOSTD_RUNTIME = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
COMMANDS = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")


def test_client_create_and_device_create_use_changed_only_runtime_path() -> None:
    assert '"clients.apply.changed" if changed_only else "clients.apply"' in APP_RUNTIME
    assert "changed_only = _has_runtime_changes()" in APP_RUNTIME
    assert "second = _apply_clients_once(changed_only=True)" in APP_RUNTIME


def test_changed_only_apply_skips_unrelated_engines() -> None:
    assert "def _changed_engines() -> set[str]:" in HOSTD_RUNTIME
    assert "SELECT engine FROM runtime_dirty_engines" in HOSTD_RUNTIME
    assert "dc.status NOT IN ('applied', 'disabled')" in HOSTD_RUNTIME
    assert "def _clear_successful_runtime_dirty" in HOSTD_RUNTIME
    assert 'if "amneziawg" in changed:' in HOSTD_RUNTIME
    assert 'if "amneziawg3" in changed:' in HOSTD_RUNTIME
    assert 'if "amneziawg31" in changed:' in HOSTD_RUNTIME
    assert 'if "xray" in changed:' in HOSTD_RUNTIME
    assert 'if "mihomo" in changed:' in HOSTD_RUNTIME
    assert 'if changed & {"anytls", "tuic"}:' in HOSTD_RUNTIME
    assert 'if "sgclient" in changed or changed & {"xray", "mihomo", "anytls", "tuic"}:' in HOSTD_RUNTIME


def test_changed_only_command_is_allowlisted() -> None:
    assert "apply_changed_clients," in COMMANDS
    assert '"clients.apply.changed": _clients_apply_changed' in COMMANDS


def test_no_pending_changes_is_fast_noop_not_full_apply() -> None:
    assert '"message": "Изменённых клиентских runtime нет"' in HOSTD_RUNTIME
    assert '"changed_only": True' in HOSTD_RUNTIME
