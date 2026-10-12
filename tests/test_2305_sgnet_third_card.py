"""SG-Net third Connections card: real service state and equal responsive columns."""
from pathlib import Path
from types import SimpleNamespace

from app import sgnet_status


ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "app/web/static/sg-ui-connections-v22-08.css"
TPL = ROOT / "app/web/templates"


def test_connections_cards_are_ordered_awg_naive_sgnet():
    source = (TPL / "connections.html").read_text(encoding="utf-8")
    awg = source.index('{% include "_awg31_panel.html" %}')
    naive = source.index('{% include "_naiveproxy_panel.html" %}')
    sgnet = source.index('{% include "_sgnet_panel.html" %}')
    assert awg < naive < sgnet
    assert source.count('include "_sgnet_panel.html"') == 1


def test_three_equal_columns_and_narrow_screen_fallback():
    css = CSS.read_text(encoding="utf-8")
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in css
    assert "@media (max-width: 900px)" in css
    assert "#sg-naiveproxy-settings .naiveproxy-endpoint-row" in css


def test_sgnet_card_has_real_status_and_working_refresh():
    panel = (TPL / "_sgnet_panel.html").read_text(encoding="utf-8")
    assert "SG-Net" in panel
    assert "sg-net/1" in panel
    assert "data-sgnet-state" in panel
    assert "fetch('/api/sgnet/status'" in panel
    assert "button?.addEventListener('click', refresh)" in panel
    assert "secret_base64" not in panel


def test_sgnet_service_ready_requires_service_and_listener(monkeypatch):
    monkeypatch.setattr(sgnet_status, "run_hostd_command", lambda *a, **k: SimpleNamespace(
        status="ok", payload={"ready": True, "service_active": True,
                              "port_listening": True, "needs_recovery": False,
                              "config_valid": True}))
    result = sgnet_status.sgnet_status()
    assert result["status"] == "ok"
    assert result["service_active"] is True
    assert result["port_listening"] is True


def test_sgnet_does_not_fake_active_status_when_port_down(monkeypatch):
    monkeypatch.setattr(sgnet_status, "run_hostd_command", lambda *a, **k: SimpleNamespace(
        status="ok", payload={"ready": False, "service_active": True,
                              "port_listening": False, "needs_recovery": False,
                              "config_valid": True}))
    result = sgnet_status.sgnet_status()
    assert result["status"] == "unavailable"
    assert result["service_active"] is True
    assert result["port_listening"] is False


def test_sgnet_status_api_is_read_only_and_protected_by_normal_panel_auth():
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    production = (ROOT / "app/production.py").read_text(encoding="utf-8")
    assert '@app.get("/api/sgnet/status")' in production
    assert "sgnet_status()" in production
    assert "should_skip_auth(request.endpoint)" in main
    assert "is_authenticated()" in main


def test_run09_health_probe_checks_internal_http_backend_and_panel_identity():
    # 63443 is TLS-only. RUN09 must probe Waitress's HTTP listener instead.
    source = (ROOT / "deploy/sgnet-panel-patch.sh").read_text(encoding="utf-8")
    assert "http://127.0.0.1:18080/health" in source
    assert "http://127.0.0.1:63443/health" not in source
    assert 'x.get("service")=="sg-gateway-panel"' in source
    assert 'x.get("status")=="ok"' in source
