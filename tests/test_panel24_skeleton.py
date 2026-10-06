from pathlib import Path

from flask import Flask

import app.panel24.blueprint as panel_blueprint
from app.panel24 import create_panel24_blueprint


def test_panel24_blueprint_renders_all_primary_screens(monkeypatch):
    monkeypatch.setattr(panel_blueprint, "build_system_view", lambda: {
        "health_state":"ok","version":"23.04","clients":0,"backups":0,
        "resources":{"cpu":{"percent":0,"load":"0 / 0 / 0","cores":1},
        "memory":{"percent":0,"used":"0","available":"0","total":"0"},
        "disk":{"percent":0,"used":"0","free":"0","total":"0","path":"/"}},"health":[]
    })
    monkeypatch.setattr(panel_blueprint, "build_connections_view", lambda: {
        "active_count":0,"warning_count":0,"off_count":0,"reserved_count":1,"https_ready":False,"domain":"Не настроен","protocols":[]
    })
    monkeypatch.setattr(panel_blueprint, "build_clients_view", lambda: {"total":0,"enabled":0,"devices":0,"rows":[]})
    monkeypatch.setattr(panel_blueprint, "build_client_detail_view", lambda client_id: {
        "id":client_id,"name":"Test","enabled":True,"expires_at":"Без срока","created_at":"now",
        "device_count":1,"active_devices":1,"devices":[]
    })
    monkeypatch.setattr(panel_blueprint, "build_outbounds_view", lambda: {
        "items":[],"warp":{"state":"off","status_label":"Не установлен","version":"—","ipv4":False,"ipv6":False,"updated_at":"—","last_test":"—","enabled":False}
    })
    monkeypatch.setattr(panel_blueprint, "build_routing_view", lambda: {
        "engine_connected":True,"engine_message":"ok","geoip_count":0,"geosite_count":0,
        "active_title":"Не применён","candidate_title":"Нет","warp_ipv4":False,"warp_ipv6":False,
        "geofiles_source":"—","templates":[]
    })
    monkeypatch.setattr(panel_blueprint, "build_cascade_view", lambda: {
        "role":"","enabled":False,"ready_count":0,"required_count":0,"active":"","mode":"auto",
        "peer_name":"Gateway B","peer_address":"—","peer_country":"UNKNOWN","ipv4_ready":False,
        "ipv6_ready":False,"last_test":"—","channels":[]
    })
    monkeypatch.setattr(panel_blueprint, "build_security_view", lambda: {
        "panel":{"host":"127.0.0.1","port":63443,"environment":"test","password_default":False},
        "tls":{"ready":False,"domain":"—","public_url":"—","nginx_active":True,"certbot_timer":False,
        "issuer":"—","expires":"—","days_left":None,"last_message":"—"}
    })
    monkeypatch.setattr(panel_blueprint, "build_maintenance_view", lambda: {
        "version":"23.04","backup_count":0,"backup_total":"0 B","backups":[],"operations":[]
    })
    monkeypatch.setattr(panel_blueprint, "build_help_view", lambda: {"topics":[]})
    monkeypatch.setattr(panel_blueprint, "build_help_topic_view", lambda slug: {
        "slug":slug,"title":"Topic","summary":"Summary","body":["Body"]
    })

    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(create_panel24_blueprint())

    expected = ("system","connections","clients","outbounds","routing","cascade","security","maintenance","help")
    with app.test_client() as client:
        assert client.get("/panel24").status_code == 200
        for page in expected:
            response = client.get(f"/panel24/{page}")
            assert response.status_code == 200
            body = response.get_data(as_text=True)
            assert "<pre" not in body
            assert "\\u04" not in body
        assert client.get("/panel24/clients/1").status_code == 200
        assert client.get("/panel24/help/system").status_code == 200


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


def test_primary_templates_keep_xhttp_reality_and_sgnet_reserve_but_not_reality_tcp():
    root = Path(__file__).resolve().parents[1] / "app" / "panel24" / "templates"
    visible = "\n".join(path.read_text(encoding="utf-8") for path in root.glob("*.html") if path.name != "page.html")
    assert "Reality TCP" not in visible
    assert "XHTTP Reality" in visible
    connections_py = (root.parent / "connections.py").read_text(encoding="utf-8")
    cascade_py = (root.parent / "cascade.py").read_text(encoding="utf-8")
    assert '"SG-Net"' in connections_py
    assert '"SG-Net"' in cascade_py
    assert '"xhttp_reality"' in connections_py
    assert '"naiveproxy"' in connections_py
    assert '"sgnet"' in connections_py
    assert '"reality_tcp"' not in connections_py


def test_primary_templates_are_populated():
    root = Path(__file__).resolve().parents[1] / "app" / "panel24" / "templates"
    required = {
        "connections.html":"protocol-meta",
        "clients.html":"client_detail",
        "outbounds.html":"warp-panel",
        "routing.html":"routing-template-grid",
        "cascade.html":"cascade-peer-grid",
        "security.html":"Certbot timer",
        "maintenance.html":"maintenance-two-col",
        "help.html":"help_topic",
    }
    for name, marker in required.items():
        text = (root / name).read_text(encoding="utf-8")
        assert marker in text, (name, marker)
