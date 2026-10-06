from __future__ import annotations

from app.clients.repository import list_clients


def build_clients_view() -> dict:
    try:
        clients = list_clients()
    except Exception:
        clients = []
    rows = []
    for client in clients:
        protocols = []
        for label, status in (
            ("AWG 3.1", getattr(client, "awg_status", "missing")),
            ("Mihomo", getattr(client, "mihomo_status", "missing")),
            ("AnyTLS", getattr(client, "anytls_status", "missing")),
            ("TUIC", getattr(client, "tuic_status", "missing")),
        ):
            if status not in {"missing", ""}:
                protocols.append(label)
        rows.append({
            "id": client.id, "name": client.name, "enabled": bool(client.enabled),
            "expires_at": client.expires_at or "Без срока",
            "devices": int(getattr(client, "device_count", 0)),
            "active_devices": int(getattr(client, "active_device_count", 0)),
            "protocols": protocols,
        })
    return {"rows": rows, "total": len(rows), "enabled": sum(1 for x in rows if x["enabled"])}
