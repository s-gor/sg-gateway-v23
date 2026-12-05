"""Explicit, validated Cascade control-plane restart preparation.

systemd counts successful administrator restarts as starts too. A burst of
requested channel changes must not consume the crash-loop protection budget.
Only explicit configuration apply/recovery calls use this helper; the unit's
Restart=on-failure policy and start limiter remain intact.
"""
from __future__ import annotations

import subprocess

CASCADE_MANAGED_UNITS = frozenset({
    "sg-gateway-cascade.service",
    "sg-gateway-cascade-awg-ingress.service",
    "xray.service",
    "mihomo.service",
    "sg-gateway-singbox.service",
    "sg-gateway-naiveproxy.service",
})

def prepare_planned_restart(unit: str, *, optional: bool = False) -> bool:
    if unit not in CASCADE_MANAGED_UNITS:
        raise ValueError("Unsupported Cascade runtime unit")
    state = subprocess.run(
        ["systemctl", "show", unit, "-p", "LoadState", "-p", "ActiveState", "-p", "Result"],
        capture_output=True, text=True, timeout=10, check=False,
    )
    fields = dict(line.split("=", 1) for line in state.stdout.splitlines() if "=" in line)
    if state.returncode != 0 or fields.get("LoadState") != "loaded":
        if optional and fields.get("LoadState") == "not-found":
            return False
        raise RuntimeError(f"{unit}: cannot inspect installed unit")
    # Clear counters only on explicit, intentional changes to a healthy unit,
    # or explicit recovery from a known rate-limit failure. Do not mask an
    # unrelated runtime failure, and do not touch the automatic restart loop.
    if fields.get("ActiveState") == "active" or fields.get("Result") == "start-limit-hit":
        reset = subprocess.run(
            ["systemctl", "reset-failed", unit],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if reset.returncode != 0:
            raise RuntimeError(f"{unit}: cannot prepare intentional restart")
    return True
