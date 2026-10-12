"""SG-Net health with privileged config verification; no credentials in responses."""
from __future__ import annotations

from app.hostd.client import run_hostd_command


def sgnet_status() -> dict[str, object]:
    """A listening orphan process is not a usable installed server."""
    result = run_hostd_command("sgnet.inspect", timeout=6)
    if result.status != "ok":
        return {
            "status": "unavailable", "service_active": False,
            "port_listening": False, "needs_recovery": False,
            "message": "Проверка SG-Net через hostd недоступна",
        }
    state = result.payload
    ready = bool(state.get("ready"))
    missing = state.get("missing") or []
    if missing:
        message = "SG-Net запущен, но требуется восстановление: " + ", ".join(missing)
    elif state.get("restart_required"):
        message = "Конфигурация восстановлена. Выполните отдельный перезапуск SG-Net в Runtime"
    elif not state.get("service_active"):
        message = "Служба SG-Net не запущена"
    elif not state.get("port_listening"):
        message = "Служба SG-Net работает, но порт 18443 недоступен"
    else:
        message = "Служба и серверная конфигурация SG-Net готовы"
    return {
        "status": "ok" if ready else "unavailable",
        "service_active": bool(state.get("service_active")),
        "port_listening": bool(state.get("port_listening")),
        "needs_recovery": bool(state.get("needs_recovery")),
        "restart_required": bool(state.get("restart_required")),
        "config_valid": bool(state.get("config_valid")),
        "message": message,
    }
