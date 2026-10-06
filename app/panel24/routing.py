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

    active = routing.get("active") if isinstance(routing.get("active"), dict) else {}
    candidate = routing.get("candidate") if isinstance(routing.get("candidate"), dict) else {}
    geo_active = geo.get("active") if isinstance(geo.get("active"), dict) else {}
    templates = list(routing.get("templates") or [])

    return {
        "engine_connected": bool(routing.get("engine_connected")),
        "engine_message": str(routing.get("engine_message") or ""),
        "geoip_count": int(routing.get("geoip_count") or 0),
        "geosite_count": int(routing.get("geosite_count") or 0),
        "active_title": str(active.get("title") or active.get("template_id") or "Не применён"),
        "candidate_title": str(candidate.get("title") or candidate.get("template_id") or "Нет"),
        "warp_enabled": bool(warp.get("enabled")),
        "warp_ipv4": bool(warp.get("ipv4_ready")),
        "warp_ipv6": bool(warp.get("ipv6_ready")),
        "geofiles_source": str(geo_active.get("source_title") or geo_active.get("source_id") or "Текущий набор"),
        "templates": [{
            "id": str(item.get("template_id") or ""),
            "title": str(item.get("title") or ""),
            "summary": str(item.get("summary") or ""),
            "ready": bool(item.get("ready")),
            "message": str(item.get("message") or ""),
            "rule_count": int(item.get("rule_count") or 0),
        } for item in templates],
    }
