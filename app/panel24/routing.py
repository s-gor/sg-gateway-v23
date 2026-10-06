from __future__ import annotations

from app.routing.geofiles import overview as geofiles_overview
from app.routing.templates import overview as routing_templates_overview
from app.routing.warp import overview as warp_overview


def _safe(call):
    try:
        return dict(call() or {})
    except Exception:
        return {}


def build_routing_view() -> dict:
    geo = _safe(geofiles_overview)
    routing = _safe(routing_templates_overview)
    warp = _safe(warp_overview)
    return {"cards":[
        {"title":"Smart Routing","state":"ok" if routing.get("active") or routing.get("applied") else "off","detail":str(routing.get("title") or routing.get("active_template") or "Не применён"),"note":"Применение выполняется серверной операцией с предварительной проверкой."},
        {"title":"GeoIP / GeoSite","state":"ok" if geo.get("ready") or geo.get("installed") else "warning","detail":str(geo.get("source") or geo.get("source_id") or "Не проверено"),"note":"Файлы обновляются и откатываются атомарно."},
        {"title":"WARP routing","state":"ok" if warp.get("enabled") or warp.get("ready") else "off","detail":str(warp.get("status") or "Не используется"),"note":"Отдельные IPv4/IPv6 выходы без скрытого fallback."},
    ]}
