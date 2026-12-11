from pathlib import Path

from app.cascade import awg_ingress


ROOT = Path(__file__).resolve().parents[1]


def test_mihomo_server_routes_match_to_shared_routing_socks():
    source = (ROOT / "app/mihomo/service.py").read_text(encoding="utf-8")
    assert '"SG-Routing"' in source
    assert '"    type: socks5"' in source
    assert '"    server: 127.0.0.1"' in source
    assert '"    port: 10492"' in source
    # The normal shared listener remains the final rule; the separately
    # authenticated Cascade service may have a preceding rule.
    assert 'routing_rules = ["  - MATCH,SG-Routing"]' in source
    from app.mihomo import service
    from app.cascade import exit_routing
    from unittest.mock import patch
    with patch.object(exit_routing, "exit_service_device_id", return_value=None):
        config = service._render_server_yaml(
            {"mieru_enabled": False, "anytls_enabled": False, "tuic_enabled": False}, {}
        )
    assert config.split("rules:\n", 1)[1].strip() == "- MATCH,SG-Routing"


def test_singbox_server_routes_final_to_shared_routing_socks():
    source = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    assert '"type": "socks"' in source
    assert '"tag": "sg-routing"' in source
    assert '"server": "127.0.0.1"' in source
    assert '"server_port": 10492' in source
    assert 'route = {"final": "sg-routing"}' in source
    import json
    from unittest.mock import patch
    from sg_hostd import client_runtime
    from app.cascade import exit_routing
    with patch.object(exit_routing, "exit_service_device_id", return_value=None), \
         patch.object(client_runtime, "tls_overview", return_value={"domain":"example.test","https_ready":True}), \
         patch.object(client_runtime.Path, "is_file", return_value=True):
        config = json.loads(client_runtime._render_singbox_config(
            [{"client_id": 1, "client_name": "test", "config_json": '{"password":"test"}'}], [], {}
        ))
    assert config["route"] == {"final": "sg-routing"}
    assert len(config["outbounds"]) == 1
    assert config["outbounds"][0]["server_port"] == 10492


def test_awg_transparent_bridge_uses_tproxy_and_shared_socks():
    config = awg_ingress._config()
    assert {item["network"] for item in config["inbounds"]} == {"tcp", "udp"}
    assert all(item["type"] == "tproxy" for item in config["inbounds"])
    assert all(item["listen_port"] == 10491 for item in config["inbounds"])
    assert config["outbounds"] == [{
        "type": "socks",
        "tag": "cascade",
        "server": "127.0.0.1",
        "server_port": 10492,
        "version": "5",
    }]
    assert config["route"]["final"] == "cascade"


def test_cascade_state_changes_refresh_every_ingress():
    source = (ROOT / "app/cascade/runtime.py").read_text(encoding="utf-8")
    assert 'run_hostd_command("cascade.ingress.refresh", timeout=300)' in source
    assert source.count("_refresh_ingress_runtime()") >= 6


def test_hostd_refreshes_proxy_and_awg_ingress_runtimes():
    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    assert '"cascade.ingress.refresh": _cascade_ingress_refresh' in source
    assert "build_candidate()" in source
    assert "apply_split_mihomo_singbox_runtime()" in source
    assert '"sg-gateway-cascade-awg-ingress.service"' in source


def test_clean_install_includes_awg_ingress_service():
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert "etc/systemd/system/sg-gateway-cascade-awg-ingress.service" in installer
    assert (
        'install -m 0644 "$PREFIX/deploy/sg-gateway-cascade-awg-ingress.service" '
        "/etc/systemd/system/sg-gateway-cascade-awg-ingress.service"
    ) in installer


def test_naiveproxy_routes_through_shared_routing_upstream():
    source = (ROOT / "app/naiveproxy/runtime.py").read_text(encoding="utf-8")
    assert "upstream socks5://127.0.0.1:10492" in source


def test_hostd_refreshes_naiveproxy_when_runtime_exists(tmp_path, monkeypatch):
    from sg_hostd import naiveproxy_runtime
    from app.cascade import service_control

    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    start = source.index("def _cascade_ingress_refresh")
    end = source.index("def _cascade_service", start)
    assert "naiveproxy_runtime.refresh_shared_routing()" in source[start:end]

    cfg = tmp_path / "Caddyfile"
    monkeypatch.setattr(naiveproxy_runtime, "CONFIG_PATH", cfg)
    calls = []
    monkeypatch.setattr(service_control, "prepare_planned_restart", lambda unit: calls.append(unit))

    def sync():
        calls.append("sync")
        cfg.write_text("forward_proxy {\n    upstream socks5://127.0.0.1:10492\n}\n")
        return {"ok": True}

    monkeypatch.setattr(naiveproxy_runtime, "sync", sync)
    assert naiveproxy_runtime.refresh_shared_routing() is False
    cfg.write_text("forward_proxy {\n    upstream socks5://127.0.0.1:10490\n}\n")
    assert naiveproxy_runtime.refresh_shared_routing() is True
    assert calls == ["sg-gateway-naiveproxy.service", "sync"]
    assert naiveproxy_runtime.refresh_shared_routing() is False
    assert calls == ["sg-gateway-naiveproxy.service", "sync"]

def test_client_xray_renderer_preserves_shared_cascade_ingress_rule():
    source = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    start = source.index("def _render_xray_config")
    end = source.index("def test_xray_candidate", start)
    block = source[start:end]
    assert "from app.routing.runtime import build_full_config" in block
    assert "build_full_config(" in block
    assert '{"routing": _load_managed_routing()}' in block

def test_cascade_awg_ingress_refresh_is_real_restart_not_enable_now():
    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    start = source.index("def _cascade_ingress_refresh")
    end = source.index("def _cascade_service", start)
    block = source[start:end]
    assert '["systemctl", "restart", unit]' in block
    assert '["systemctl", "enable", "--now", unit]' not in block


def test_connections_exposes_runtime_restart_controls():
    template = (ROOT / "app/web/templates/connections.html").read_text(encoding="utf-8")
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    commands = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")

    assert 'id="runtime-restart"' in template
    for label in (
        "Все",
        "Xray",
        "Mieru / Mihomo",
        "AnyTLS / TUIC",
        "NaiveProxy",
        "AWG 3.1",
        "Cascade",
    ):
        assert label in template

    assert '@app.post("/connections/runtime/restart/<target>")' in main
    for command in (
        "runtime.restart.all",
        "runtime.restart.xray",
        "runtime.restart.mihomo",
        "runtime.restart.singbox",
        "runtime.restart.naiveproxy",
        "runtime.restart.awg",
        "runtime.restart.awg3",
        "runtime.restart.awg31",
        "runtime.restart.cascade-ingress",
    ):
        assert command in main
        assert command in commands


def test_restart_all_covers_every_protocol_runtime_unit():
    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    for unit in (
        "xray.service",
        "mihomo.service",
        "sg-gateway-singbox.service",
        "sg-gateway-naiveproxy.service",
        "sg-gateway-awg.service",
        "sg-gateway-awg3.service",
        "sg-gateway-awg31.service",
        "sg-gateway-udp-edge.service",
        "sg-gateway-cascade.service",
        "sg-gateway-cascade-awg-ingress.service",
    ):
        assert unit in source

