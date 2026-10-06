from __future__ import annotations

from app.cascade.bundle import service_channel_options
from app.cascade.runtime import overview as cascade_overview


def build_cascade_view() -> dict:
    try:
        state = dict(cascade_overview() or {})
    except Exception:
        state = {}
    try:
        options = list(service_channel_options() or [])
    except Exception:
        options = []
    selected = list(state.get("selected_channels") or state.get("priority") or [])
    active = str(state.get("active_channel") or "")
    cards = []
    for option in options:
        if isinstance(option, dict):
            channel_id = str(option.get("id") or option.get("key") or "")
            title = str(option.get("title") or option.get("label") or channel_id)
        else:
            channel_id = str(getattr(option, "id", "") or getattr(option, "key", ""))
            title = str(getattr(option, "title", "") or getattr(option, "label", "") or channel_id)
        if not channel_id or "reality" in channel_id:
            continue
        cards.append({
            "id": channel_id, "title": title, "selected": channel_id in selected,
            "active": channel_id == active,
            "rank": selected.index(channel_id) + 1 if channel_id in selected else None,
        })
    return {
        "role": str(state.get("role") or ""),
        "configured": bool(state.get("configured")),
        "enabled": bool(state.get("enabled")),
        "active": active,
        "ready_count": int(state.get("ready_count") or 0),
        "selected": selected,
        "channels": cards,
    }
