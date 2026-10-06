from __future__ import annotations

import secrets
from datetime import datetime, timezone

from app.storage import read_json, write_json

FILE = "clients-24.01.json"
MAX_DEVICES = 4


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _state() -> dict:
    value = read_json(FILE, {"next_id": 1, "clients": []})
    return value if isinstance(value, dict) else {"next_id": 1, "clients": []}


def list_clients() -> list[dict]:
    return list(_state().get("clients") or [])


def create_client(name: str) -> dict:
    state = _state()
    cid = int(state.get("next_id") or 1)
    client = {
        "id": cid,
        "name": str(name or f"Client {cid}").strip() or f"Client {cid}",
        "enabled": True,
        "created_at": _now(),
        "devices": [],
    }
    state["next_id"] = cid + 1
    state.setdefault("clients", []).append(client)
    write_json(FILE, state)
    return client


def _client(state: dict, client_id: int) -> dict:
    for item in state.get("clients") or []:
        if int(item.get("id") or 0) == int(client_id):
            return item
    raise KeyError("Клиент не найден")


def add_device(client_id: int, name: str) -> dict:
    state = _state()
    client = _client(state, client_id)
    devices = client.setdefault("devices", [])
    if len(devices) >= MAX_DEVICES:
        raise ValueError("Максимум 4 устройства на клиента")
    device = {
        "id": secrets.token_hex(4),
        "name": str(name or f"Device {len(devices)+1}").strip() or f"Device {len(devices)+1}",
        "enabled": True,
        "token": secrets.token_urlsafe(24),
        "created_at": _now(),
    }
    devices.append(device)
    write_json(FILE, state)
    return device


def toggle_client(client_id: int) -> None:
    state = _state()
    client = _client(state, client_id)
    client["enabled"] = not bool(client.get("enabled"))
    write_json(FILE, state)


def delete_client(client_id: int) -> None:
    state = _state()
    state["clients"] = [item for item in state.get("clients") or [] if int(item.get("id") or 0) != int(client_id)]
    write_json(FILE, state)
