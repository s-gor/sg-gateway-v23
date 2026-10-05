from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = (ROOT / "app/clients/repository.py").read_text(encoding="utf-8")
RUNTIME = (ROOT / "app/clients/runtime.py").read_text(encoding="utf-8")
CLIENT = (ROOT / "app/web/templates/client_detail.html").read_text(encoding="utf-8")
JOB = (ROOT / "app/web/templates/operation_job.html").read_text(encoding="utf-8")


def test_device_limit_is_four_in_repository_and_ui() -> None:
    assert "MAX_DEVICES_PER_CLIENT = 4" in REPOSITORY
    assert '"SELECT COUNT(*) FROM devices WHERE client_id = ?"' in REPOSITORY
    assert "if int(device_count) >= MAX_DEVICES_PER_CLIENT:" in REPOSITORY
    assert "Устройств: {{ client.device_count }}/4" in CLIENT
    assert "client.device_count >= 4" in CLIENT
    assert "Лимит устройств" in CLIENT


def test_add_device_runtime_failure_is_normalized_for_route_rollback() -> None:
    assert 'result = run_hostd_command(command, timeout=300)' in RUNTIME
    assert '"clients.apply.changed" if changed_only else "clients.apply"' in RUNTIME
    assert "except Exception as exc:" in RUNTIME
    assert "raise ClientWorkflowError(" in RUNTIME


def test_tls_issue_reopens_https_panel_automatically() -> None:
    assert "const isTlsSwitch = root.dataset.kind === 'tls_issue';" in JOB
    assert "HTTPS включён. Открываю панель автоматически…" in JOB
    assert "window.setTimeout(() => window.location.replace(target.href), 900);" in JOB
    assert "результат откроется только по кнопке" in JOB
