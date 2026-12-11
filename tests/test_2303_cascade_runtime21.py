from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from app.cascade import adapters, channel_test, runtime
from app.routing import runtime as routing_runtime

_spec = importlib.util.spec_from_file_location(
    "runtime21_naiveproxy",
    Path("hostd/sg_hostd/naiveproxy_runtime.py"),
)
assert _spec is not None and _spec.loader is not None
naiveproxy_runtime = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(naiveproxy_runtime)


def test_anytls_outbound_has_no_removed_client_metadata():
    outbound = channel_test.singbox_outbound(
        {
            "id": "anytls",
            "payload": "anytls://secret@example.com:443?sni=example.com&alpn=sg-anytls",
        }
    )
    assert outbound["type"] == "anytls"
    assert outbound["password"] == "secret"
    assert "client_metadata" not in outbound


def test_hysteria2_gecko_uses_xray_finalmask():
    outbound = adapters.xray_outbound(
        {
            "id": "hysteria2",
            "payload": (
                "hysteria2://auth@example.com:443/"
                "?sni=example.com&insecure=0&obfs=gecko&obfs-password=secret123456789"
            ),
        }
    )
    stream = outbound["streamSettings"]
    assert "udpmasks" not in stream["hysteriaSettings"]
    assert stream["finalmask"] == {
        "udp": [
            {
                "type": "salamander",
                "settings": {
                    "password": "secret123456789",
                    "packetSize": "512-1200",
                },
            }
        ]
    }


