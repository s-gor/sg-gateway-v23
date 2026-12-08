"""Read-only, reserved Gateway B identity for internal routing."""
from __future__ import annotations

import sqlite3
from contextlib import closing

EXIT_SOCKS_PORT = 10493
EXIT_INBOUND_TAG = "sg-cascade-exit-in"
EXIT_OUTBOUND_TAG = "sg-cascade-exit-direct"


def exit_service_device_id() -> int | None:
    from app.cascade.runtime import _read_state

    if _read_state().get("role") != "exit":
        return None

    from app.db import get_database_path
    from app.cascade.bundle import SERVICE_CLIENT_NAME

    # No database initialization, migration or writes during a Routing render.
    # An ambiguous identity must never grant an ordinary device special routing.
    try:
        uri = get_database_path().resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as con:
            rows = con.execute(
                """SELECT d.id FROM devices d JOIN clients c ON c.id=d.client_id
                   WHERE c.name=? AND c.enabled=1 AND d.enabled=1 AND d.is_primary=1
                     AND (c.expires_at IS NULL OR c.expires_at >= date('now'))
                     AND (d.expires_at IS NULL OR d.expires_at >= date('now'))
                   LIMIT 2""", (SERVICE_CLIENT_NAME,)
            ).fetchall()
        return int(rows[0][0]) if len(rows) == 1 else None
    except (OSError, sqlite3.Error):
        return None
