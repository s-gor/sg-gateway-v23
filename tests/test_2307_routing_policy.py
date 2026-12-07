from __future__ import annotations

import json
from app.routing import runtime, templates


def capabilities():
    return {"direct4": True, "direct6": False, "warp4": True, "warp6": False,
            "cascade4": True, "cascade6": False, "block": True, "cascade_enabled": True}


def test_russia_smart_policy_separates_geosite_geoip_before_default(monkeypatch):
    monkeypatch.setattr(templates, "_available_categories", lambda: (
        {"private", "ru"}, {"private", "category-ru"}))
    monkeypatch.setattr(templates, "routing_capabilities", capabilities)
    state = templates._smart_state_from_form({
        "preset": "custom", "russia_scope": "sites_ip",
        "russia_action": "direct4", "default_action": "cascade4",
        "local_action": "direct4", "blocked_action": "cascade4",
        "ads_action": "cascade4",
    })
    candidate = templates._smart_build(state)
    assert candidate["ready"], candidate
    policy = candidate["managed_fragment"]["routing"]
    assert policy["domainStrategy"] == "IPOnDemand"
    rules = policy["rules"]
    domain = {"type": "field", "outboundTag": "direct4", "domain": ["geosite:category-ru"]}
    ip = {"type": "field", "outboundTag": "direct4", "ip": ["geoip:ru"]}
    assert domain in rules and ip in rules
    assert rules[-1] == {"type": "field", "network": "tcp,udp", "outboundTag": "cascade4"}
    assert rules.index(domain) < rules.index(ip) < len(rules) - 1
    assert all(not (r.get("domain") and r.get("ip")) for r in rules)


def test_shared_routing_obeys_explicit_policy_and_keeps_inbound_rules(monkeypatch):
    monkeypatch.setattr(runtime, "routing_capabilities", capabilities)
    monkeypatch.setattr(runtime, "build_managed_outbounds", lambda _: [])
    monkeypatch.setattr("app.routing.warp.ensure_routing_supported", lambda _: None)
    rules = [
        {"type": "field", "domain": ["geosite:category-ru"], "outboundTag": "direct4"},
        {"type": "field", "inboundTag": [runtime.SHARED_ROUTING_INBOUND_TAG],
         "domain": ["full:blocked.example"], "outboundTag": "block"},
        {"type": "field", "ip": ["geoip:ru"], "outboundTag": "direct4"},
        {"type": "field", "network": "tcp,udp", "outboundTag": "cascade4"},
    ]
    fragment = {"routing": {"domainStrategy": "IPIfNonMatch", "rules": rules}}
    original = json.dumps(fragment)
    config = runtime.build_full_config(fragment, base_config={"inbounds": [], "outbounds": []})
    assert config["routing"]["rules"] == rules
    assert config["routing"]["domainStrategy"] == "IPOnDemand"
    assert json.dumps(fragment) == original
    assert config["inbounds"][-1]["tag"] == runtime.SHARED_ROUTING_INBOUND_TAG


def test_legacy_russia_pair_repaired_without_changing_custom_and(monkeypatch):
    monkeypatch.setattr(runtime, "routing_capabilities", capabilities)
    monkeypatch.setattr("app.routing.warp.ensure_routing_supported", lambda _: None)
    combined = {"type": "field", "outboundTag": "direct4",
                "domain": ["geosite:category-ru"], "ip": ["geoip:ru"]}
    custom_and = {"type": "field", "outboundTag": "block",
                  "domain": ["full:example.test"], "ip": ["192.0.2.0/24"]}
    policy = runtime.sanitize_managed_fragment({"routing": {
        "domainStrategy": "IPIfNonMatch", "rules": [combined, custom_and]
    }})["routing"]
    assert policy["rules"] == [
        {"type": "field", "outboundTag": "direct4", "domain": ["geosite:category-ru"]},
        {"type": "field", "outboundTag": "direct4", "ip": ["geoip:ru"]},
        custom_and,
    ]
    assert policy["domainStrategy"] == "IPOnDemand"


def test_explicit_direct_default_is_not_overridden_by_cascade(monkeypatch):
    monkeypatch.setattr(runtime, "routing_capabilities", capabilities)
    monkeypatch.setattr(runtime, "build_managed_outbounds", lambda _: [])
    monkeypatch.setattr("app.routing.warp.ensure_routing_supported", lambda _: None)
    rules = [{"type": "field", "network": "tcp,udp", "outboundTag": "direct4"}]
    config = runtime.build_full_config({"routing": {"rules": rules}}, base_config={"inbounds": [], "outbounds": []})
    assert config["routing"]["rules"] == rules
