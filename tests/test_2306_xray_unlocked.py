"""SG-Gateway 23.06: official Xray updates unlocked without removing safety gates."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_manifest_enables_stable_prerelease_and_explicit_rollback():
    manifest = json.loads((ROOT / "release-manifest.json").read_text())
    policy = manifest["xray"]["updates"]
    assert policy["stable"] is True
    assert policy["prerelease"] is True
    assert policy["official_channels_locked"] is False
    assert policy["automatic_rollback"] is True
    assert policy["official_sha256"] is True
    assert policy["downgrade_blocked"] is True

def test_ui_displays_real_updater_not_sg1_pinned():
    page=(ROOT/"app/web/templates/maintenance.html").read_text()
    assert "Доступны официальные каналы Stable и Prerelease" in page
    assert "при сбое применяется откат" in page
    assert "Закреплено SG1" not in page
    assert "Официальный updater Xray временно заблокирован" not in page

def test_installer_preserves_any_supported_xray_build_not_only_sg1():
    s=(ROOT/"install.sh").read_text()
    assert 'dpkg --compare-versions "${installed_xray#v}" ge "${XRAY_MINIMUM_VERSION#v}"' in s
    assert "&& xray_is_sg_compat_build; then" not in s
    assert "официальные версии не перезаписываются vendor-сборкой" in s
    assert "install_xray_from_vendor" in s

def test_updater_keeps_safety_but_not_official_lock():
    backend=(ROOT/"hostd/sg_hostd/xray_update_runtime.py").read_text()
    state=(ROOT/"app/maintenance/xray_updates.py").read_text()
    assert "XRAY_OFFICIAL_UPDATES_LOCKED" not in backend
    assert "XRAY_OFFICIAL_UPDATES_LOCKED" not in state
    for marker in ("_expected_digest", "_test_config", "_restore_binary",
                   "systemctl", "compare_versions", "BACKUP_DIR"):
        assert marker in backend
