from __future__ import annotations

from pathlib import Path

TEMPLATE = Path("app/web/templates/operation_job.html")
PANEL = Path("deploy/configure-panel-access.sh")


def test_restore_terminal_stays_on_existing_http_origin():
    source = TEMPLATE.read_text(encoding="utf-8")
    assert "const isRestoreSwitch = root.dataset.kind === 'full_backup_restore';" in source
    assert "if (!isTlsSwitch) return '';" in source
    assert "if (isTlsSwitch && secureOperationUrl()" in source
    assert "isRestoreSwitch && secureOperationUrl()" not in source


def test_https_panel_keeps_only_operation_terminal_reachable_over_plain_http():
    source = PANEL.read_text(encoding="utf-8")
    assert "SG_GATEWAY_02303_RESTORE_HTTP_TERMINAL_BRIDGE" in source
    assert "error_page 497 = @sg_gateway_restore_http_terminal;" in source
    assert "location @sg_gateway_restore_http_terminal" in source
    assert '^/operations/[A-Za-z0-9._-]+' in source
    assert "limit_except GET HEAD { deny all; }" in source
    assert "proxy_set_header X-Forwarded-Proto http;" in source


def test_plain_http_bridge_does_not_proxy_whole_panel():
    source = PANEL.read_text(encoding="utf-8")
    bridge = source.split(
        "location @sg_gateway_restore_http_terminal {", 1
    )[1].split("}", 2)[0:2]
    body = "}".join(bridge)
    assert 'if ($request_uri !~ "^/operations/' in body
