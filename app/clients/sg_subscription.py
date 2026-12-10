from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from app.clients import exports as client_exports
from app.clients.repository import Client, device_access_tokens, list_devices

SG_SUBSCRIPTION_FORMAT = "sg-subscription"
SG_SUBSCRIPTION_VERSION = 1
SG_ROUTER_SUBSCRIPTION_FORMAT = "sg-router-subscription"
SG_ROUTER_SUBSCRIPTION_VERSION = 1

# SG-Net is an additive extension. Keep the frozen v1 canonical profile set unchanged.
_SGNET_PROFILE_SPEC = ("sgnet", "sgnet", "sgnet", "SG-Net", "sgnet", "uri")

_PROFILE_SPECS = (
    ("xray_reality_tcp", "xray_reality_tcp", "xray-reality-tcp", "VLESS Reality TCP", "vless", "uri"),
    ("xray_xhttp_reality", "xray_xhttp_reality", "xray-xhttp-reality", "VLESS XHTTP Reality", "vless", "uri"),
    ("xray_xhttp_tls", "xray_xhttp_tls", "xray-xhttp-tls", "VLESS XHTTP TLS", "vless", "uri"),
    ("xray_hysteria2", "xray_hysteria2", "hysteria2", "Hysteria 2", "hysteria2", "uri"),
    ("amneziawg", "amneziawg", "amneziawg", "AmneziaWG 2.0", "amneziawg", "config"),
    ("amneziawg3", "amneziawg3", "amneziawg3", "AmneziaWG 3.0", "amneziawg", "config"),
    ("amneziawg31", "amneziawg31", "amneziawg31", "AmneziaWG 3.1", "amneziawg", "config"),
    ("mieru", "mihomo", "mieru", "Mieru", "mieru", "uri"),
    ("anytls", "anytls", "anytls", "AnyTLS", "anytls", "uri"),
    ("tuic", "tuic", "tuic", "TUIC v5", "tuic", "uri"),
    ("naiveproxy", "naiveproxy", "naiveproxy", "NaiveProxy", "naiveproxy", "uri"),
)

_COMPATIBLE_PROFILE_IDS = (
    "xray_reality_tcp",
    "xray_xhttp_reality",
    "xray_xhttp_tls",
    "xray_hysteria2",
    "mieru",
    "anytls",
    "tuic",
    "naiveproxy",
    "sgnet",
)

_COMPACT_PROFILE_NAMES = {
    "xray_reality_tcp": "VLESS",
    "xray_xhttp_reality": "XHTTP",
    "xray_xhttp_tls": "XHTTP-TLS",
    "xray_hysteria2": "HYSTERIA2",
    "amneziawg": "AWG",
    "amneziawg3": "AWG3",
    "amneziawg31": "AWG31",
    "mieru": "MIERU",
    "anytls": "ANYTLS",
    "tuic": "TUIC",
    "naiveproxy": "NAIVE",
    "sgnet": "SG-NET",
}


def _compact_profile_name(profile_id: str, fallback: str) -> str:
    return _COMPACT_PROFILE_NAMES.get(str(profile_id or ""), str(fallback or "").strip())


def canonical_profile_ids() -> tuple[str, ...]:
    return tuple(item[0] for item in _PROFILE_SPECS)


def compatible_profile_ids() -> tuple[str, ...]:
    """Return the exact SG Client-compatible subscription profile contract."""
    return _COMPATIBLE_PROFILE_IDS


def protocol_ready(client: Client, kind: str, device=None, *, xray_state=None) -> bool:
    """Preserve the public subscription hook while resolving live export registration."""
    return client_exports.protocol_ready(
        client,
        kind,
        device,
        xray_state=xray_state,
    )


def build_protocol_export(client: Client, kind: str, device=None):
    """Preserve the public subscription hook while resolving live export registration."""
    return client_exports.build_protocol_export(client, kind, device)


def _canonical_uri(profile_id: str, value: str) -> str:
    clean = str(value or "").strip()
    if not clean or profile_id not in {"anytls", "tuic"}:
        return clean
    parts = urlsplit(clean)
    first: dict[str, str] = {}
    for key, item in parse_qsl(parts.query, keep_blank_values=True):
        if key not in first:
            first[key] = item
    allowed = (
        ("security", "sni", "alpn", "fp", "type", "insecure")
        if profile_id == "anytls"
        else ("congestion_control", "udp_relay_mode", "alpn", "sni")
    )
    query = urlencode([(key, first[key]) for key in allowed if key in first])
    return urlunsplit((parts.scheme, parts.netloc, "/", query, parts.fragment))


def _subscription_device_name(device: dict) -> str:
    if device.get("primary"):
        return ""
    return str(device.get("name") or "").strip()


