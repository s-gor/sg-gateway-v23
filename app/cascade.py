from __future__ import annotations

from datetime import datetime, timezone

from app.storage import read_json, write_json

FILE = "cascade-24.01.json"
CHANNELS = (
    ("awg31", "AmneziaWG 3.1"),
    ("mieru", "Mieru"),
    ("anytls", "AnyTLS"),
    ("tuic", "TUIC v5"),
    ("hysteria2", "Hysteria 2"),
    ("xhttp_tls", "XHTTP TLS"),
    ("naiveproxy", "NaiveProxy"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def overview() -> dict:
    state = read_json(
        FILE,
        {
            "role": "",
            "enabled": False,
            "peer_name": "",
            "peer_address": "",
            "selected": [],
            "active": "",
            "channels": {},
            "updated_at": "",
        },
    )
    if not isinstance(state, dict):
        state = {}
    states = state.get("channels") if isinstance(state.get("channels"), dict) else {}
    rows = []
    selected = [str(x) for x in state.get("selected") or []]
    for key, title in CHANNELS:
        row = states.get(key) if isinstance(states.get(key), dict) else {}
        rows.append(
            {
                "id": key,
                "title": title,
                "selected": key in selected,
                "rank": selected.index(key) + 1 if key in selected else None,
                "ready": bool(row.get("ready")),
                "status": str(row.get("status") or "unchecked"),
                "active": str(state.get("active") or "") == key,
            }
        )
    rows.append(
        {
            "id": "sgnet",
            "title": "SG-Net",
            "selected": False,
            "rank": None,
            "ready": False,
            "status": "reserved",
            "active": False,
            "reserved": True,
        }
    )
    return {
        **state,
        "channels_view": rows,
        "ready_count": sum(1 for item in rows if item.get("ready")),
    }


def set_role(role: str) -> None:
    role = str(role or "").strip().lower()
    if role not in {"a", "b"}:
        raise ValueError("Неизвестная роль")
    write_json(
        FILE,
        {
            "role": role,
            "enabled": False,
            "peer_name": "",
            "peer_address": "",
            "selected": [],
            "active": "",
            "channels": {},
            "updated_at": _now(),
        },
    )


def configure_peer(name: str, address: str) -> None:
    state = overview()
    state["peer_name"] = str(name or "Gateway B").strip() or "Gateway B"
    state["peer_address"] = str(address or "").strip()
    state["updated_at"] = _now()
    state.pop("channels_view", None)
    state.pop("ready_count", None)
    write_json(FILE, state)


def select_channels(values: list[str]) -> None:
    supported = {key for key, _ in CHANNELS}
    cleaned = []
    for value in values:
        token = str(value or "")
        if token in supported and token not in cleaned:
            cleaned.append(token)
    if len(cleaned) != 4:
        raise ValueError("Нужно выбрать ровно 4 разных канала")
    state = overview()
    state["selected"] = cleaned
    state["active"] = ""
    state["updated_at"] = _now()
    state.pop("channels_view", None)
    state.pop("ready_count", None)
    write_json(FILE, state)


def set_enabled(value: bool) -> None:
    state = overview()
    state["enabled"] = bool(value)
    state["updated_at"] = _now()
    state.pop("channels_view", None)
    state.pop("ready_count", None)
    write_json(FILE, state)
