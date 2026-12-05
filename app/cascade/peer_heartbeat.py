from __future__ import annotations

import os
import time

from app.cascade.peer_state import push_peer_state
from app.cascade.runtime import overview


HEARTBEAT_INTERVAL_SECONDS = 15.0


def _parent_alive(parent_pid: int) -> bool:
    if parent_pid <= 1:
        return False
    try:
        os.kill(parent_pid, 0)
    except OSError:
        return False
    return True


def run(parent_pid: int, *, interval: float = HEARTBEAT_INTERVAL_SECONDS) -> int:
    delay = max(1.0, float(interval))
    while _parent_alive(parent_pid):
        try:
            state = overview()
            if not state.get("enabled"):
                return 0
            push_peer_state(state, timeout=3.0)
        except Exception:
            # Heartbeat must never take the Cascade data path down.
            pass
        time.sleep(delay)
    return 0


def main() -> int:
    try:
        parent_pid = int(os.getenv("SG_GATEWAY_CASCADE_PARENT_PID", "0"))
    except ValueError:
        return 2
    return run(parent_pid)


if __name__ == "__main__":
    raise SystemExit(main())