def _profile_entry(client: Client, device, spec: tuple[str, ...]) -> dict:
    profile_id, _, export_kind, name, protocol, payload_kind = spec
    is_primary = bool(getattr(device, "is_primary", True))
    device_name = "" if is_primary else str(getattr(device, "name", "") or "").strip()
    # Display identity is the client plus optional device. Protocol identity
    # is retained separately in entry["id"] and entry["protocol"].
    display_name = " · ".join(
        part for part in (str(client.name or "").strip(), device_name) if part
    )
    entry = {
        "id": profile_id,
        "name": display_name,
        "protocol": protocol,
        "format": payload_kind,
        "ready": False,
    }
    try:
        if not protocol_ready(client, export_kind, device):
            return entry
        export = build_protocol_export(client, export_kind, device)
        if not export.body:
            return entry
    except Exception:  # noqa: BLE001 - one broken export must not break the whole feed
        return entry
    entry["ready"] = True
    entry["media_type"] = export.media_type
    if payload_kind == "uri":
        entry["uri"] = _canonical_uri(profile_id, export.body)
    else:
        entry["config"] = export.body
    return entry


def build_sg_subscription_document(client: Client) -> dict:
    devices = []
    total_assigned = 0
    total_ready = 0
    for device in list_devices(client.id):
        assigned = set(device_access_tokens(device.id))
        profiles = []
        for spec in (*_PROFILE_SPECS, *([_SGNET_PROFILE_SPEC] if "sgnet" in assigned else [])):
            if spec[1] not in assigned:
                continue
            profile = _profile_entry(client, device, spec)
            profiles.append(profile)
            total_assigned += 1
            if profile["ready"]:
                total_ready += 1
        is_primary = bool(device.is_primary)
        devices.append({
            "id": device.id,
            "name": "" if is_primary else str(device.name or "").strip(),
            "primary": is_primary,
            "enabled": bool(device.enabled),
            "expires_at": device.expires_at,
            "profiles": profiles,
        })
    return {
        "format": SG_SUBSCRIPTION_FORMAT,
        "version": SG_SUBSCRIPTION_VERSION,
        "scope": "client",
        "client": {
            "id": client.id,
            "name": client.name,
            "enabled": bool(client.enabled),
            "expires_at": client.expires_at,
        },
        "summary": {
            "devices": len(devices),
            "profiles_assigned": total_assigned,
            "profiles_ready": total_ready,
        },
        "devices": devices,
    }


def build_sg_device_subscription_document(client: Client, device_id: int) -> dict | None:
    document = build_sg_subscription_document(client)
    device = next(
        (item for item in document["devices"] if int(item.get("id") or 0) == int(device_id)),
        None,
    )
    if device is None or not device.get("enabled"):
        return None
    profiles = list(device.get("profiles", []))
    ready = sum(1 for item in profiles if item.get("ready"))
    result = dict(document)
    result["scope"] = "device"
    result["devices"] = [device]
    result["summary"] = {
        "devices": 1,
        "profiles_assigned": len(profiles),
        "profiles_ready": ready,
    }
    return result


def build_router_subscription_document(client: Client, device_id: int) -> dict | None:
    """Build the small device-scoped JSON contract used by router subscriptions."""
    document = build_sg_subscription_document(client)
    device = next(
        (item for item in document["devices"] if int(item.get("id") or 0) == int(device_id)),
        None,
    )
    if device is None or not device.get("enabled"):
        return None

    profiles = []
    for profile in device.get("profiles", []):
        if not profile.get("ready"):
            continue
        payload_type = str(profile.get("format") or "")
        value = str(profile.get("uri") or profile.get("config") or "")
        if payload_type not in {"uri", "config"} or not value:
            continue
        profiles.append({
            "id": str(profile.get("id") or ""),
            "name": str(profile.get("name") or ""),
            "protocol": str(profile.get("protocol") or ""),
            "type": payload_type,
            "value": value,
        })

    return {
        "format": SG_ROUTER_SUBSCRIPTION_FORMAT,
        "version": SG_ROUTER_SUBSCRIPTION_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "scope": "device",
        "client": {
            "id": client.id,
            "name": client.name,
        },
        "device": {
            "id": int(device.get("id") or 0),
            "name": _subscription_device_name(device),
            "primary": bool(device.get("primary")),
            "expires_at": device.get("expires_at"),
        },
        "summary": {
            "profiles": len(profiles),
        },
        "profiles": profiles,
    }


def build_keenetic_subscription_body(client: Client, device_id: int) -> str:
    """Return the plain VLESS feed consumed by Xkeen UI on Keenetic."""
    document = build_router_subscription_document(client, device_id)
    if document is None:
        return ""
    links = [
        str(profile.get("value") or "").strip()
        for profile in document.get("profiles", [])
        if profile.get("protocol") == "vless"
        and profile.get("type") == "uri"
        and str(profile.get("value") or "").strip().startswith("vless://")
    ]
    return "\n".join(links) + ("\n" if links else "")


def _base_profile_name(profile: dict, device: dict) -> str:
    profile_id = str(profile.get("id") or "")
    name = _compact_profile_name(
        profile_id,
        str(profile.get("name") or profile_id or "PROFILE"),
    )
    device_name = _subscription_device_name(device)
    prefix = f"{device_name}-" if device_name else ""
    if prefix and name.startswith(prefix):
        return name[len(prefix):]
    return name


