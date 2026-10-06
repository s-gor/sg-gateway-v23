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
    if not isinstance(value, dict):
        return {"next_id": 1, "clients": []}
    value.setdefault("next_id", 1)
    value.setdefault("clients", [])
    return value


def _client(state: dict, client_id: int) -> dict:
    for item in state.get("clients") or []:
        if int(item.get("id") or 0) == int(client_id):
            return item
    raise KeyError("Клиент не найден")


def list_clients() -> list[dict]:
    return list(_state().get("clients") or [])


def get_client(client_id: int) -> dict | None:
    try:
        return _client(_state(), client_id)
    except KeyError:
        return None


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
    state["clients"].append(client)
    write_json(FILE, state)
    return client


def rename_client(client_id: int, name: str) -> None:
    state = _state()
    client = _client(state, client_id)
    value = str(name or "").strip()
    if not value:
        raise ValueError("Имя клиента не может быть пустым")
    client["name"] = value
    write_json(FILE, state)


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


def _device(client: dict, device_id: str) -> dict:
    for item in client.get("devices") or []:
        if str(item.get("id") or "") == str(device_id):
            return item
    raise KeyError("Устройство не найдено")


def rename_device(client_id: int, device_id: str, name: str) -> None:
    state = _state()
    device = _device(_client(state, client_id), device_id)
    value = str(name or "").strip()
    if not value:
        raise ValueError("Имя устройства не может быть пустым")
    device["name"] = value
    write_json(FILE, state)


def toggle_device(client_id: int, device_id: str) -> None:
    state = _state()
    device = _device(_client(state, client_id), device_id)
    device["enabled"] = not bool(device.get("enabled"))
    write_json(FILE, state)


def delete_device(client_id: int, device_id: str) -> None:
    state = _state()
    client = _client(state, client_id)
    client["devices"] = [item for item in client.get("devices") or [] if str(item.get("id") or "") != str(device_id)]
    write_json(FILE, state)


def toggle_client(client_id: int) -> None:
    state = _state()
    client = _client(state, client_id)
    client["enabled"] = not bool(client.get("enabled"))
    write_json(FILE, state)


def delete_client(client_id: int) -> None:
    state = _state()
    state["clients"] = [item for item in state.get("clients") or [] if int(item.get("id") or 0) != int(client_id)]
    write_json(FILE, state)


def device_by_token(token: str) -> tuple[dict, dict] | None:
    wanted = str(token or "")
    for client in list_clients():
        for device in client.get("devices") or []:
            if secrets.compare_digest(str(device.get("token") or ""), wanted):
                return client, device
    return None


def subscription_text(client: dict, device: dict) -> str:
    if not client.get("enabled") or not device.get("enabled"):
        return "# SG-Gateway subscription disabled\n"
    return (
        "# SG-Gateway 24.01\n"
        f"# Client: {client.get('name','')}\n"
        f"# Device: {device.get('name','')}\n"
        f"sg://device/{device.get('token','')}\n"
    )
