from __future__ import annotations

import hmac
import json
import os
import secrets
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.config import load_config


CHANNEL_TITLES = {
    "reality_tcp": "Reality TCP",
    "xhttp_reality": "XHTTP Reality",
    "awg31": "AmneziaWG 3.1",
    "mieru": "Mieru",
    "xhttp_tls": "XHTTP TLS",
    "hysteria2": "Hysteria 2",
    "anytls": "AnyTLS",
    "tuic": "TUIC",
    "naiveproxy": "NaiveProxy",
}
SUPPORTED_CHANNEL_IDS = tuple(CHANNEL_TITLES)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _token_path() -> Path:
    explicit = os.getenv("SG_GATEWAY_CASCADE_PEER_TOKEN_PATH", "").strip()
    if explicit:
        return Path(explicit)
    return load_config().data_dir / "cascade-peer-token"


def _state_path() -> Path:
    explicit = os.getenv("SG_GATEWAY_CASCADE_PEER_STATE_PATH", "").strip()
    if explicit:
        return Path(explicit)
    return load_config().data_dir / "cascade-peer-state.json"


def ensure_peer_token() -> str:
    path = _token_path()
    try:
        token = path.read_text(encoding="utf-8").strip()
    except OSError:
        token = ""
    if token:
        return token
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    tmp = path.with_name(path.name + f".tmp-{uuid.uuid4().hex}")
    tmp.write_text(token + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return token


def peer_control_descriptor() -> dict:
    config = load_config()
    address = str(config.public_address or config.host or "").strip()
    if not address:
        return {"url": "", "token": ensure_peer_token()}
    port = int(config.public_port)
    suffix = "" if port in {80, 443} else f":{port}"
    scheme = "http"
    endpoint_host = address
    try:
        from app.security.tls import overview as tls_overview

        tls = tls_overview()
        if bool(tls.get("https_ready")):
            scheme = "https"
            # HTTPS must use the certificate name, never the raw public IP.
            # The IP is still carried separately as Gateway-B identity.
            endpoint_host = str(tls.get("domain") or "").strip() or address
    except Exception:
        scheme = "https" if port == 443 else "http"
    return {
        "url": f"{scheme}://{endpoint_host}{suffix}/cascade/peer-state",
        "token": ensure_peer_token(),
    }


def _clean_channel_list(value: object, *, limit: int | None = None) -> list[str]:
    result: list[str] = []
    if isinstance(value, list):
        for item in value:
            token = str(item or "").strip()
            if token in SUPPORTED_CHANNEL_IDS and token not in result:
                result.append(token)
                if limit is not None and len(result) >= limit:
                    break
    return result


def peer_token_valid(bearer_token: str) -> bool:
    expected = ensure_peer_token()
    supplied = str(bearer_token or "").strip()
    return bool(supplied and hmac.compare_digest(supplied, expected))


def accept_peer_state(document: object, bearer_token: str, *, remote_address: str = "") -> dict:
    if not peer_token_valid(bearer_token):
        raise PermissionError("invalid Cascade peer token")
    if not isinstance(document, dict):
        raise ValueError("Cascade peer state must be an object")
    selected = _clean_channel_list(document.get("selected_channels"), limit=4)
    if len(selected) != 4:
        raise ValueError("Cascade peer state must contain exactly four selected channels")
    priority = [item for item in _clean_channel_list(document.get("priority")) if item in selected]
    priority.extend(item for item in selected if item not in priority)
    active = str(document.get("active_channel") or "").strip()
    if active and active not in selected:
        raise ValueError("active channel is not selected")
    ready = [item for item in _clean_channel_list(document.get("ready_channels")) if item in selected]
    payload = {
        "format": "sg-cascade-peer-state-v1",
        "gateway_a": str(document.get("gateway_a") or "Gateway A").strip() or "Gateway A",
        "gateway_a_address": str(remote_address or document.get("gateway_a_address") or "").strip(),
        "selected_channels": selected,
        "priority": priority,
        "active_channel": active,
        "ready_channels": ready,
        "enabled": bool(document.get("enabled")),
        "reported_at": str(document.get("reported_at") or ""),
        "received_at": _utc_now(),
    }
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{uuid.uuid4().hex}")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return payload


def peer_state_overview(*, live_ttl_seconds: int = 20) -> dict:
    try:
        payload = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    selected = _clean_channel_list(payload.get("selected_channels"), limit=4)
    by_id = CHANNEL_TITLES
    active = str(payload.get("active_channel") or "")
    ready = set(_clean_channel_list(payload.get("ready_channels")))
    rows = [
        {
            "id": channel_id,
            "title": by_id.get(channel_id, channel_id),
            "rank": index + 1,
            "active": channel_id == active,
            "ready": channel_id in ready,
        }
        for index, channel_id in enumerate(selected)
    ]
    received_at = str(payload.get("received_at") or "")
    age_seconds = None
    if received_at:
        try:
            received = datetime.fromisoformat(received_at.replace("Z", "+00:00"))
            if received.tzinfo is None:
                received = received.replace(tzinfo=timezone.utc)
            age_seconds = max(0, int((datetime.now(timezone.utc) - received).total_seconds()))
        except ValueError:
            age_seconds = None
    live = bool(
        selected
        and payload.get("enabled")
        and active in selected
        and age_seconds is not None
        and age_seconds <= max(1, int(live_ttl_seconds))
    )
    return {
        "connected": live,
        "state_received": bool(selected),
        "gateway_a": str(payload.get("gateway_a") or "Gateway A"),
        "gateway_a_address": str(payload.get("gateway_a_address") or ""),
        "selected_channels": selected,
        "active_channel": active,
        "active_title": by_id.get(active, active) if active else "",
        "enabled": bool(payload.get("enabled")),
        "reported_at": str(payload.get("reported_at") or ""),
        "received_at": received_at,
        "age_seconds": age_seconds,
        "channels": rows,
    }


def push_peer_state(cascade_state: dict, *, timeout: float = 3.0) -> dict:
    control = cascade_state.get("peer_control") if isinstance(cascade_state, dict) else None
    if not isinstance(control, dict):
        return {"ok": False, "skipped": True, "message": "peer control is not configured"}
    url = str(control.get("url") or "").strip()
    token = str(control.get("token") or "").strip()
    if not url or not token:
        return {"ok": False, "skipped": True, "message": "peer control is incomplete"}
    selected = _clean_channel_list(cascade_state.get("selected_channels"), limit=4)
    channels = cascade_state.get("channels") if isinstance(cascade_state.get("channels"), list) else []
    ready = [str(item.get("id")) for item in channels if isinstance(item, dict) and item.get("ready")]
    config = load_config()
    body = json.dumps({
        "gateway_a": str(config.server_name or "Gateway A"),
        "gateway_a_address": str(config.public_address or ""),
        "selected_channels": selected,
        "priority": list(cascade_state.get("priority") or selected),
        "active_channel": str(cascade_state.get("active_channel") or ""),
        "ready_channels": ready,
        "enabled": bool(cascade_state.get("enabled")),
        "reported_at": _utc_now(),
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "SG-Gateway-Cascade/23.03",
        },
    )
    candidates = [url]
    if url.startswith("http://"):
        candidates.append("https://" + url[len("http://"):])
    elif url.startswith("https://"):
        candidates.append("http://" + url[len("https://"):])

    last_error: Exception | None = None
    for candidate in candidates:
        request = urllib.request.Request(
            candidate,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "SG-Gateway-Cascade/23.03",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if int(getattr(response, "status", 200)) in range(200, 300):
                    return {"ok": True, "message": "Gateway B state updated", "url": candidate}
                last_error = RuntimeError(f"HTTP {getattr(response, 'status', '?')}")
        except (OSError, urllib.error.URLError, urllib.error.HTTPError) as exc:
            last_error = exc
    return {"ok": False, "message": str(last_error or "Gateway B state update failed")}


def fetch_peer_bundle(control: dict, *, timeout: float = 5.0) -> dict:
    if not isinstance(control, dict):
        raise ValueError("peer control is not configured")
    url = str(control.get("url") or "").strip()
    token = str(control.get("token") or "").strip()
    if not url or not token:
        raise ValueError("peer control is incomplete")
    if url.endswith("/cascade/peer-state"):
        url = url[:-len("/cascade/peer-state")] + "/cascade/peer-bundle"
    else:
        url = url.rstrip("/") + "/cascade/peer-bundle"

    def request_once(candidate: str) -> str:
        request = urllib.request.Request(
            candidate,
            method="GET",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": "SG-Gateway-Cascade/23.03",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = int(getattr(response, "status", 200))
                raw = response.read().decode("utf-8")
                if status not in range(200, 300):
                    raise ValueError(f"Gateway B returned HTTP {status}")
                return raw
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace").strip()
            except Exception:
                detail = ""
            if detail:
                try:
                    payload = json.loads(detail)
                    if isinstance(payload, dict):
                        detail = str(payload.get("error") or payload.get("message") or detail).strip()
                except json.JSONDecodeError:
                    pass
            suffix = f": {detail}" if detail else ""
            raise ValueError(f"Gateway B returned HTTP {exc.code}{suffix}") from exc

    raw = ""
    try:
        raw = request_once(url)
    except ValueError:
        # An HTTP response is authoritative. Never hide a real 4xx/5xx from
        # Gateway B behind a second request using the wrong scheme.
        raise
    except (OSError, UnicodeDecodeError, urllib.error.URLError) as first_error:
        # Scheme fallback is reserved for transport/scheme mismatches only.
        alternate = ""
        if url.startswith("http://"):
            alternate = "https://" + url[len("http://"):]
        elif url.startswith("https://"):
            alternate = "http://" + url[len("https://"):]
        if not alternate:
            raise ValueError(f"Gateway B channel refresh failed: {first_error}") from first_error
        try:
            raw = request_once(alternate)
        except ValueError:
            raise
        except (OSError, UnicodeDecodeError, urllib.error.URLError) as second_error:
            raise ValueError(
                f"Gateway B channel refresh failed: {second_error}"
            ) from second_error

    if not raw:
        raise ValueError("Gateway B channel refresh failed: empty response")
    try:
        document = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Gateway B returned invalid Cascade bundle") from exc
    if not isinstance(document, dict):
        raise ValueError("Gateway B returned invalid Cascade bundle")
    return document
