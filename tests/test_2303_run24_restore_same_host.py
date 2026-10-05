from __future__ import annotations

from pathlib import Path

TEMPLATE = Path("app/web/templates/operation_job.html")


def _source() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def test_restore_https_transition_keeps_current_host_and_port():
    source = _source()
    assert "const current = new URL(window.location.href);" in source
    assert "current.protocol = 'https:';" in source
    assert "return current.toString();" in source


def test_restore_https_transition_does_not_parse_domain_from_log():
    source = _source()
    assert "Адрес панели после переключения:" not in source
    assert "captureSecurePanelUrl" not in source
    assert "securePanelUrl" not in source


def test_restore_and_tls_switch_share_same_origin_transition():
    source = _source()
    assert "if (!(isTlsSwitch || isRestoreSwitch)) return '';" in source
    assert "window.location.replace(nextUrl)" in source
