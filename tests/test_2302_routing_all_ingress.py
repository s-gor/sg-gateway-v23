from pathlib import Path
import importlib.util
import json

import pytest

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
    hostd_naive = _load_naive_runtime()
    assert hostd_naive.ROUTING_UPSTREAM == f"socks5://127.0.0.1:{runtime.SHARED_ROUTING_SOCKS_PORT}"
    assert "SOCKS_PORT = 10492" in awg


def test_routing_apply_and_rollback_refresh_every_ingress():
    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    apply_block = source[source.index("def _routing_apply"):source.index("def _routing_rollback")]
    rollback_start = source.index("def _routing_rollback")
    rollback_end = source.index("def _warp_install")
    rollback_block = source[rollback_start:rollback_end]
    assert "_cascade_ingress_refresh()" in apply_block
    assert "_cascade_ingress_refresh()" in rollback_block


def test_clean_install_keeps_awg_routing_bridge_enabled():
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert (
        "systemctl enable --now sg-gateway-cascade-awg-ingress.service"
        in installer
    )


def _load_naive_runtime():
    spec = importlib.util.spec_from_file_location(
        "naive_shared_routing_test", ROOT / "hostd/sg_hostd/naiveproxy_runtime.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _naive_settings():
    return {
        "domain": "vpn.example.test", "port": 10447,
        "certificate_path": "/test/fullchain.pem", "private_key_path": "/test/privkey.pem",
    }


def test_production_and_panel_renderers_agree_on_routing_upstream():
    from app.naiveproxy.runtime import NaiveProxySettings, NaiveProxyUser, render_caddyfile
    hostd = _load_naive_runtime()
    settings = _naive_settings()
    users = [{"username": "alice", "password": "x" * 32}]
    expected = "upstream socks5://127.0.0.1:10492"
    production = hostd._render(settings, users)
    panel = render_caddyfile(NaiveProxySettings(**settings), [NaiveProxyUser(**users[0])])
    for config in (production, panel):
        assert [line.strip() for line in config.splitlines() if line.strip().startswith("upstream ")] == [expected]
        assert "10490" not in config
        assert "probe_resistance" in config
        assert "basic_auth alice " + "x" * 32 in config
        assert "reverse_proxy @sg_xhttp_tls h2c://127.0.0.1:10445" in config
        assert "reverse_proxy http://127.0.0.1:10446" in config


def test_production_empty_user_set_keeps_only_tls_site():
    hostd = _load_naive_runtime()
    config = hostd._render(_naive_settings(), [])
    assert "forward_proxy" not in config
    assert "upstream " not in config
    assert "reverse_proxy http://127.0.0.1:10446" in config


@pytest.mark.parametrize("legacy_upstream", ["", "        upstream socks5://127.0.0.1:10490\n"])
@pytest.mark.parametrize("state_users", [1, [{"username": "legacy", "password": "do-not-read"}]])
def test_refresh_migrates_both_state_schemas_via_authoritative_db(tmp_path, monkeypatch, legacy_upstream, state_users):
    from app.cascade import service_control
    hostd = _load_naive_runtime()
    cfg = tmp_path / "Caddyfile"
    state = tmp_path / "state.json"
    cfg.write_text("forward_proxy {\n" + legacy_upstream + "}\n")
    state.write_text(json.dumps({"settings": _naive_settings(), "users": state_users}))
    monkeypatch.setattr(hostd, "CONFIG_PATH", cfg)
    monkeypatch.setattr(hostd, "STATE_PATH", state)
    calls = []
    monkeypatch.setattr(service_control, "prepare_planned_restart", lambda unit: calls.append(unit))

    def sync():
        calls.append("db-backed-sync")
        cfg.write_text(hostd._render(_naive_settings(), [{"username": "alice", "password": "x" * 32}]))
        return {"ok": True}

    monkeypatch.setattr(hostd, "sync", sync)
    assert hostd.refresh_shared_routing() is True
    assert calls == [hostd.SERVICE, "db-backed-sync"]
    assert hostd.refresh_shared_routing() is False
    assert calls == [hostd.SERVICE, "db-backed-sync"]
    assert json.loads(state.read_text())["users"] == state_users


def test_refresh_does_not_activate_dormant_or_restart_correct_naive(tmp_path, monkeypatch):
    hostd = _load_naive_runtime()
    cfg = tmp_path / "Caddyfile"
    monkeypatch.setattr(hostd, "CONFIG_PATH", cfg)
    monkeypatch.setattr(hostd, "sync", lambda: pytest.fail("unnecessary sync"))
    assert not hostd.refresh_shared_routing()
    cfg.write_text(hostd._render(_naive_settings(), []))
    assert not hostd.refresh_shared_routing()
    cfg.write_text(hostd._render(_naive_settings(), [{"username": "alice", "password": "x" * 32}]))
    assert not hostd.refresh_shared_routing()


def test_refresh_failure_is_not_reported_as_success(tmp_path, monkeypatch):
    from app.cascade import service_control
    hostd = _load_naive_runtime()
    cfg = tmp_path / "Caddyfile"
    cfg.write_text("forward_proxy {\n}\n")
    monkeypatch.setattr(hostd, "CONFIG_PATH", cfg)
    monkeypatch.setattr(service_control, "prepare_planned_restart", lambda unit: None)
    monkeypatch.setattr(hostd, "sync", lambda: {"ok": False})
    with pytest.raises(RuntimeError, match="shared Routing migration failed"):
        hostd.refresh_shared_routing()


def test_routing_refresh_uses_hostd_renderer_not_legacy_state_objects():
    source = (ROOT / "hostd/sg_hostd/commands.py").read_text(encoding="utf-8")
    refresh = source[source.index("def _cascade_ingress_refresh"):source.index("def _cascade_ingress_refresh") + 5000]
    assert "naiveproxy_runtime.refresh_shared_routing()" in refresh
    assert "NaiveProxyUser(**item)" not in refresh
    assert "write_runtime(settings, users)" not in refresh
