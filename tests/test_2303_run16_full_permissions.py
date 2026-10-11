from pathlib import Path


def test_run16_full_permissions_contract_is_enforced_by_installer():
    source = Path("install.sh").read_text(encoding="utf-8")
    assert "enforce_full_sg_permissions()" in source
    assert "verify_full_sg_permissions()" in source
    assert "chmod -R a+rwx" in source
    assert 'runuser -u "$PANEL_USER"' in source
    assert '"$DATA_DIR/geofiles"' in source
    assert "stage_final_contract() {" in source
    assert "  enforce_full_sg_permissions" in source
    assert "  verify_full_sg_permissions" in source


def test_run16_systemd_does_not_remount_sg_paths_read_only():
    installer = Path("install.sh").read_text(encoding="utf-8")
    panel = Path("deploy/systemd/sg-gateway.service").read_text(encoding="utf-8")
    hostd = Path("hostd/systemd/sg-hostd.service").read_text(encoding="utf-8")

    assert "ProtectSystem=strict" not in installer
    assert "ProtectSystem=strict" not in panel
    assert "ProtectSystem=strict" not in hostd
    assert "ReadWritePaths=" not in installer
    assert "ReadWritePaths=" not in panel
    assert "ReadWritePaths=" not in hostd
    assert "ProtectSystem=false" in installer
    assert "ProtectSystem=false" in panel
    assert "ProtectSystem=false" in hostd


def test_run16_systemd_runtime_permissions_are_full():
    installer = Path("install.sh").read_text(encoding="utf-8")
    hostd = Path("hostd/systemd/sg-hostd.service").read_text(encoding="utf-8")

    assert "RuntimeDirectoryMode=0777" in installer
    assert "RuntimeDirectoryMode=0777" in hostd
    assert "UMask=0000" in installer
    assert "UMask=0000" in hostd
