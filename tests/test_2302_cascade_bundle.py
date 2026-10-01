from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.cascade import bundle as cascade_bundle
from app.cascade import runtime
from app.cascade.adapters import xray_outbound
from app.cascade.bundle import BUNDLE_FORMAT, CHANNEL_SPECS, validate_bundle


def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    monkeypatch.setenv("SG_GATEWAY_CASCADE_SERVICE_SELECTION_PATH", str(tmp_path / "cascade-service-channels.json"))
    monkeypatch.setenv("SG_GATEWAY_XRAY_CONFIG", str(tmp_path / "xray.json"))
    monkeypatch.setenv("SG_GATEWAY_ROUTING_MANAGED_PATH", str(tmp_path / "routing.json"))
    return state


def _bundle() -> dict:
    payloads = {
        "reality_tcp": "vless://11111111-2222-3333-4444-555555555555@gw.example:443?type=tcp&security=reality&flow=xtls-rprx-vision&sni=www.bing.com&fp=chrome&pbk=pk&sid=abcd#Reality",
        "xhttp_reality": "vless://11111111-2222-3333-4444-555555555555@gw.example:443?type=xhttp&security=reality&sni=www.bing.com&fp=chrome&pbk=pk&sid=abcd&path=%2Fsg&mode=stream-one&encryption=mlkem768x25519plus.native.0rtt#XHTTP",
        "awg31": "awg31://import/v1/test-payload",
        "mieru": "mierus://user:pass@gw.example?profile=default&port=443&protocol=TCP&multiplexing=MULTIPLEXING_LOW&handshake-mode=HANDSHAKE_STANDARD#Mieru",
        "xhttp_tls": "vless://11111111-2222-3333-4444-555555555555@gw.example:443?type=xhttp&security=tls&sni=gw.example&fp=chrome&path=%2Fsg-xhttp-tls&mode=auto&encryption=mlkem768x25519plus.native.0rtt#XHTTP-TLS",
        "hysteria2": "hysteria2://secret@gw.example:443?sni=gw.example#Hysteria2",
        "anytls": "anytls://secret@gw.example:443?sni=gw.example&alpn=h2#AnyTLS",
        "tuic": "tuic://11111111-2222-3333-4444-555555555555:secret@gw.example:443?sni=gw.example&congestion_control=bbr&udp_relay_mode=native#TUIC",
        "naiveproxy": "naive+https://user:secret@gw.example:443#NaiveProxy",
        "sgnet": "sg-net://reserved",
    }
    return {
        "format": BUNDLE_FORMAT,
        "created_at": "2026-09-25T08:00:00+00:00",
        "channels": [
            {
                "id": channel_id,
                "title": title,
                "kind": kind,
                "engine": engine,
                "payload": payloads[channel_id],
            }
            for channel_id, title, kind, engine in CHANNEL_SPECS
        ],
    }


def _mark_all_ready(path: Path) -> None:
    state = json.loads(path.read_text(encoding="utf-8"))
    for channel in state["channels"].values():
        channel["ready"] = True
        channel["status"] = "ready"
        channel["last_test"] = {
            "ok": True,
            "ipv4": {"ok": True, "ip": "203.0.113.77"},
            "ipv6": {"ok": False, "ip": ""},
        }
    state["families"] = {"ipv4": True, "ipv6": False}
    state["last_test"] = {
        "ok": True,
        "ready_count": 4,
        "required_count": 4,
        "checked_at": "2026-09-25T08:01:00+00:00",
    }
    path.write_text(json.dumps(state), encoding="utf-8")


def test_bundle_accepts_any_supported_channel_and_marks_completeness():
    checked = validate_bundle(_bundle())
    assert checked["complete"] is True
    assert len(checked["present"]) == 10
    assert checked["selected_channels"] == ["reality_tcp", "xhttp_reality", "awg31", "mieru"]
    assert len(checked["channels"]) == 10

    partial = _bundle()
    partial["channels"] = [
        item for item in partial["channels"] if item["id"] == "awg31"
    ]
    checked = validate_bundle(partial)
    assert checked["complete"] is False
    assert checked["present"] == ["awg31"]
    assert len(checked["missing"]) == 9

    empty = _bundle()
    empty["channels"] = []
    with pytest.raises(cascade_bundle.CascadeBundleError, match="ни одного"):
        validate_bundle(empty)


def test_service_client_requests_exactly_four_cascade_channels(monkeypatch):
    captured = {}

    monkeypatch.setattr(cascade_bundle, "list_clients", lambda: [])

    def create(name, access):
        captured["name"] = name
        captured["access"] = access
        return 41

    monkeypatch.setattr(cascade_bundle, "create_client", create)
    monkeypatch.setattr(
        cascade_bundle,
        "get_client",
        lambda client_id: SimpleNamespace(
            id=client_id,
            name=cascade_bundle.SERVICE_CLIENT_NAME,
            expires_at=None,
        ),
    )

    client = cascade_bundle._service_client()
    assert client.id == 41
    assert captured["name"] == cascade_bundle.SERVICE_CLIENT_NAME
    assert captured["access"].split(",") == [
        "xray_reality_tcp",
        "xray_xhttp_reality",
        "amneziawg31",
        "mihomo",
    ]


