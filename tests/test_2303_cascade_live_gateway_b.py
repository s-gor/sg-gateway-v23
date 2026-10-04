from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.cascade import peer_state


def _document() -> dict:
    return {
        "gateway_a": "sg-gateway-fr",
        "gateway_a_address": "198.51.100.20",
        "selected_channels": ["tuic", "reality_tcp", "naiveproxy", "anytls"],
        "priority": ["tuic", "reality_tcp", "naiveproxy", "anytls"],
        "active_channel": "tuic",
        "ready_channels": ["tuic", "reality_tcp", "naiveproxy", "anytls"],
        "enabled": True,
        "reported_at": datetime.now(timezone.utc).isoformat(),
    }


def test_gateway_b_live_state_uses_observed_gateway_a_ip(tmp_path, monkeypatch):
    token_path = tmp_path / "peer-token"
    state_path = tmp_path / "peer-state.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_PEER_TOKEN_PATH", str(token_path))
    monkeypatch.setenv("SG_GATEWAY_CASCADE_PEER_STATE_PATH", str(state_path))

    token = peer_state.ensure_peer_token()
    accepted = peer_state.accept_peer_state(
        _document(),
        token,
        remote_address="203.0.113.77",
    )

    assert accepted["gateway_a_address"] == "203.0.113.77"
    live = peer_state.peer_state_overview(live_ttl_seconds=60)
    assert live["connected"] is True
    assert live["state_received"] is True
    assert live["gateway_a_address"] == "203.0.113.77"
    assert live["active_channel"] == "tuic"
    assert live["active_title"] == "TUIC"
    assert live["age_seconds"] is not None
    assert live["age_seconds"] <= 5


def test_gateway_b_live_state_goes_offline_when_heartbeat_is_stale(tmp_path, monkeypatch):
    token_path = tmp_path / "peer-token"
    state_path = tmp_path / "peer-state.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_PEER_TOKEN_PATH", str(token_path))
    monkeypatch.setenv("SG_GATEWAY_CASCADE_PEER_STATE_PATH", str(state_path))

    token = peer_state.ensure_peer_token()
    peer_state.accept_peer_state(_document(), token, remote_address="203.0.113.77")

    stored = json.loads(state_path.read_text(encoding="utf-8"))
    stored["received_at"] = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    state_path.write_text(json.dumps(stored), encoding="utf-8")

    live = peer_state.peer_state_overview(live_ttl_seconds=20)
    assert live["state_received"] is True
    assert live["connected"] is False
    assert live["gateway_a_address"] == "203.0.113.77"
    assert live["active_channel"] == "tuic"
    assert live["age_seconds"] >= 299


def test_live_gateway_b_ui_contract():
    template = open("app/web/templates/cascade.html", encoding="utf-8").read()
    css = open("app/web/static/sg-ui-cascade-v23-02.css", encoding="utf-8").read()
    sidecar = open("app/cascade/sidecar.py", encoding="utf-8").read()
    heartbeat = open("app/cascade/peer_heartbeat.py", encoding="utf-8").read()
    main = open("app/main.py", encoding="utf-8").read()
    javascript = open("app/web/static/sg-cascade-v23-02.js", encoding="utf-8").read()

    assert "Gateway A · {{ 'подключён'" in template
    assert "<b>IP A</b>" in template
    assert "<b>Активный канал</b>" in template
    assert "АКТИВЕН" in template
    assert "cs-story-channel.is-active" in css
    assert 'data-cascade-live-channel="awg31"]{--cs-active-accent:#38d6a3}' in css
    assert 'data-cascade-live-channel="hysteria2"]{--cs-active-accent:#f472b6}' in css
    assert 'data-cascade-live-channel="tuic"]{--cs-active-accent:#fb923c}' in css
    assert "var(--cs-active-accent,var(--sg-green))" in css
    assert "_start_peer_heartbeat()" in sidecar
    assert "app.cascade.peer_heartbeat" in sidecar
    assert "HEARTBEAT_INTERVAL_SECONDS = 5.0" in heartbeat
    assert 'request.headers.get("X-Real-IP")' in main
    assert 'request.headers.get("X-Forwarded-For")' in main
    assert '@app.get("/cascade/peer-live")' in main
    assert 'fetch("/cascade/peer-live"' in javascript
    assert 'window.setInterval(refresh, 5000)' in javascript


def test_peer_control_https_uses_certificate_domain(monkeypatch):
    class Config:
        public_address = "34.59.130.35"
        host = "0.0.0.0"
        public_port = 63443

    monkeypatch.setattr(peer_state, "load_config", lambda: Config())
    monkeypatch.setattr(
        __import__("app.security.tls", fromlist=["overview"]),
        "overview",
        lambda: {"https_ready": True, "domain": "dc1.casacam.net"},
    )
    monkeypatch.setattr(peer_state, "ensure_peer_token", lambda: "token")

    descriptor = peer_state.peer_control_descriptor()

    assert descriptor["url"] == "https://dc1.casacam.net:63443/cascade/peer-state"
    assert "34.59.130.35" not in descriptor["url"]
