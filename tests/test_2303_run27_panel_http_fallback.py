from __future__ import annotations

from pathlib import Path

PANEL = Path("deploy/configure-panel-access.sh")


def _source() -> str:
    return PANEL.read_text(encoding="utf-8")


def test_http_ip_fallback_survives_https_enablement():
    source = _source()
    assert "SG_GATEWAY_02303_PANEL_HTTP_FALLBACK" in source
    assert "error_page 497 = @sg_gateway_plain_http_panel;" in source
    assert "location @sg_gateway_plain_http_panel" in source
    assert "proxy_pass http://127.0.0.1:$BACKEND_PORT;" in source
    assert "proxy_set_header X-Forwarded-Proto http;" in source


def test_http_fallback_is_full_panel_not_restore_only():
    source = _source()
    block = source.split(
        "location @sg_gateway_plain_http_panel {", 1
    )[1].split(
        "# SG_GATEWAY_02111_RESTORE_RESTART_PAGE_FIX", 1
    )[0]
    assert "/operations/" not in block
    assert "limit_except GET HEAD" not in block
    assert "return 400" not in block
    assert "proxy_set_header Upgrade \\$http_upgrade;" in block
    assert 'proxy_set_header Connection "upgrade";' in block


def test_https_panel_listener_remains_enabled():
    source = _source()
    assert "listen $PUBLIC_PORT ssl;" in source
    assert "listen [::]:$PUBLIC_PORT ssl;" in source
