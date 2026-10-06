from __future__ import annotations

from app.maintenance.backups import list_backups
from app.maintenance.operations import list_operations
from app.version import get_version


def build_maintenance_view() -> dict:
    try:
        backups = list_backups()
    except Exception:
        backups = []
    try:
        operations = list_operations()
    except Exception:
        operations = []

    recent_backups = []
    for item in backups[:5]:
        recent_backups.append({
            "name": str(getattr(item, "name", "backup")),
            "created_at": str(getattr(item, "created_at", "")),
            "size": str(getattr(item, "size", "") or getattr(item, "size_bytes", "")),
        })

    recent_ops = []
    for item in operations[:6]:
        if isinstance(item, dict):
            action = item.get("action", "operation")
            status = item.get("status", "ok")
            message = item.get("message", "")
            created_at = item.get("created_at", "")
        else:
            action = getattr(item, "action", "operation")
            status = getattr(item, "status", "ok")
            message = getattr(item, "message", "")
            created_at = getattr(item, "created_at", "")
        recent_ops.append({
            "action": str(action),
            "status": str(status),
            "message": str(message),
            "created_at": str(created_at),
        })

    return {
        "version": get_version(),
        "backup_count": len(backups),
        "backups": recent_backups,
        "operations": recent_ops,
    }
