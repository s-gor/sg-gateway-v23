"""Legacy module entry point: one notification, never a heartbeat loop.

Kept so an older local unit invoking this module cannot leave a polling
process running after upgrade. The new unit uses peer_notify explicitly.
"""
from app.cascade.peer_notify import main


if __name__ == "__main__":
    raise SystemExit(main())
