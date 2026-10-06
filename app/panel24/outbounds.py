from __future__ import annotations

from app.routing.warp import overview as warp_overview


def build_outbounds_view() -> dict:
    try:
        warp = dict(warp_overview() or {})
    except Exception:
        warp = {}
    installed = bool(warp.get("installed"))
    enabled = bool(warp.get("enabled"))
    state = "ok" if enabled else ("warning" if installed else "off")
    families = dict(warp.get("routing_families") or {})
    last_test = dict(warp.get("last_test") or {})

    return {
        "warp": {
            "installed": installed,
            "enabled": enabled,
            "state": state,
            "status_label": str(warp.get("status_label") or "Не установлен"),
            "version": str(warp.get("wgcf_version") or "—"),
            "ipv4": bool(families.get("ipv4")),
            "ipv6": bool(families.get("ipv6")),
            "updated_at": str(warp.get("updated_at") or "—"),
            "last_test": str(last_test.get("message") or "Проверка ещё не выполнялась"),
        },
        "items":[
            {"id":"direct4","title":"Direct IPv4","subtitle":"Выход через IPv4 сервера","state":"ok","detail":"SG-Gateway IPv4"},
            {"id":"direct6","title":"Direct IPv6","subtitle":"Выход через IPv6 сервера","state":"ok","detail":"SG-Gateway IPv6"},
            {"id":"warp","title":"WARP","subtitle":"Дополнительный WireGuard outbound","state":state,"detail":str(warp.get("status_label") or "Не установлен")},
            {"id":"block","title":"Block","subtitle":"Явная блокировка правила","state":"ok","detail":"Всегда доступен"},
        ]
    }
