from __future__ import annotations

from pathlib import Path

PANEL = Path("deploy/configure-panel-access.sh")


def _source() -> str:
    return PANEL.read_text(encoding="utf-8")


def test_plain_http_to_https_port_keeps_only_operation_terminal_alive():
    source = _source()
    assert "SG_GATEWAY_02303_RESTORE_OPERATION_HTTP_BRIDGE" in source
    assert "error_page 497 = @sg_gateway_restore_operation_http;" in source
    assert "location @sg_gateway_restore_operation_http" in source
    assert '^/operations/[A-Za-z0-9._-]+' in source
    assert "limit_except GET HEAD { deny all; }" in source
    assert "proxy_set_header X-Forwarded-Proto http;" in source


def test_bridge_does_not_redirect_to_backup_domain_or_https_ip():
    source = _source()
    block = source.split(
        "location @sg_gateway_restore_operation_http {", 1
    )[1].split(
        "# SG_GATEWAY_02111_RESTORE_RESTART_PAGE_FIX", 1
    )[0]
    assert "return 30" not in block
    assert "https://" not in block
    assert "proxy_pass http://127.0.0.1:$BACKEND_PORT;" in block


def test_non_operation_plain_http_requests_stay_rejected():
    source = _source()
    block = source.split(
        "location @sg_gateway_restore_operation_http {", 1
    )[1].split(
        "# SG_GATEWAY_02111_RESTORE_RESTART_PAGE_FIX", 1
    )[0]
    assert 'if (\\$request_uri !~ "^/operations/' in block
    assert "{ return 400; }" in block
