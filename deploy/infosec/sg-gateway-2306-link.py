#!/usr/bin/env python3
"""Idempotently expose the independent SG InfoSec HTTPS console in SG-Gateway Security.

This updates a template only: it does not alter Flask authorization, UFW, nftables,
nginx, any VPN runtime or the SG-Gateway database.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import tempfile

CARD_MARKER = 'data-sg-section="security-infosec"'
CARD = """
  <!-- SG-InfoSec 23.06-dev; standalone administration remains isolated -->
  <article class="secv2-workflow sg-ljd-card-large" data-sg-section="security-infosec">
    <header class="secv2-card-head">
      <div>
        <div class="secv2-kicker">SG-INFOSEC / SECURITY</div>
        <h2>SG-InfoSec</h2>
        <p>Обнаружение атак, блокировки IP, исключения и аудит. Независимая защищённая панель.</p>
      </div>
      <span class="secv2-pill">Отдельная служба</span>
    </header>
    <div class="secv2-actions">
      <a id="sg-infosec-console-link" class="button primary" href="#" target="_blank"
         rel="noopener noreferrer">Открыть SG-InfoSec</a>
      <small>HTTPS · порт 64443 · отдельный вход. UFW и протоколы VPN не изменяются.</small>
    </div>
  </article>
  <script>
  (function () {
    var link = document.getElementById('sg-infosec-console-link');
    if (link && /^https?:$/.test(window.location.protocol)) {
      link.href = 'https://' + window.location.hostname + ':64443/infosec/';
    }
  })();
  </script>
"""

def install(template: Path, backup: Path) -> str:
    if not template.is_file():
        raise RuntimeError("SG-Gateway Security template not found: " + str(template))
    before = template.read_text(encoding="utf-8")
    if CARD_MARKER in before:
        return "already-installed"
    anchor = '  <article class="secv2-workflow'
    if anchor not in before:
        raise RuntimeError("Unexpected Security template; refusing unsafe modification")
    after = before.replace(anchor, CARD + '\n' + anchor, 1)
    if after.count(CARD_MARKER) != 1:
        raise RuntimeError("SG-InfoSec card could not be inserted exactly once")
    backup.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copy2(template, backup)
        backup.chmod(0o600)
    fd, name = tempfile.mkstemp(prefix=".security-infosec-", dir=str(template.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(after)
        os.chmod(name, template.stat().st_mode & 0o777)
        os.replace(name, template)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return "installed"

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=Path("/opt/sg-gateway/app/web/templates/security.html"))
    parser.add_argument("--backup", type=Path, default=Path("/var/lib/sg-gateway/infosec/security.run08.bak"))
    args = parser.parse_args()
    print("SG-InfoSec Security link:", install(args.template, args.backup))

if __name__ == "__main__":
    main()
