from pathlib import Path

ROOT = Path(__file__).parents[1]
UNIT = ROOT / "hostd" / "systemd" / "sg-hostd.service"
UPDATER = ROOT / "deploy" / "update-from-github-02207.sh"

def test_updater_preflight_and_staging_require_full_hostd_permissions_contract():
    unit = UNIT.read_text(encoding="utf-8")
    updater = UPDATER.read_text(encoding="utf-8")
    for marker in ("ProtectSystem=false", "RuntimeDirectoryMode=0777", "UMask=0000"):
        assert marker in unit
        assert updater.count(marker) >= 2
    assert "ReadWritePaths=" not in unit
