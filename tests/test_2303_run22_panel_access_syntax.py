from __future__ import annotations

import subprocess
from pathlib import Path


SCRIPT = Path("deploy/configure-panel-access.sh")


def test_run22_panel_access_shell_syntax_is_valid():
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_run22_panel_access_has_no_duplicated_corrupt_tail():
    source = SCRIPT.read_text(encoding="utf-8")
    marker = 'case "$MODE" in https) configure_https;; renew) renew_https;; rollback) rollback_https;; refresh) refresh_https;; stream-refresh) refresh_stream_config;; esac'
    assert source.count(marker) == 1
    assert ", line)]" not in source
    assert "b='\\n'.join(lines)" not in source
