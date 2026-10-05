from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
REPOSITORY = (ROOT / "app/clients/repository.py").read_text(encoding="utf-8")
CLIENT = (ROOT / "app/web/templates/client_detail.html").read_text(encoding="utf-8")
JOB = (ROOT / "app/web/templates/operation_job.html").read_text(encoding="utf-8")


def test_device_limit_is_four_in_route_repository_and_ui() -> None:
    assert "MAX_DEVICES_PER_CLIENT = 4" in MAIN
    assert "len(list_devices(client_id)) >= MAX_DEVICES_PER_CLIENT" in MAIN
    assert '"SELECT COUNT(*) FROM devices WHERE client_id = ?"' in REPOSITORY
    assert "if int(device_count) >= 4:" in REPOSITORY
    assert "Устройств: {{ client.device_count }}/{{ max_devices }}" in CLIENT
    assert "Лимит устройств" in CLIENT


def test_add_device_failure_never_surfaces_raw_500() -> None:
    start = MAIN.index('@app.post("/clients/<int:client_id>/devices")')
    end = MAIN.index('@app.post("/clients/<int:client_id>/devices/<int:device_id>/enable")')
    route = MAIN[start:end]
    assert "except Exception as exc:" in route
    assert "_rollback_client_change(snapshot, exc)" in route


def test_tls_issue_reopens_https_panel_automatically() -> None:
    assert "const isTlsSwitch = root.dataset.kind === 'tls_issue';" in JOB
    assert "HTTPS включён. Открываю панель автоматически…" in JOB
    assert "window.setTimeout(() => window.location.replace(target.href), 900);" in JOB
