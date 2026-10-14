from pathlib import Path

from app.routing import runtime


ROOT = Path(__file__).resolve().parents[1]


def test_full_xray_config_always_contains_shared_routing_socks():
    config = runtime.build_full_config(
        {"routing": {"rules": []}},
        base_config={"inbounds": [], "outbounds": []},
    )
    inbound = next(
        item for item in config["inbounds"]
        if item.get("tag") == runtime.SHARED_ROUTING_INBOUND_TAG
    )
    assert inbound["listen"] == "127.0.0.1"
    assert inbound["port"] == 10492
    assert inbound["protocol"] == "socks"
    assert inbound["settings"]["udp"] is True


def test_shared_routing_inbound_is_deduplicated():
    existing = runtime.shared_routing_inbound()
    existing["port"] = 9999
    result = runtime.ensure_shared_routing_inbound([existing, {"tag": "other"}])
    shared = [item for item in result if item.get("tag") == runtime.SHARED_ROUTING_INBOUND_TAG]
    assert len(shared) == 1
    assert shared[0]["port"] == 10492
    assert any(item.get("tag") == "other" for item in result)


def test_hostd_xray_renderer_uses_shared_routing_inbound_without_vless():
    source = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    assert "from app.routing.runtime import build_full_config" in source
    assert "build_full_config(" in source
    assert 'raise ClientRuntimeError("У активных клиентов не выбран ни один Xray-профиль")' not in source


def test_all_non_xray_engines_target_shared_routing_port():
    mihomo = (ROOT / "app/mihomo/service.py").read_text(encoding="utf-8")
    singbox = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    naive = (ROOT / "app/naiveproxy/runtime.py").read_text(encoding="utf-8")
    awg = (ROOT / "app/cascade/awg_ingress.py").read_text(encoding="utf-8")
    assert '"    port: 10492"' in mihomo
    assert '"server_port": 10492' in singbox
    assert "upstream socks5://127.0.0.1:10492" in naive
    assert "SOCKS_PORT = 10492" in awg


def test_routing_apply_and_rollback_refresh_every_ingress():
    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    apply_block = source[source.index("def _routing_apply"):source.index("def _routing_rollback")]
    rollback_start = source.index("def _routing_rollback")
    rollback_end = source.index("def _warp_install")
    rollback_block = source[rollback_start:rollback_end]
    assert "_cascade_ingress_refresh()" in apply_block
    assert "_cascade_ingress_refresh()" in rollback_block


def test_clean_install_keeps_awg_routing_bridge_disabled():
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert (
        "systemctl disable --now sg-gateway-cascade-awg-ingress.service"
        in installer
    )
