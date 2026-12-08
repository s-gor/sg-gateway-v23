"""Candidate18: reserved exit identity, policy isolation and engine render."""
import copy
import json
import sqlite3

from app.cascade import exit_routing
from app.routing import runtime


def test_exit_identity_read_only_and_unambiguous(monkeypatch, tmp_path):
    from app.cascade import runtime as cascade
    from app import db
    path = tmp_path / "test.sqlite"
    monkeypatch.setattr(db, "get_database_path", lambda: path)
    monkeypatch.setattr(cascade, "_read_state", lambda: {"role": "exit"})
    assert exit_routing.exit_service_device_id() is None
    assert not path.exists()
    with sqlite3.connect(path) as con:
        con.executescript("""
        CREATE TABLE clients(id INTEGER, name TEXT, enabled INTEGER, expires_at TEXT);
        CREATE TABLE devices(id INTEGER, client_id INTEGER, enabled INTEGER, is_primary INTEGER, expires_at TEXT);
        INSERT INTO clients VALUES(1,'SG Cascade Service',1,NULL),(2,'ordinary',1,NULL);
        INSERT INTO devices VALUES(7,1,1,1,NULL),(8,2,1,1,NULL);
        """)
    from app.cascade.bundle import SERVICE_CLIENT_NAME
    with sqlite3.connect(path) as con:
        con.execute("UPDATE clients SET name=? WHERE id=1", (SERVICE_CLIENT_NAME,))
    before = path.read_bytes()
    assert exit_routing.exit_service_device_id() == 7
    assert path.read_bytes() == before
    monkeypatch.setattr(cascade, "_read_state", lambda: {"role": "client"})
    assert exit_routing.exit_service_device_id() is None
    monkeypatch.setattr(cascade, "_read_state", lambda: {"role": "exit"})
    with sqlite3.connect(path) as con:
        con.execute("UPDATE clients SET name=? WHERE id=2", (SERVICE_CLIENT_NAME,))
    assert exit_routing.exit_service_device_id() is None


def render(monkeypatch, rules, device=7):
    monkeypatch.setattr(runtime, "exit_service_device_id", lambda: device)
    cfg = {"inbounds": [runtime.shared_routing_inbound()], "outbounds": [
        runtime.family_gate_outbound("direct4", 4),
        runtime.family_gate_outbound("direct6", 6),
    ]}
    original = copy.deepcopy(rules)
    cfg["routing"] = {"rules": runtime._apply_exit_service_routing(cfg, rules)}
    assert rules == original
    return cfg


def test_exit_service_only_and_explicit_rules_keep_priority(monkeypatch):
    rules = [
        {"type": "field", "domain": ["geosite:private"], "outboundTag": "block"},
        {"type": "field", "inboundTag": [runtime.SHARED_ROUTING_INBOUND_TAG], "domain": ["example.org"], "outboundTag": "warp4"},
        {"type": "field", "network": "tcp,udp", "outboundTag": "direct4"},
    ]
    cfg = render(monkeypatch, rules)
    result = cfg["routing"]["rules"]
    assert result[0] == rules[0]
    assert result[1]["inboundTag"] == [runtime.SHARED_ROUTING_INBOUND_TAG, exit_routing.EXIT_INBOUND_TAG]
    assert result[2]["user"] == ["sg-client-7@sg-gateway"]
    assert result[3]["inboundTag"] == [exit_routing.EXIT_INBOUND_TAG]
    assert result[-1] == rules[-1]
    assert cfg["inbounds"][0]["port"] == 10492
    assert cfg["inbounds"][1]["port"] == 10493
    assert cfg["inbounds"][1]["listen"] == "127.0.0.1"
    assert cfg["outbounds"][-1]["tag"] == exit_routing.EXIT_OUTBOUND_TAG
    assert cfg["outbounds"][-1]["streamSettings"]["sockopt"]["domainStrategy"] == "ForceIPv4"


def test_gateway_a_and_explicit_warp(monkeypatch):
    rules = [{"type": "field", "network": "tcp,udp", "outboundTag": "warp4"}]
    cfg = render(monkeypatch, rules, device=None)
    assert cfg["routing"]["rules"] == rules
    assert len(cfg["inbounds"]) == 1
    cfg = render(monkeypatch, rules)
    assert cfg["routing"]["rules"][0] == rules[0]


def test_mieru_service_rule_not_for_ordinary_user(monkeypatch):
    from app.mihomo.service import MihomoProtocolDeployment, _render_server_yaml
    monkeypatch.setattr(exit_routing, "exit_service_device_id", lambda: 7)
    settings = {"mieru_enabled": True, "anytls_enabled": False,
                "tuic_enabled": False, "mieru_user_hint_mandatory": False}
    deployments = {"mieru": [
        MihomoProtocolDeployment("mieru", 7, "SG Cascade Service", {"username":"cascade-7","password":"test-secret"}),
        MihomoProtocolDeployment("mieru", 8, "ordinary", {"username":"ordinary-8","password":"other-secret"}),
    ]}
    yaml = _render_server_yaml(settings, deployments)
    assert "IN-USER,cascade-7,SG-Cascade-Exit" in yaml
    assert "IN-USER,ordinary-8" not in yaml
    assert yaml.index("IN-USER,cascade-7") < yaml.index("MATCH,SG-Routing")
    assert "port: 10493" in yaml
    monkeypatch.setattr(exit_routing, "exit_service_device_id", lambda: None)
    assert "10493" not in _render_server_yaml(settings, deployments)


def test_singbox_service_only(monkeypatch):
    from sg_hostd import client_runtime
    monkeypatch.setattr(exit_routing, "exit_service_device_id", lambda: 7)
    monkeypatch.setattr(client_runtime, "tls_overview", lambda: {"domain":"example.test","https_ready":True})
    monkeypatch.setattr(client_runtime.Path, "is_file", lambda self: True)
    rows = [{"client_id": n, "client_name": str(n), "config_json": json.dumps({"password":"secret"})} for n in (7, 8)]
    cfg = json.loads(client_runtime._render_singbox_config(rows, [], {}))
    rule = next(r for r in cfg["route"]["rules"] if r.get("auth_user"))
    assert rule["auth_user"] == ["client-7"]
    assert rule["outbound"] == "sg-cascade-exit"
    assert cfg["route"]["final"] == "sg-routing"
    assert {o["server_port"] for o in cfg["outbounds"] if o["type"]=="socks"} == {10492,10493}
