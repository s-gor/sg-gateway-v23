from __future__ import annotations

from app.cascade.runtime import overview as cascade_overview


def build_cascade_view() -> dict:
    try:
        state = dict(cascade_overview() or {})
    except Exception:
        state = {}

    selected = list(state.get("selected_channels") or state.get("priority") or [])
    active = str(state.get("active_channel") or "")
    source_channels = list(state.get("available_channels") or state.get("channels") or [])

    cards = []
    seen = set()
    for option in source_channels:
        if not isinstance(option, dict):
            continue
        channel_id = str(option.get("id") or "")
        if not channel_id or channel_id in {"reality_tcp", "xhttp_reality"} or channel_id in seen:
            continue
        seen.add(channel_id)
        status = str(option.get("status") or "unchecked")
        ready = bool(option.get("ready"))
        cards.append({
            "id": channel_id,
            "title": str(option.get("title") or channel_id),
            "engine": str(option.get("engine") or ""),
            "status": status,
            "ready": ready,
            "selected": channel_id in selected,
            "active": channel_id == active,
            "rank": selected.index(channel_id) + 1 if channel_id in selected else None,
            "state": "ok" if ready else ("error" if status == "error" else "off"),
        })

    cards.append({
        "id": "sgnet",
        "title": "SG-Net",
        "engine": "SG",
        "status": "reserved",
        "ready": False,
        "selected": False,
        "active": False,
        "rank": None,
        "state": "reserved",
        "reserved": True,
    })

    last_test = state.get("last_test") if isinstance(state.get("last_test"), dict) else {}
    return {
        "role": str(state.get("role") or ""),
        "configured": bool(state.get("configured")),
        "enabled": bool(state.get("enabled")),
        "name": str(state.get("name") or "Gateway B"),
        "peer_name": str(state.get("peer_name") or "Gateway B"),
        "peer_address": str(state.get("peer_address") or "—"),
        "peer_country": str(state.get("peer_country_code") or "unknown").upper(),
        "active": active,
        "mode": str(state.get("mode") or "auto"),
        "ready_count": int(state.get("ready_count") or 0),
        "required_count": int(state.get("required_count") or len(selected)),
        "ipv4_ready": bool(state.get("ipv4_ready")),
        "ipv6_ready": bool(state.get("ipv6_ready")),
        "updated_at": str(state.get("updated_at") or "—"),
        "last_test": str(last_test.get("checked_at") or "Не проверялся"),
        "selected": selected,
        "channels": cards,
    }
