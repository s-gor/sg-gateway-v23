from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOSTD = ROOT / "hostd"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HOSTD) not in sys.path:
    sys.path.insert(0, str(HOSTD))

from app.maintenance import xray_updates
from app.xray import profiles
from sg_hostd import client_runtime, xray_update_runtime
from sg_hostd.commands import list_allowed_commands


def test_version_comparison_is_numeric():
    assert xray_updates.compare_versions("26.7.11", "26.6.27") == 1
    assert xray_updates.compare_versions("v26.6.27", "26.6.27") == 0
    assert xray_updates.compare_versions("26.3.27", "26.6.27") == -1


def test_channel_state_pins_official_channels_for_sg1():
    stable = xray_updates.XrayRelease(
        channel="stable",
        version="26.9.30",
        tag="v26.9.30",
        published_at="2026-09-30T00:00:00Z",
        prerelease=False,
        html_url="https://example.invalid/stable",
    )
    state = xray_updates._channel_state("26.9.30", stable)
    assert state["state"] == "pinned"
    assert state["can_install"] is False
    assert "SG1" in state["message"]
    assert "REALITY X25519" in state["message"]


def test_profiles_accept_newer_xray_and_reject_older():
    assert profiles._version_supported("26.9.30") is True
    assert profiles._version_supported("26.10.1") is True
    assert profiles._version_supported("26.9.8") is False
    assert profiles._version_supported("26.7.28") is False


def test_hostd_minimum_policy_accepts_newer(monkeypatch):
    monkeypatch.setattr(
        client_runtime,
        "_run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=["xray", "version"], returncode=0, stdout="Xray 26.9.30 test\n", stderr=""
        ),
    )
    assert client_runtime._require_xray_version() == "26.9.30"


def test_xray_updater_hard_blocks_official_replacement_before_network(monkeypatch, tmp_path):
    monkeypatch.setattr(xray_update_runtime, "LOCK_FILE", tmp_path / "xray-update.lock")

    def must_not_run(*args, **kwargs):
        raise AssertionError("official updater must not reach GitHub while SG1 is pinned")

    monkeypatch.setattr(xray_update_runtime, "_latest_release", must_not_run)
    with pytest.raises(
        xray_update_runtime.XrayUpdateRuntimeError,
        match="Официальное обновление Xray временно отключено",
    ):
        xray_update_runtime.update_xray("prerelease")


def test_update_commands_are_explicitly_allowlisted():
    commands = list_allowed_commands()
    assert "xray.update.stable.start" in commands
    assert "xray.update.prerelease.start" in commands


def test_installer_bootstraps_26627_but_preserves_supported_newer():
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'XRAY_REQUIRED_VERSION="v26.9.30"' in installer
    assert 'XRAY_MINIMUM_VERSION="v26.9.30"' in installer
    assert "install_xray_from_vendor" in installer
    assert 'XRAY_VENDOR_FILE="Xray-linux-64.zip"' in installer
    assert 'dpkg --compare-versions "${installed_xray#v}" ge "${XRAY_MINIMUM_VERSION#v}"' in installer
    assert "Сохраняю установленный Xray" in installer


def test_manifest_and_updates_ui_declare_safe_update_flow():
    manifest = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))
    template = (ROOT / "app/web/templates/maintenance.html").read_text(encoding="utf-8")
    runtime = (ROOT / "hostd/sg_hostd/xray_update_runtime.py").read_text(encoding="utf-8")
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert manifest["version"] == version
    assert manifest["xray"]["minimum_version"] == "v26.9.30"
    assert manifest["xray"]["required_version"] == "v26.9.30"
    assert manifest["xray"]["updates"]["automatic_rollback"] is True
    assert manifest["xray"]["updates"]["official_channels_locked"] is True
    assert manifest["xray"]["updates"]["lock_reason"] == "xhttp-tls-mlkem-compat"
    assert "Backups" in template and "Updates" in template
    assert "Стабильная версия" in template
    assert "Предварительная версия" in template
    assert "Закреплено SG1" in template
    assert "Официальный updater Xray временно заблокирован" in template
    assert "XRAY_OFFICIAL_UPDATES_LOCKED" in runtime
    assert "_restore_binary" in runtime


def test_release_manifest_locks_official_xray_channels():
    manifest = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))
    updates = manifest["xray"]["updates"]
    assert updates["stable"] is False
    assert updates["prerelease"] is False
    assert updates["official_channels_locked"] is True
    assert updates["lock_reason"] == "xhttp-tls-mlkem-compat"

    template = (ROOT / "app/web/templates/maintenance.html").read_text(encoding="utf-8")
    assert "Закреплено SG1" in template
    assert "Официальный updater Xray временно заблокирован" in template
