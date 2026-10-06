from __future__ import annotations

from app.maintenance.backups import backup_cleanup_preview, list_backups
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
    try:
        cleanup = backup_cleanup_preview(backups)
    except Exception:
        cleanup = None

    recent_backups = [{
        "name": str(getattr(item, "name", "backup")),
        "created_at": str(getattr(item, "created_at", "")),
        "size": str(getattr(item, "size_label", "") or getattr(item, "size_bytes", "")),
        "kind": str(getattr(item, "kind", "Backup")),
    } for item in backups[:8]]

    recent_ops = []
    for item in operations[:10]:
        recent_ops.append({
            "action": str(getattr(item, "action", "operation")),
            "target": str(getattr(item, "target", "")),
            "status": str(getattr(item, "status", "ok")),
            "message": str(getattr(item, "message", "")),
            "created_at": str(getattr(item, "created_at", "")),
        })

    return {
        "version": get_version(),
        "backup_count": len(backups),
        "backup_total": str(getattr(cleanup, "total_size_label", "—") if cleanup else "—"),
        "backup_delete_count": int(getattr(cleanup, "delete_count", 0) if cleanup else 0),
        "backups": recent_backups,
        "operations": recent_ops,
    }
