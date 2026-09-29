from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone

from app.clients.exports import build_protocol_export, protocol_ready
from app.clients.repository import (
    create_client,
    get_client,
    get_primary_device,
    list_clients,
    update_client,
)
from app.clients.runtime import ClientWorkflowError, apply_clients_runtime
from app.config import load_config


SERVICE_CLIENT_NAME = "SG Cascade Service"
BUNDLE_FORMAT = "sg-cascade-bundle-v1"
BASE_SERVICE_ACCESS = (
    "amneziawg31",
    "xray_reality_tcp",
    "xray_xhttp_reality",
    "mihomo",
)
HTTPS_SERVICE_ACCESS = (
    "xray_xhttp_tls",
    "xray_hysteria2",
    "anytls",
    "tuic",
    "naiveproxy",
)

BASE_CHANNEL_SPECS = (
    ("reality_tcp", "Reality TCP", "xray-reality-tcp", "Xray"),
    ("xhttp_reality", "XHTTP Reality", "xray-xhttp-reality", "Xray"),
    ("awg31", "AmneziaWG 3.1", "amneziawg31-uri", "AWG"),
    ("mieru", "Mieru", "mieru", "Mihomo"),
)
HTTPS_CHANNEL_SPECS = (
    ("xhttp_tls", "XHTTP TLS", "xray-xhttp-tls", "Xray"),
    ("hysteria2", "Hysteria 2", "hysteria2", "Xray"),
    ("anytls", "AnyTLS", "anytls", "sing-box"),
    ("tuic", "TUIC", "tuic", "sing-box"),
    ("naiveproxy", "NaiveProxy", "naiveproxy", "NaiveProxy"),
)
CHANNEL_SPECS = BASE_CHANNEL_SPECS + HTTPS_CHANNEL_SPECS


def _https_ready() -> bool:
    try:
        from app.security.tls import overview as tls_overview
        return bool(tls_overview().get("https_ready"))
    except Exception:
        return False


def _active_channel_specs() -> tuple[tuple[str, str, str, str], ...]:
    return CHANNEL_SPECS if _https_ready() else BASE_CHANNEL_SPECS


def _service_access() -> str:
    tokens = BASE_SERVICE_ACCESS + (HTTPS_SERVICE_ACCESS if _https_ready() else ())
    return ",".join(tokens)


class CascadeBundleError(RuntimeError):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _service_client():
    for client in list_clients():
        if client.name == SERVICE_CLIENT_NAME:
            if _https_ready():
                update_client(
                    client.id,
                    SERVICE_CLIENT_NAME,
                    None,
                    _service_access(),
                )
                client = get_client(client.id) or client
            return client

    client_id = create_client(SERVICE_CLIENT_NAME, _service_access())
    if not client_id:
        raise CascadeBundleError(
            "Не удалось создать служебный доступ Каскада "
            "(Reality TCP, XHTTP Reality, AmneziaWG 3.1, Mieru и HTTPS-каналы)"
        )
    client = get_client(client_id)
    if client is None:
        raise CascadeBundleError("Служебный клиент Каскада не найден после создания")
    return client


def service_overview() -> dict:
    """Read-only status of the Gateway-B Cascade service access."""
    client = next((item for item in list_clients() if item.name == SERVICE_CLIENT_NAME), None)
    specs = _active_channel_specs()
    if client is None:
        return {
            "configured": False,
            "ready": False,
            "complete": False,
            "ready_count": 0,
            "required_count": len(specs),
            "channels": [
                {
                    "id": channel_id,
                    "title": title,
                    "kind": kind,
                    "engine": engine,
                    "ready": False,
                    "error": "",
                }
                for channel_id, title, kind, engine in specs
            ],
        }

    device = get_primary_device(client.id)
    channels: list[dict] = []
    for channel_id, title, kind, engine in specs:
        ready = False
        error = ""
        if device is None:
            error = "Нет основного устройства"
        else:
            try:
                ready = bool(protocol_ready(client, kind, device))
            except Exception as exc:
                error = str(exc)
        channels.append(
            {
                "id": channel_id,
                "title": title,
                "kind": kind,
                "engine": engine,
                "ready": ready,
                "error": error,
            }
        )

    ready_count = sum(1 for item in channels if item["ready"])
    return {
        "configured": True,
        "ready": ready_count > 0,
        "complete": ready_count == len(specs),
        "ready_count": ready_count,
        "required_count": len(specs),
        "channels": channels,
        "client_id": client.id,
        "device_id": device.id if device is not None else None,
    }


