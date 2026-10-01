from pathlib import Path


def test_shared_tls_edge_uses_installed_database_environment():
    script = Path("deploy/configure-panel-access.sh").read_text(encoding="utf-8")

    assert 'data_dir="$(get_env "$ENV_FILE" SG_GATEWAY_DATA_DIR /var/lib/sg-gateway)"' in script
    assert 'SG_GATEWAY_DATA_DIR="$data_dir"' in script
    assert 'SG_GATEWAY_PORT="$BACKEND_PORT"' in script
    assert 'SG_GATEWAY_PUBLIC_PORT="$PUBLIC_PORT"' in script

    marker = 'bootstrap_tls_edge(){'
    block = script[script.index(marker):]
    block = block[: block.index('detect_public_ipv4(){')]
    assert 'get_connection_settings("naiveproxy")' in block
    assert 'SG_GATEWAY_DATA_DIR="$data_dir"' in block
