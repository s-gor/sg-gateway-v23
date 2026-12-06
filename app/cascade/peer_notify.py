"""Best-effort single startup notification. No loop, no resident process."""
from app.cascade.peer_state import push_peer_state
from app.cascade.runtime import overview


def main() -> int:
    try:
        state = overview()
        if state.get("role") == "client" and state.get("enabled"):
            push_peer_state(state, timeout=3.0)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
