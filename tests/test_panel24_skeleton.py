from pathlib import Path

from flask import Flask

import app.panel24.blueprint as panel_blueprint
from app.panel24 import create_panel24_blueprint


def test_panel24_blueprint_renders_all_primary_screens(monkeypatch):
    monkeypatch.setattr(panel_blueprint, "build_system_view", lambda: {"health_state":"ok","version":"23.04","clients":0,"backups":0,"resources":{"cpu":{"percent":0,"load":"0 / 0 / 0","cores":1},"memory":{"percent":0,"used":"0","available":"0","total":"0"},"disk":{"percent":0,"used":"0","free":"0","total":"0","path":"/"}},"health":[]})
    monkeypatch.setattr(panel_blueprint, "build_connections_view", lambda: {"active_count":0,"warning_count":0,"protocols":[]})
    monkeypatch.setattr(panel_blueprint, "build_clients_view", lambda: {"total":0,"enabled":0,"rows":[]})
    monkeypatch.setattr(panel_blueprint, "build_outbounds_view", lambda: {"items":[]})
    monkeypatch.setattr(panel_blueprint, "build_routing_view", lambda: {"cards":[]})
    monkeypatch.setattr(panel_blueprint, "build_cascade_view", lambda: {"role":"","enabled":False,"ready_count":0,"active":"","channels":[]})
    monkeypatch.setattr(panel_blueprint, "build_security_view", lambda: {"panel":{"host":"127.0.0.1","port":63443,"environment":"test","password_default":False},"tls":{"ready":False,"domain":"—","issuer":"—","expires":"—"}})
    monkeypatch.setattr(panel_blueprint, "build_maintenance_view", lambda: {"version":"23.04","backup_count":0,"operations":[]})
    monkeypatch.setattr(panel_blueprint, "build_help_view", lambda: {"topics":[]})

    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(create_panel24_blueprint())

    expected = ("system","connections","clients","outbounds","routing","cascade","security","maintenance","help")

    with app.test_client() as client:
        assert client.get("/panel24").status_code == 200
        for page in expected:
            assert client.get(f"/panel24/{page}").status_code == 200


def test_panel24_has_no_legacy_frontend_dependencies_or_raw_json():
    root = Path(__file__).resolve().parents[1] / "app" / "panel24"
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".py", ".html", ".css", ".js"}
    )

    assert "app.web" not in text
    assert "web/templates" not in text
    assert "web/static" not in text
    assert "|tojson" not in text
    assert "localStorage" not in text


def test_primary_templates_do_not_present_reality():
    root = Path(__file__).resolve().parents[1] / "app" / "panel24" / "templates"
    visible = "\n".join(path.read_text(encoding="utf-8") for path in root.glob("*.html") if path.name != "page.html")
    assert "Reality TCP" not in visible
    assert "XHTTP Reality" not in visible