def _exit_identity() -> dict:
    config = load_config()
    address = str(getattr(config, "public_address", "") or getattr(config, "host", "") or "").strip()
    code = str(getattr(config, "country_code", "") or "unknown").strip().lower()
    name = str(getattr(config, "server_name", "") or "Gateway B").strip() or "Gateway B"
    return {
        "name": name,
        "address": address,
        "country_code": code,
    }


def ensure_service_bundle() -> dict:
    client = _service_client()
    device = get_primary_device(client.id)
    if device is None:
        raise CascadeBundleError("У служебного клиента Каскада нет основного устройства")

    try:
        apply_clients_runtime()
    except ClientWorkflowError as exc:
        raise CascadeBundleError(str(exc)) from exc

    # Re-read after runtime apply so deployment statuses are current.
    client = get_client(client.id) or client
    device = get_primary_device(client.id) or device
    specs = _active_channel_specs()
    channels: list[dict] = []
    for channel_id, title, kind, engine in specs:
        ready = False
        payload = ""
        error = ""
        try:
            ready = bool(protocol_ready(client, kind, device))
            if ready:
                payload = str(build_protocol_export(client, kind, device).body or "").strip()
                ready = bool(payload)
        except Exception as exc:
            error = str(exc)
            ready = False
        channels.append(
            {
                "id": channel_id,
                "title": title,
                "kind": kind,
                "engine": engine,
                "ready": ready,
                "payload": payload if ready else "",
                "error": error,
            }
        )

    ready_count = sum(1 for item in channels if item["ready"])
    if ready_count == 0:
        raise CascadeBundleError(
            "Нет ни одного готового канала Каскада. Проверьте Connections и повторите создание bundle."
        )
    identity = _exit_identity()
    return {
        "format": BUNDLE_FORMAT,
        "created_at": _utc_now(),
        "exit_name": identity["name"],
        "exit_address": identity["address"],
        "exit_country_code": identity["country_code"],
        "service_client_id": client.id,
        "device_id": device.id,
        "ready_count": ready_count,
        "required_count": len(specs),
        "ready": ready_count > 0,
        "complete": ready_count == len(specs),
        "channels": channels,
    }


def public_bundle(bundle: dict) -> dict:
    """Bundle is intentionally portable; it contains only client-side credentials."""
    return {
        "format": BUNDLE_FORMAT,
        "created_at": str(bundle.get("created_at") or _utc_now()),
        "exit_name": str(bundle.get("exit_name") or "Gateway B"),
        "exit_address": str(bundle.get("exit_address") or ""),
        "exit_country_code": str(bundle.get("exit_country_code") or "unknown"),
        "channels": [
            {
                "id": str(item.get("id") or ""),
                "title": str(item.get("title") or ""),
                "kind": str(item.get("kind") or ""),
                "engine": str(item.get("engine") or ""),
                "payload": str(item.get("payload") or ""),
            }
            for item in bundle.get("channels", [])
            if isinstance(item, dict) and item.get("ready") and item.get("payload")
        ],
    }


def validate_bundle(document: object) -> dict:
    if not isinstance(document, dict) or document.get("format") != BUNDLE_FORMAT:
        raise CascadeBundleError("Это не SG Cascade bundle")
    rows = document.get("channels")
    if not isinstance(rows, list):
        raise CascadeBundleError("Cascade bundle не содержит список channels")
    by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        channel_id = str(row.get("id") or "").strip()
        payload = str(row.get("payload") or "").strip()
        if channel_id and payload:
            by_id[channel_id] = {
                "id": channel_id,
                "title": str(row.get("title") or channel_id),
                "kind": str(row.get("kind") or ""),
                "engine": str(row.get("engine") or ""),
                "payload": payload,
            }
    expected = {item[0] for item in CHANNEL_SPECS}
    present = expected & set(by_id)
    if not present:
        raise CascadeBundleError("Cascade bundle не содержит ни одного поддерживаемого канала")
    return {
        "format": BUNDLE_FORMAT,
        "created_at": str(document.get("created_at") or ""),
        "exit_name": str(document.get("exit_name") or ""),
        "exit_address": str(document.get("exit_address") or ""),
        "exit_country_code": str(document.get("exit_country_code") or "unknown"),
        "channels": [by_id[key] for key in expected if key in by_id],
        "present": sorted(present),
        "missing": sorted(expected - present),
        "complete": expected <= present,
    }


def dumps_bundle(bundle: dict) -> str:
    return json.dumps(public_bundle(bundle), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
