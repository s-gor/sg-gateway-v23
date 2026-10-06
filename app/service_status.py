from __future__ import annotations

import subprocess


def is_active(unit: str) -> bool:
    try:
        return subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            check=False,
            timeout=3,
        ).returncode == 0
    except Exception:
        return False


def summary(unit: str) -> dict:
    return {"unit": unit, "active": is_active(unit)}