def test_refresh_from_bundle_keeps_ready_active_channel(tmp_path, monkeypatch):
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    state.write_text(
        json.dumps(
            {
                "format": "sg-cascade-state-v2",
                "role": "client",
                "enabled": True,
                "selected_channels": ["reality_tcp", "anytls", "tuic", "naiveproxy"],
                "priority": ["reality_tcp", "anytls", "tuic", "naiveproxy"],
                "active_channel": "reality_tcp",
                "channels": {
                    channel_id: {
                        "id": channel_id,
                        "title": channel_id,
                        "kind": "test",
                        "engine": "test",
                        "payload": f"{channel_id}://same",
                        "status": "ready",
                        "ready": True,
                        "routable": True,
                        "last_test": {"ok": True},
                    }
                    for channel_id in ("reality_tcp", "anytls", "tuic", "naiveproxy")
                },
                "families": {"ipv4": True, "ipv6": False},
                "requested_families": {"ipv4": True, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )
    parsed = {
        "channels": [
            {"id": channel_id, "payload": f"{channel_id}://same"}
            for channel_id in ("reality_tcp", "anytls", "tuic", "naiveproxy")
        ],
        "selected_channels": ["reality_tcp", "anytls", "tuic", "naiveproxy"],
        "created_at": "2026-10-04T00:00:00Z",
        "complete": True,
        "exit_name": "Gateway B",
        "exit_address": "203.0.113.10",
        "exit_country_code": "FR",
        "peer_control": {},
    }
    monkeypatch.setattr(runtime, "validate_bundle", lambda _document: parsed)

    result = runtime.refresh_from_bundle({})

    assert result["active_channel"] == "reality_tcp"
    assert result["ready_count"] == 4


def test_shared_non_xray_ingress_is_forced_to_cascade4(monkeypatch):
    monkeypatch.setattr(
        routing_runtime,
        "routing_capabilities",
        lambda: {
            "cascade4": True,
            "cascade6": False,
            "cascade_enabled": True,
        },
    )
    monkeypatch.setattr(routing_runtime, "build_managed_outbounds", lambda _source: [])

    config = routing_runtime.build_full_config(
        routing_fragment={"routing": {"domainStrategy": "AsIs", "rules": []}},
        base_config={"log": {}, "inbounds": [], "outbounds": []},
    )

    assert config["routing"]["rules"][0] == {
        "type": "field",
        "inboundTag": [routing_runtime.SHARED_ROUTING_INBOUND_TAG],
        "outboundTag": "cascade4",
    }


def test_naiveproxy_render_uses_shared_routing_with_or_without_cascade(tmp_path, monkeypatch):
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    settings = 
{
        "port": 10447,
        "domain": "example.com",
        "certificate_path": "/tmp/fullchain.pem",
        "private_key_path": "/tmp/privkey.pem",
    }
    users = [{"username": "user", "password": "password123456789"}]
    expected = f"upstream socks5://127.0.0.1:{routing_runtime.SHARED_ROUTING_SOCKS_PORT}"
    for enabled in (False, True):
        state.write_text(json.dumps({
            "enabled": enabled, "active_channel": "reality_tcp",
            "channels": {"reality_tcp": {"ready": True}},
        }), encoding="utf-8")
        body = naiveproxy_runtime._render(settings, users)
        assert [line.strip() for line in body.splitlines() if line.strip().startswith("upstream ")] == [expected]
        assert "10490" not in body
        assert "basic_auth user password123456789" in body
        assert "probe_resistance" in body


def test_singbox_sidecar_loads_cronet_library_path():
    body = open("app/cascade/sidecar.py", encoding="utf-8").read()
    assert 'Path("/usr/local/lib/sing-box")' in body
    assert 'environment["LD_LIBRARY_PATH"]' in body
    assert "os.execve" in body


def test_2307_cascade_reality_preserves_new_verification_fields():
    from urllib.parse import urlencode

    uri = "vless://11111111-1111-4111-8111-111111111111@example.com:443?" + urlencode({
        "type": "xhttp", "security": "reality", "fp": "hellochrome_155",
        "sni": "example.com", "password": "test-key", "sid": "0123456789abcdef",
        "pqv": "test-verify-key", "mode": "stream-one", "path": "/xhttp",
        "extra": '{"mode":"packet-up","path":"/wrong","xmux":{"maxConnections":3},"h2Params":{}}',
    })
    stream = adapters.xray_outbound({"id": "xhttp_reality", "payload": uri})["streamSettings"]
    assert stream["realitySettings"]["fingerprint"] == "hellochrome_155"
    assert stream["realitySettings"]["publicKey"] == "test-key"
    assert stream["realitySettings"]["mldsa65Verify"] == "test-verify-key"
    assert stream["xhttpSettings"]["path"] == "/xhttp"
    assert stream["xhttpSettings"]["mode"] == "stream-one"
    assert stream["xhttpSettings"]["xmux"] == {"maxConnections": 3}
    assert stream["xhttpSettings"]["h2Params"] == {}


def test_2307_cascade_tls_preserves_verification_and_ech():
    from urllib.parse import urlencode

    pin = "ab" * 32
    uri = "vless://11111111-1111-4111-8111-111111111111@example.com:443?" + urlencode({
        "type": "xhttp", "security": "tls", "fp": "chrome",
        "ech": "test-ech", "pcs": pin, "vcn": "example.com,example.org",
        "alpn": "h2,http/1.1", "fm": '{"tcp":[]}',
    })
    stream = adapters.xray_outbound({"id": "xhttp_tls", "payload": uri})["streamSettings"]
    tls = stream["tlsSettings"]
    assert tls["serverName"] == "example.com"
    assert tls["echConfigList"] == "test-ech"
    assert tls["pinnedPeerCertSha256"] == pin
    assert tls["verifyPeerCertByName"] == "example.com,example.org"
    assert tls["alpn"] == ["h2", "http/1.1"]
    assert "allowInsecure" not in tls
    assert stream["finalmask"] == {"tcp": []}


def test_2307_disabled_sidecar_exits_cleanly(tmp_path, monkeypatch):
    from app.cascade import sidecar
    state = tmp_path / "cascade.json"
    state.write_text('{"enabled": false}', encoding="utf-8")
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    assert sidecar.main() == 0


def test_2307_malformed_sidecar_state_still_fails(tmp_path, monkeypatch):
    from app.cascade import sidecar
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    for value in ("invalid json", "[]", '{"enabled": true}'):
        state.write_text(value, encoding="utf-8")
        assert sidecar.main() == 1
