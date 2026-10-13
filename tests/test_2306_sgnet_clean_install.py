"""SG-Gateway 23.06 release gates: offline SG-Net, security and Ubuntu 26."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_version_and_stage_count():
    assert (ROOT / "VERSION").read_text().strip() == "0.1.0-023.06"
    text = (ROOT / "install.sh").read_text()
    assert 'TOTAL_STAGES=23' in text
    assert 'run_stage 23 "SG-Net TLS/ALPN · локальный 18443" stage_sgnet_2306' in text
    assert 'SGNET_SERVER_BINARY="$packaged"' in text

def test_offline_build_pins_sgnet_runtime():
    text = (ROOT / "build-run.sh").read_text()
    assert 'vendor/sgnet-source/go.mod' in text
    assert 'go build -trimpath -ldflags="-s -w"' in text
    assert 'sgnet-server-linux-amd64' in text
    assert 'rm -rf "$STAGE/vendor/sgnet-source"' in text
    assert "github.com/s-gor/sg-net" in (ROOT / "vendor/sgnet-source/go.mod").read_text()

def test_sgnet_staged_without_temporary_public_port():
    script = (ROOT / "deploy/sgnet-2306-bootstrap.sh").read_text()
    assert "127.0.0.1:18443" in script
    assert "sg-net/1" in script
    assert "tls-state.json" in script
    assert "if [[ -z \\"$domain\\" ]]" in script
    assert "systemctl enable" in script
    assert "listen 0.0.0.0" not in script
    assert "listen :18443" not in script
    assert 'devices={}' in script

def test_https_integration_keeps_other_protocols_unblocked():
    src = (ROOT / "deploy/configure-panel-access.sh").read_text()
    assert "activate_sgnet_if_available" in src
    assert src.count("activate_sgnet_if_available; apply_client_runtime") >= 2
    assert "if ! bash /opt/sg-gateway/deploy/sgnet-2306-bootstrap.sh --activate" in src

def test_existing_server_recovery_is_no_longer_google_only():
    src = (ROOT / "hostd/sg_hostd/sgnet_recovery.py").read_text()
    assert "def _effective_tls_files" in src
    assert "tls-state.json" in src
    assert "domain, cert, key = _effective_tls_files()" in src
