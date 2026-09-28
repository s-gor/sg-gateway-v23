from __future__ import annotations

import json

from app.cascade import runtime as cascade_runtime
from app.routing import runtime as routing_runtime


def _valid_cascade_outbound() -> dict:
    return {
        "tag": "cascade-core",
        "protocol": "vless",
        "settings": {
            "vnext": [
                {
                    "address": "gateway-b.example",
                    "port": 443,
                    "users": [{"id": "11111111-1111-1111-1111-111111111111"}],
                }
            ]
        },
    }


def test_managed_cascade_rules_pause_fail_closed_and_restore(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    routing_state = tmp_path / "routing.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    monkeypatch.setenv("SG_GATEWAY_ROUTING_MANAGED_PATH", str(routing_state))

    managed = {
        "routing": {
            "domainStrategy": "IPIfNonMatch",
            "rules": [
                {"type": "field", "domain": ["domain:example.com"], "outboundTag": "cascade4"},
                {"type": "field", "domain": ["domain:example.org"], "outboundTag": "direct4"},
            ],
        }
    }
    routing_state.write_text(json.dumps(managed), encoding="utf-8")

    cascade_state.write_text(
        json.dumps(
            {
                "enabled": False,
                "outbound": _valid_cascade_outbound(),
                "families": {"ipv4": True, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )

    paused = routing_runtime.load_managed_fragment()
    paused_tags = [item["outboundTag"] for item in paused["routing"]["rules"]]
    assert paused_tags == ["block", "direct4"]

    persisted = json.loads(routing_state.read_text(encoding="utf-8"))
    assert persisted["routing"]["rules"][0]["outboundTag"] == "cascade4"

    cascade_state.write_text(
        json.dumps(
            {
                "enabled": True,
                "outbound": _valid_cascade_outbound(),
                "families": {"ipv4": True, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )

    restored = routing_runtime.load_managed_fragment()
    restored_tags = [item["outboundTag"] for item in restored["routing"]["rules"]]
    assert restored_tags == ["cascade4", "direct4"]


def test_disable_no_longer_refuses_active_cascade_routing(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    routing_state = tmp_path / "routing.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    monkeypatch.setenv("SG_GATEWAY_ROUTING_MANAGED_PATH", str(routing_state))

    cascade_state.write_text(
        json.dumps(
            {
                "enabled": True,
                "outbound": _valid_cascade_outbound(),
                "families": {"ipv4": True, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )
    routing_state.write_text(
        json.dumps(
            {
                "routing": {
                    "domainStrategy": "IPIfNonMatch",
                    "rules": [{"type": "field", "network": "tcp,udp", "outboundTag": "cascade4"}],
                }
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(cascade_runtime, "_service_action", lambda *args, **kwargs: None)
    monkeypatch.setattr(cascade_runtime, "_refresh_xray_runtime", lambda: None)
    monkeypatch.setattr(cascade_runtime, "_refresh_ingress_runtime", lambda: None)

    result = cascade_runtime.disable()
    assert result["enabled"] is False
    saved = json.loads(cascade_state.read_text(encoding="utf-8"))
    assert saved["enabled"] is False
