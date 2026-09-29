from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = (ROOT / "install.sh").read_text(encoding="utf-8")


def test_hostd_sandbox_allows_iproute2_network_namespaces():
    assert "install -d -m 0755 /run/netns" in INSTALLER
    assert "install -d -m 0755 /run/amneziawg" in INSTALLER
    hostd_start = INSTALLER.index("cat > /etc/systemd/system/sg-hostd.service")
    hostd_end = INSTALLER.index("\nEOF", hostd_start)
    unit = INSTALLER[hostd_start:hostd_end]
    writable = next(
        line for line in unit.splitlines() if line.startswith("ReadWritePaths=")
    )
    assert "-/run/netns" in writable
    assert "-/run/amneziawg" in writable
    assert "ProtectSystem=strict" in unit
