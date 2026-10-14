"""Regression contracts for SG-Net 1.1 opt-in transactional integration."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")

def test_build_bundles_native_server_and_auth_probe_client():
    s = read("build-run.sh")
    assert "sgnet-server-linux-amd64" in s
    assert "sgnet-client-linux-amd64" in s
    assert "sha256sum sgnet-server-linux-amd64 sgnet-client-linux-amd64" in s
    source = read("vendor/sgnet-source/UPSTREAM.txt")
    assert "726e39a35da9820353e7ba8573146ea8f6c162d0" in source

def test_full_installer_uses_safe_upgrade_only_for_active_existing_server():
    s = read("install.sh")
    assert "sgnet11-transactional-upgrade.sh" in s
    assert "sgnet11_probe.py" in s
    assert "systemctl is-active --quiet sg-gateway-sgnet.service" in s
    assert "SGNET_SERVER_BINARY=" in s
    assert "Existing inactive core preserved; upgrade deferred" in s

def test_script_performs_authenticated_probe_before_and_after_swap():
    s = read("scripts/sgnet11-transactional-upgrade.sh")
    assert 'python3 "$PROBE" --config "$CONFIG" --client "$CLIENT" --candidate "$SERVER"' in s
    assert 'mv -f "$new_file" "$TARGET"' in s
    assert 'python3 "$PROBE" --config "$CONFIG" --client "$CLIENT"' in s
    assert 'install -m 0755 "$BACKUP" "$restore_file"' in s
    assert 'systemctl restart "$SERVICE"' in s
    assert "trap rollback EXIT" in s
    assert 'CONFIG_SHA=' in s

def test_probe_uses_real_socks_and_http_not_just_tcp_socket():
    s = read("scripts/sgnet11_probe.py")
    assert 'context.set_alpn_protocols(["sg-net/1"])' in s
    assert 'conn.sendall(b"\\x05\\x01\\x00")' in s
    assert "SGNET11_TCP_RELAY_ACCEPTED" in s
    assert '"device_id": device[0]' in s
    assert '"secret_base64": device[1]' in s
    assert "http.server.ThreadingHTTPServer" in s
    assert "no non-revoked device" in s

def test_no_global_nginx_ports_or_client_keys_changed_by_upgrade():
    s = read("scripts/sgnet11-transactional-upgrade.sh")
    for forbidden in ("ufw ", "nginx -s", "iptables ", "rm -rf /etc/", "systemctl restart nginx"):
        assert forbidden not in s
    assert 'sha256sum "$CONFIG"' in s
