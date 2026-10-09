from pathlib import Path


INSTALLER = Path("install.sh").read_text(encoding="utf-8")


def test_run37_removes_legacy_panel_and_hostd_dropins_before_panel_start():
    cleanup = INSTALLER.index("cleanup_legacy_runtime_overlays()")
    start = INSTALLER.index("stage9_start_panel()")

    assert cleanup < start
    assert "/etc/systemd/system/sg-gateway.service.d" in INSTALLER
    assert "/etc/systemd/system/sg-hostd.service.d" in INSTALLER
    assert "90-runtime-overlay.conf" in INSTALLER
    assert "91-cascade-ingress-overlay.conf" in INSTALLER
    assert "99-protocol-auto.conf" in INSTALLER
    assert "systemctl daemon-reload" in INSTALLER

    block = INSTALLER[start:start + 500]
    assert "cleanup_legacy_runtime_overlays" in block
    assert "systemctl_with_retry enable --now sg-gateway.service" in block


def test_run37_removes_known_live_overlay_modules():
    for rel in (
        "$PREFIX/app/runtime_restart_overlay.py",
        "$PREFIX/app/protocol_auto_entry.py",
        "$PREFIX/app/cascade/awg_ingress_guard.py",
        "$PREFIX/app/mihomo/auto_protocol_overlay.py",
        "$PREFIX/app/xray/auto_tls_overlay.py",
        "$PREFIX/hostd/sg_hostd/runtime_restart_overlay.py",
        "$PREFIX/hostd/sg_hostd/cascade_ingress_overlay.py",
        "$PREFIX/hostd/sg_hostd/auto_protocol_runtime_overlay.py",
        "$PREFIX/hostd/sg_hostd/protocol_auto_entry.py",
    ):
        assert rel in INSTALLER
