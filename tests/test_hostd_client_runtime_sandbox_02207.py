from pathlib import Path

ROOT = Path(__file__).parents[1]
UNIT = ROOT / "hostd" / "systemd" / "sg-hostd.service"

def test_hostd_full_permissions_allow_managed_client_runtime_writes():
    source = UNIT.read_text(encoding="utf-8")
    assert "ProtectSystem=false" in source
    assert "ProtectSystem=strict" not in source
    assert "ReadWritePaths=" not in source
    assert "RuntimeDirectoryMode=0777" in source
    assert "UMask=0000" in source
