from __future__ import annotations

import hashlib
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "vendor/cores/Xray-linux-64.zip"
EXPECTED_SHA256 = "d341354604dbbe8a3cb2c54ce024a3d7ae4c25976141697198113207837938a0"
BUILD_MARKER = "v26.9.30-sg1-reality-compat"


def test_xray_26930_sg1_archive_is_exact_verified_vendor_build(tmp_path: Path) -> None:
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == EXPECTED_SHA256
    with zipfile.ZipFile(ARCHIVE) as bundle:
        bundle.extract("xray", tmp_path)
    binary = tmp_path / "xray"
    binary.chmod(0o755)
    result = subprocess.run(
        [str(binary), "version"],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    assert "Xray 26.9.30" in result.stdout
    assert BUILD_MARKER in result.stdout


def test_installer_preserves_supported_official_xray_and_has_pinned_fresh_bootstrap() -> None:
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'XRAY_REQUIRED_VERSION="v26.9.30"' in installer
    assert 'XRAY_MINIMUM_VERSION="v26.9.30"' in installer
    assert 'XRAY_VENDOR_FILE="Xray-linux-64.zip"' in installer
    assert "install_xray_from_vendor" in installer
    assert 'dpkg --compare-versions "${installed_xray#v}" ge "${XRAY_MINIMUM_VERSION#v}"' in installer
    assert "Сохраняю установленный Xray" in installer
    assert "официальные версии не перезаписываются vendor-сборкой" in installer
    assert "xray_is_sg_compat_build" not in installer


def test_release_manifest_records_reality_compatibility_provenance() -> None:
    import json

    manifest = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))
    xray = manifest["xray"]
    assert xray["vendor_build"] == BUILD_MARKER
    assert xray["upstream_tag"] == "v26.9.30"
    assert xray["reality_module"] == "v0.0.0-20260908045812-e1986a4d31ca"
    assert xray["reality_x25519_legacy_compat"] is True
