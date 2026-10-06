from __future__ import annotations

from app.clients.repository import list_clients, snapshot_client


ENGINE_LABELS = {
    "amneziawg31": "AWG 3.1",
    "mihomo": "Mieru",
    "anytls": "AnyTLS",
    "tuic": "TUIC",
    "xray": "Xray TLS",
    "sgclient": "SG Client",
}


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
            ("Mieru", getattr(client, "mihomo_status", "missing")),
            ("AnyTLS", getattr(client, "anytls_status", "missing")),
            ("TUIC", getattr(client, "tuic_status", "missing")),
        ):
            if status not in {"missing", ""}:
                protocols.append(label)
        rows.append({
            "id": client.id,
            "name": client.name,
            "enabled": bool(client.enabled),
            "expires_at": client.expires_at or "Без срока",
            "devices": int(getattr(client, "device_count", 0)),
            "active_devices": int(getattr(client, "active_device_count", 0)),
            "protocols": protocols,
        })
    return {
        "rows": rows,
        "total": len(rows),
        "enabled": sum(1 for x in rows if x["enabled"]),
        "devices": sum(x["devices"] for x in rows),
    }


def build_client_detail_view(client_id: int) -> dict | None:
    try:
        snap = snapshot_client(client_id)
    except Exception:
        snap = None
    if snap is None:
        return None

    devices = []
    for device in snap.devices:
        protocols = []
        for cred in device.credentials:
            label = ENGINE_LABELS.get(cred.engine, cred.engine)
            protocols.append({
                "label": label,
                "engine": cred.engine,
                "status": cred.status,
                "state": "ok" if cred.status == "applied" else ("warning" if cred.status not in {"missing","disabled"} else "off"),
            })
        devices.append({
            "id": device.id,
            "name": device.name,
            "enabled": device.enabled,
            "primary": device.is_primary,
            "expires_at": device.expires_at or "Без срока",
            "last_seen": device.last_seen_at or "Нет данных",
            "created_at": device.created_at,
            "protocols": protocols,
        })

    return {
        "id": snap.id,
        "name": snap.name,
        "enabled": snap.enabled,
        "expires_at": snap.expires_at or "Без срока",
        "created_at": snap.created_at,
        "devices": devices,
        "device_count": len(devices),
        "active_devices": sum(1 for d in devices if d["enabled"]),
    }
