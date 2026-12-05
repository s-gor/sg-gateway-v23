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


def test_remove_deletes_cascade_state_and_refreshes_runtime(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    cascade_state.write_text(
        json.dumps(
            {
                "enabled": False,
                "name": "Gateway B",
                "channels": {"reality_tcp": {"ready": True}},
                "last_test": {"checked_at": "2026-09-28T12:00:00+00:00"},
            }
        ),
        encoding="utf-8",
    )

    actions = []
    monkeypatch.setattr(cascade_runtime, "_service_action", lambda action, **kwargs: actions.append(action))
    monkeypatch.setattr(cascade_runtime, "_refresh_xray_runtime", lambda: actions.append("xray"))
    monkeypatch.setattr(cascade_runtime, "_refresh_ingress_runtime", lambda: actions.append("ingress"))

    result = cascade_runtime.remove()

    assert cascade_state.exists() is False
    assert result["configured"] is False
    assert actions == ["stop", "xray", "ingress"]


def test_remove_restores_state_if_runtime_refresh_fails(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    original = {
        "enabled": False,
        "name": "Gateway B",
        "channels": {"reality_tcp": {"ready": True}},
    }
    cascade_state.write_text(json.dumps(original), encoding="utf-8")

    monkeypatch.setattr(cascade_runtime, "_service_action", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        cascade_runtime,
        "_refresh_xray_runtime",
        lambda: (_ for _ in ()).throw(cascade_runtime.CascadeError("synthetic refresh failure")),
    )
    monkeypatch.setattr(cascade_runtime, "_refresh_ingress_runtime", lambda: None)

    try:
        cascade_runtime.remove()
        assert False, "remove() must fail when runtime refresh fails"
    except cascade_runtime.CascadeError as exc:
        assert "synthetic refresh failure" in str(exc)

    restored = json.loads(cascade_state.read_text(encoding="utf-8"))
    assert restored == original


def test_cascade_role_is_persisted_before_configuration(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))

    result = cascade_runtime.set_role("exit")
    saved = json.loads(cascade_state.read_text(encoding="utf-8"))

    assert saved["role"] == "exit"
    assert result["role"] == "exit"
    assert result["configured"] is False

    cleared = cascade_runtime.clear_role()
    assert cascade_state.exists() is False
    assert cleared["role"] == ""


def test_existing_config_infers_gateway_a_role(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    cascade_state.write_text(
        json.dumps(
            {
                "enabled": False,
                "outbound": _valid_cascade_outbound(),
                "families": {"ipv4": False, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )

    assert cascade_runtime.overview()["role"] == "client"


def test_enabled_cascade_with_unready_ipv4_is_paused_not_rejected(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    routing_state = tmp_path / "routing.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    monkeypatch.setenv("SG_GATEWAY_ROUTING_MANAGED_PATH", str(routing_state))

    cascade_state.write_text(
        json.dumps(
            {
                "enabled": True,
                "outbound": _valid_cascade_outbound(),
                "families": {"ipv4": False, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )
    managed = {
        "routing": {
            "domainStrategy": "IPIfNonMatch",
            "rules": [
                {"type": "field", "network": "tcp,udp", "outboundTag": "cascade4"},
            ],
        }
    }
    routing_state.write_text(json.dumps(managed), encoding="utf-8")

    runtime = routing_runtime.load_managed_fragment()
    assert runtime["routing"]["rules"][0]["outboundTag"] == "block"

    persisted = json.loads(routing_state.read_text(encoding="utf-8"))
    assert persisted["routing"]["rules"][0]["outboundTag"] == "cascade4"


def test_direct_fragment_build_pauses_unready_cascade_without_validation_error(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
    cascade_state.write_text(
        json.dumps(
            {
                "enabled": True,
                "outbound": _valid_cascade_outbound(),
                "families": {"ipv4": False, "ipv6": False},
            }
        ),
        encoding="utf-8",
    )
    fragment = {
        "routing": {
            "domainStrategy": "IPIfNonMatch",
            "rules": [
                {"type": "field", "network": "tcp,udp", "outboundTag": "cascade4"},
            ],
        }
    }

    sanitized = routing_runtime.sanitize_managed_fragment(fragment)
    assert sanitized["routing"]["rules"][0]["outboundTag"] == "cascade4"

    config = routing_runtime.build_full_config(
        fragment,
        base_config={"inbounds": [], "outbounds": []},
    )
    assert config["routing"]["rules"][0]["outboundTag"] == "block"
    assert all(item.get("tag") != "cascade4" for item in config["outbounds"])


def test_cascade_family_pause_is_independent(tmp_path, monkeypatch):
    cascade_state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(cascade_state))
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
    fragment = routing_runtime.sanitize_managed_fragment(
        {
            "routing": {
                "domainStrategy": "IPIfNonMatch",
                "rules": [
                    {"type": "field", "domain": ["domain:v4.example"], "outboundTag": "cascade4"},
                    {"type": "field", "domain": ["domain:v6.example"], "outboundTag": "cascade6"},
                ],
            }
        }
    )

    runtime = routing_runtime.pause_unavailable_cascade_rules(fragment)
    assert [item["outboundTag"] for item in runtime["routing"]["rules"]] == [
        "cascade4",
        "block",
    ]


def test_cascade_activation_failure_logs_phase_without_secret(tmp_path, monkeypatch, caplog):
    import pytest
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    original = {
        "enabled": False,
        "outbound": _valid_cascade_outbound(),
        "families": {"ipv4": True, "ipv6": False},
    }
    state.write_text(json.dumps(original), encoding="utf-8")
    monkeypatch.setattr(cascade_runtime, "_refresh_xray_runtime", lambda: None)
    def fail():
        raise cascade_runtime.CascadeError("synthetic-secret-marker")
    monkeypatch.setattr(cascade_runtime, "_refresh_ingress_runtime", fail)
    with pytest.raises(cascade_runtime.CascadeError):
        cascade_runtime.enable()
    assert json.loads(state.read_text(encoding="utf-8")) == original
    assert "Cascade activation failed at ingress-refresh" in caplog.text
    assert "synthetic-secret-marker" not in caplog.text
