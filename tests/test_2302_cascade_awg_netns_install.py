from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = (ROOT / "install.sh").read_text(encoding="utf-8")

def test_hostd_full_permissions_allow_iproute2_network_namespaces():
    assert "install -d -m 0777 /run/netns" in INSTALLER
    assert "install -d -m 0777 /run/amneziawg /run/sg-gateway" in INSTALLER
    hostd_start = INSTALLER.index("cat > /etc/systemd/system/sg-hostd.service")
    hostd_end = INSTALLER.index("\nEOF", hostd_start)
    unit = INSTALLER[hostd_start:hostd_end]
    assert "ProtectSystem=false" in unit
    assert "ReadWritePaths=" not in unit
    assert "RuntimeDirectoryMode=0777" in unit
    assert "UMask=0000" in unit
