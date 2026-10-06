from __future__ import annotations

import os
import shutil
from pathlib import Path

from app.clients.repository import count_clients
from app.config import load_config
from app.maintenance.backups import list_backups
from app.maintenance.health import collect_health_checks
from app.version import get_version


def _format_bytes(value: int) -> str:
    amount = float(max(0, int(value or 0)))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(amount)} B"
            digits = 0 if amount >= 100 else 1 if amount >= 10 else 2
            return f"{amount:.{digits}f} {unit}"
        amount /= 1024
    return "0 B"


def _read_meminfo(path: Path = Path("/proc/meminfo")) -> dict[str, int]:
    values: dict[str, int] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        return {}
    return values


def _read_load() -> tuple[float, float, float]:
    try:
        return os.getloadavg()
    except (AttributeError, OSError):
        return (0.0, 0.0, 0.0)


def _health_rows():
    rows = []
    for check in collect_health_checks():
        name = str(getattr(check, "name", "Проверка"))
        # Reality is deliberately not part of the new 23.04 primary UI.
        if "Reality" in name:
            continue
        status = str(getattr(check, "status", "warning"))
        message = str(getattr(check, "message", ""))
        if name == "Mihomo Multi-Protocol" and status == "error" and "не актив" in message.lower():
            status = "warning"
        rows.append({"name": name, "status": status, "message": message})
    return rows


def build_system_view() -> dict:
    config = load_config()
    mem = _read_meminfo()
    total = max(0, int(mem.get("MemTotal", 0)))
    available = max(0, int(mem.get("MemAvailable", 0)))
    used = max(0, total - available)
    memory_percent = round(used * 100 / total) if total else 0

    try:
        disk = shutil.disk_usage(str(config.data_dir))
        disk_total = int(disk.total)
        disk_used = int(disk.used)
        disk_free = int(disk.free)
    except OSError:
        disk_total = disk_used = disk_free = 0
    disk_percent = round(disk_used * 100 / disk_total) if disk_total else 0

    load1, load5, load15 = _read_load()
    cpu_count = max(1, os.cpu_count() or 1)
    cpu_percent = min(100, round(load1 * 100 / cpu_count))

    health = _health_rows()
    health_state = "ok"
    statuses = {row["status"] for row in health}
    if "error" in statuses:
        health_state = "error"
    elif "warning" in statuses:
        health_state = "warning"

    return {
        "version": get_version(),
        "clients": count_clients(),
        "backups": len(list_backups()),
        "health_state": health_state,
        "health": health,
        "resources": {
            "cpu": {
                "percent": cpu_percent,
                "load": f"{load1:.2f} / {load5:.2f} / {load15:.2f}",
                "cores": cpu_count,
            },
            "memory": {
                "percent": memory_percent,
                "used": _format_bytes(used),
                "total": _format_bytes(total),
                "available": _format_bytes(available),
            },
            "disk": {
                "percent": disk_percent,
                "used": _format_bytes(disk_used),
                "total": _format_bytes(disk_total),
                "free": _format_bytes(disk_free),
                "path": str(config.data_dir),
            },
        },
    }
