from __future__ import annotations

from pathlib import Path


TEMPLATE = Path("app/web/templates/operation_job.html")


def _source() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def test_run23_full_restore_is_treated_as_https_switch():
    source = _source()
    assert "const isRestoreSwitch = root.dataset.kind === 'full_backup_restore';" in source
    assert "(isTlsSwitch || isRestoreSwitch)" in source
    assert "continueTerminalOverHttps()" in source


def test_run23_restore_keeps_https_transition_support():
    source = _source()
    assert "const isRestoreSwitch = root.dataset.kind === 'full_backup_restore';" in source
    assert "function secureOperationUrl()" in source
    assert "current.protocol = 'https:';" in source
    assert "window.location.replace(nextUrl)" in source


def test_run24_restore_does_not_switch_to_domain_from_restore_log():
    source = _source()
    assert "captureSecurePanelUrl" not in source
    assert "securePanelUrl" not in source
    assert "new URL(current.pathname + current.search + current.hash, base.origin)" not in source


def test_run23_restore_refresh_button_prefers_secure_operation_url():
    source = _source()
    assert "const nextUrl = secureOperationUrl();" in source
    assert "if (nextUrl) window.location.assign(nextUrl);" in source


def test_run23_restore_poll_is_fast_during_protocol_switch():
    source = _source()
    assert "window.setTimeout(update, (isTlsSwitch || isRestoreSwitch) ? 300 : 1800);" in source
    assert "window.setTimeout(update, isRestoreSwitch ? 150 : 500);" in source
