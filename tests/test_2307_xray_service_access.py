from pathlib import Path
import re

def test_xray_service_has_restricted_group_access():
    script = (Path(__file__).resolve().parents[1] / "install.sh").read_text()
    unit = script.split("cat > /etc/systemd/system/xray.service <<'EOF'")[1].split("\nEOF", 1)[0]
    assert "User=nobody" in unit
    assert "SupplementaryGroups=sg-gateway" in unit
    assert "NoNewPrivileges=true" in unit
    assert 'chown -R root:"$PANEL_GROUP" "$root"' in script

def test_exact_pinned_xray_binary():
    script = (Path(__file__).resolve().parents[1] / "install.sh").read_text()
    assert re.search(r'XRAY_VENDOR_BINARY_SHA256="[0-9a-f]{64}"', script)
    assert 'sha256sum --check --status' in script
    assert script.count("xray_is_pinned_vendor_build; then") == 2
