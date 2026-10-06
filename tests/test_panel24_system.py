from types import SimpleNamespace

import app.panel24.system as system


def test_system_view_is_presentation_data_without_raw_objects(monkeypatch, tmp_path):
    monkeypatch.setattr(system, "load_config", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(system, "get_version", lambda: "0.1.0-023.04")
    monkeypatch.setattr(system, "count_clients", lambda: 7)
    monkeypatch.setattr(system, "list_backups", lambda: [1, 2])
    monkeypatch.setattr(
        system,
        "collect_health_checks",
        lambda: [
            SimpleNamespace(name="sg-hostd", status="ok", message="running"),
            SimpleNamespace(name="Настройки Xray Reality", status="error", message="legacy"),
            SimpleNamespace(name="Mihomo Multi-Protocol", status="warning", message="check"),
        ],
    )
    monkeypatch.setattr(
        system,
        "_read_meminfo",
        lambda path=None: {"MemTotal": 1024 * 1024, "MemAvailable": 512 * 1024},
    )
    monkeypatch.setattr(system, "_read_load", lambda: (0.25, 0.20, 0.10))
    monkeypatch.setattr(system.os, "cpu_count", lambda: 2)
    monkeypatch.setattr(
        system.shutil,
        "disk_usage",
        lambda path: SimpleNamespace(total=1000, used=250, free=750),
    )

    view = system.build_system_view()

    assert view["version"] == "0.1.0-023.04"
    assert view["clients"] == 7
    assert view["backups"] == 2
    assert view["resources"]["memory"]["percent"] == 50
    assert view["resources"]["disk"]["percent"] == 25
    assert view["health_state"] == "warning"
    assert all("Reality" not in item["name"] for item in view["health"])


def test_system_template_has_no_json_dump():
    from pathlib import Path

    template = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "panel24"
        / "templates"
        / "system.html"
    ).read_text(encoding="utf-8")

    assert "|tojson" not in template
    assert "<pre" not in template
    assert "system.resources" in template
