from __future__ import annotations

from app.db import connect, init_db
from app.hostd.client import run_hostd_command


class ClientWorkflowError(RuntimeError):
    pass


def _has_changed_credentials() -> bool:
    init_db()
    with connect() as connection:
        row = connection.execute(
            """
            SELECT 1
            FROM device_credentials dc
            JOIN devices d ON d.id = dc.device_id
            JOIN clients c ON c.id = d.client_id
            WHERE c.enabled = 1
              AND d.enabled = 1
              AND dc.status NOT IN ('applied', 'disabled')
            LIMIT 1
            """
        ).fetchone()
    return row is not None


def _apply_clients_once(*, changed_only: bool = False) -> dict:
    command = "clients.apply.changed" if changed_only else "clients.apply"
    try:
        result = run_hostd_command(command, timeout=300)
    except Exception as exc:
        raise ClientWorkflowError(str(exc) or "Не удалось применить клиентские конфигурации") from exc
    payload = dict(result.payload)
    payload.setdefault("message", result.message)
    payload.setdefault("ok", result.status == "ok")
    if result.status != "ok":
        raise ClientWorkflowError(
            result.message or "Не удалось применить клиентские конфигурации"
        )
    return payload


def apply_clients_runtime(*, stabilize: bool = False) -> dict:
    """Apply client runtime and optionally require a convergence pass.

    A freshly created client immediately after clean install may race with the
    runtime reload chain: the first full apply can return success before every
    live backend has settled on the new credentials.  Client creation therefore
    requires two consecutive successful full-catalogue applies.  Existing edit,
    manual apply and rollback flows keep the established single-apply behavior.
    """
    changed_only = _has_changed_credentials()
    first = _apply_clients_once(changed_only=changed_only)
    if not stabilize:
        return first

    # Creation used to perform two complete full-catalogue applies.  The
    # convergence pass now checks only credentials still left dirty by pass 1;
    # normally this is an immediate no-op instead of restarting every engine.
    second = _apply_clients_once(changed_only=True)
    second["stabilized"] = True
    second["initial_message"] = str(first.get("message") or "")
    return second
