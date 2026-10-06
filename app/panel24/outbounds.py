from __future__ import annotations

from app.routing.warp import overview as warp_overview


def build_outbounds_view() -> dict:
    try:
        warp = dict(warp_overview() or {})
    except Exception:
        warp = {}
    configured = bool(warp.get("configured") or warp.get("installed") or warp.get("enabled") or warp.get("ready"))
    state = "ok" if bool(warp.get("enabled") or warp.get("ready")) else ("warning" if configured else "off")
    return {"items":[
        {"id":"direct","title":"Direct","subtitle":"Системный выход сервера","state":"ok","detail":"IPv4 / IPv6"},
        {"id":"warp","title":"WARP","subtitle":"Дополнительный управляемый outbound","state":state,"detail":str(warp.get("endpoint") or warp.get("status") or ("Настроен" if configured else "Не настроен"))},
        {"id":"block","title":"Block","subtitle":"Явная блокировка правила","state":"ok","detail":"Всегда доступен"},
    ]}