def _subscription_label(client_name: str, device: dict, profile_name: str) -> str:
    parts = [str(client_name or "").strip()]
    device_name = _subscription_device_name(device)
    if device_name:
        parts.append(device_name)
    return "-".join(part for part in parts if part)


def _with_fragment(uri: str, label: str) -> str:
    parts = urlsplit(str(uri or "").strip())
    if not parts.scheme:
        return str(uri or "").strip()
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, quote(label, safe="")))


def _config_device_label(client_name: str, device: dict) -> str:
    parts = [str(client_name or "").strip()]
    device_name = _subscription_device_name(device)
    if device_name:
        parts.append(device_name)
    return " · ".join(part for part in parts if part)


def _config_marker(profile: dict, device: dict, client_name: str) -> str:
    raw = str(profile.get("config") or "").encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    visible_name = _config_device_label(client_name, device)
    metadata = {
        "profile": profile.get("id"),
        "name": visible_name,
        "device_id": device.get("id"),
        "device": _config_device_label(client_name, device),
        "encoding": "base64url",
        "data": encoded,
    }
    return "# SG-CONFIG " + json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))


def _ready_uri_lines(document: dict) -> list[str]:
    client_name = str((document.get("client") or {}).get("name") or "SG")
    allowed = set(compatible_profile_ids())
    lines: list[str] = []
    for device in document.get("devices", []):
        for profile in device.get("profiles", []):
            if (
                profile.get("id") not in allowed
                or not profile.get("ready")
                or profile.get("format") != "uri"
                or not profile.get("uri")
            ):
                continue
            label = _subscription_label(
                client_name,
                device,
                _base_profile_name(profile, device),
            )
            lines.append(_with_fragment(str(profile["uri"]), label))
    return lines


def build_compatible_subscription_body(client: Client, *, document: dict | None = None) -> str:
    """Return the URI-only compatible Base64 subscription transport."""
    if document is None:
        document = build_sg_subscription_document(client)
    lines = _ready_uri_lines(document)
    decoded = "\n".join(lines)
    if decoded:
        decoded += "\n"
    return base64.b64encode(decoded.encode("utf-8")).decode("ascii")


def build_compatible_device_subscription_body(client: Client, device_id: int, *, document: dict | None = None) -> str:
    if document is None:
        document = build_sg_device_subscription_document(client, device_id)
    if document is None:
        return ""
    lines = _ready_uri_lines(document)
    decoded = "\n".join(lines)
    if decoded:
        decoded += "\n"
    return base64.b64encode(decoded.encode("utf-8")).decode("ascii")


def build_sg_subscription_text(client: Client, *, document: dict | None = None) -> str:
    """Build the SG v1 human-readable envelope with URI and SG-CONFIG records."""
    if document is None:
        document = build_sg_subscription_document(client)
    summary = document["summary"]
    lines = [
        "# SG-SUBSCRIPTION/1",
        "# scope=client",
        f"# client-name={client.name}",
        f"# devices={summary['devices']}",
        f"# profiles-assigned={summary['profiles_assigned']}",
        f"# profiles-ready={summary['profiles_ready']}",
    ]

    for device in document["devices"]:
        lines.append(
            "# SG-DEVICE "
            + json.dumps(
                {
                    "id": device.get("id"),
                    "name": _subscription_device_name(device),
                    "primary": bool(device.get("primary")),
                    "enabled": bool(device.get("enabled")),
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        for profile in device.get("profiles", []):
            if not profile.get("ready"):
                continue
            if profile.get("format") == "uri" and profile.get("uri"):
                label = _subscription_label(
                    client.name,
                    device,
                    _base_profile_name(profile, device),
                )
                lines.append(_with_fragment(str(profile["uri"]), label))
            elif profile.get("format") == "config" and profile.get("config"):
                lines.append(_config_marker(profile, device, client.name))

    return "\n".join(lines) + "\n"


def build_sg_device_subscription_text(client: Client, device_id: int, *, document: dict | None = None) -> str:
    if document is None:
        document = build_sg_device_subscription_document(client, device_id)
    if document is None:
        return ""
    summary = document["summary"]
    lines = [
        "# SG-SUBSCRIPTION/1",
        "# scope=device",
        f"# client-name={client.name}",
        f"# devices={summary['devices']}",
        f"# profiles-assigned={summary['profiles_assigned']}",
        f"# profiles-ready={summary['profiles_ready']}",
    ]
    for device in document["devices"]:
        lines.append(
            "# SG-DEVICE "
            + json.dumps(
                {
                    "id": device.get("id"),
                    "name": _subscription_device_name(device),
                    "primary": bool(device.get("primary")),
                    "enabled": bool(device.get("enabled")),
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        for profile in device.get("profiles", []):
            if not profile.get("ready"):
                continue
            if profile.get("format") == "uri" and profile.get("uri"):
                label = _subscription_label(
                    client.name,
                    device,
                    _base_profile_name(profile, device),
                )
                lines.append(_with_fragment(str(profile["uri"]), label))
            elif profile.get("format") == "config" and profile.get("config"):
                lines.append(_config_marker(profile, device, client.name))
    return "\n".join(lines) + "\n"