def test_import_scopes_runtime_to_four_selected_channel_states(monkeypatch, tmp_path):
    state = _env(monkeypatch, tmp_path)
    result = runtime.import_bundle(_bundle(), name="Exit Amsterdam")
    assert state.is_file()
    assert result["configured"] is True
    assert result["ready_count"] == 0
    assert result["required_count"] == 4
    assert len(result["channels"]) == 4
    assert result["selected_channels"] == ["reality_tcp", "xhttp_reality", "awg31", "mieru"]
    assert {item["status"] for item in result["channels"]} == {"unchecked"}


def test_enable_accepts_one_verified_channel(monkeypatch, tmp_path):
    state = _env(monkeypatch, tmp_path)
    partial = _bundle()
    partial["channels"] = [
        item for item in partial["channels"] if item["id"] == "awg31"
    ]
    runtime.import_bundle(partial)
    raw = json.loads(state.read_text())
    raw["channels"]["awg31"]["ready"] = True
    raw["channels"]["awg31"]["status"] = "ready"
    raw["families"] = {"ipv4": True, "ipv6": False}
    state.write_text(json.dumps(raw))

    monkeypatch.setattr(runtime, "_service_action", lambda *args, **kwargs: None)
    monkeypatch.setattr(runtime, "_refresh_xray_runtime", lambda: None)
    monkeypatch.setattr(runtime, "_refresh_ingress_runtime", lambda: None)

    result = runtime.enable()
    assert result["enabled"] is True
    assert result["ready_count"] == 1
    assert result["active_channel"] == "awg31"


def test_auto_and_manual_select_real_channel(monkeypatch, tmp_path):
    state = _env(monkeypatch, tmp_path)
    monkeypatch.setattr(runtime, "_service_action", lambda *args, **kwargs: None)
    monkeypatch.setattr(runtime, "_refresh_xray_runtime", lambda: None)
    monkeypatch.setattr(runtime, "_refresh_ingress_runtime", lambda: None)
    runtime.import_bundle(_bundle())
    _mark_all_ready(state)

    enabled = runtime.enable()
    assert enabled["enabled"] is True
    assert enabled["active_channel"] == "reality_tcp"
    core = runtime.outbound()
    assert core["protocol"] == "socks"
    assert core["settings"]["servers"][0] == {"address": "127.0.0.1", "port": 10490}

    manual = runtime.set_mode("manual", manual_channel="mieru")
    assert manual["active_channel"] == "mieru"
    assert runtime.outbound()["settings"]["servers"][0]["address"] == "127.0.0.1"

    awg = runtime.set_mode("manual", manual_channel="awg31")
    assert awg["active_channel"] == "awg31"
    assert runtime.outbound()["settings"]["servers"][0] == {"address": "169.254.231.2", "port": 10490}


def test_priority_reorders_auto_selection(monkeypatch, tmp_path):
    state = _env(monkeypatch, tmp_path)
    monkeypatch.setattr(runtime, "_service_action", lambda *args, **kwargs: None)
    monkeypatch.setattr(runtime, "_refresh_xray_runtime", lambda: None)
    monkeypatch.setattr(runtime, "_refresh_ingress_runtime", lambda: None)
    runtime.import_bundle(_bundle())
    _mark_all_ready(state)
    runtime.set_mode("priority", priority=["awg31", "mieru", "xhttp_reality"])
    result = runtime.enable()
    assert result["active_channel"] == "awg31"


def test_xray_adapter_preserves_reality_and_xhttp_contracts():
    checked = validate_bundle(_bundle())
    by_id = {item["id"]: item for item in checked["channels"]}

    reality = xray_outbound(by_id["reality_tcp"])
    assert reality["protocol"] == "vless"
    assert reality["streamSettings"]["security"] == "reality"
    assert reality["streamSettings"]["realitySettings"]["publicKey"] == "pk"

    xhttp = xray_outbound(by_id["xhttp_reality"])
    assert xhttp["streamSettings"]["network"] == "xhttp"
    assert xhttp["streamSettings"]["xhttpSettings"]["path"] == "/sg"
    assert xhttp["streamSettings"]["xhttpSettings"]["mode"] == "stream-one"


def test_gateway_b_exposes_available_channels_and_does_not_own_four_channel_choice(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr(cascade_bundle, "_https_ready", lambda: True)
    selected = cascade_bundle.set_service_channels(
        ["anytls", "tuic", "naiveproxy", "xhttp_tls"]
    )
    assert selected == ("anytls", "tuic", "naiveproxy", "xhttp_tls")
    assert cascade_bundle.service_channel_ids() == selected
    active_specs = cascade_bundle.BASE_CHANNEL_SPECS + cascade_bundle.HTTPS_CHANNEL_SPECS
    assert [item[0] for item in cascade_bundle._active_channel_specs()] == [
        item[0] for item in active_specs
    ]
    assert cascade_bundle._service_access().split(",") == [
        cascade_bundle.ACCESS_TOKEN_BY_CHANNEL_ID[item[0]]
        for item in active_specs
    ]

    with pytest.raises(cascade_bundle.CascadeBundleError, match="ровно 4 разных"):
        cascade_bundle.set_service_channels(["anytls", "anytls", "tuic", "mieru"])
