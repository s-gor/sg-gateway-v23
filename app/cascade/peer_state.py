from __future__ import annotations

import hmac
import http.client
import ipaddress
import json
import os
import socket
import ssl
import threading
import secrets
import urllib.error
import urllib.request
from urllib.parse import urlsplit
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
STATUS_PATH = "/cascade/peer-status"
_STATUS_LOCK = threading.Lock()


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


class _NoPeerRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward bearer tokens to an unverified redirect destination."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, "Cascade peer redirects are forbidden", headers, fp
        )


def _https_peer_url(value: str) -> str:
    url = str(value or "").strip()
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.fragment
    ):
        raise ValueError("Cascade management requires HTTPS; HTTP token transfer is forbidden")
    return url


def _peer_open(request: urllib.request.Request, *, timeout: float):
    opener = urllib.request.build_opener(_NoPeerRedirect)
    return opener.open(request, timeout=timeout)


def peer_control_descriptor() -> dict:
    # Do not advertise a bearer-token endpoint until HTTPS and its
    # certificate-bound domain are configured. The data plane is separate.
    config = load_config()
    address = str(config.public_address or config.host or "").strip()
    if not address:
        return {"url": "", "token": ""}
    try:
        from app.security.tls import overview as tls_overview
        tls = tls_overview()
    except Exception:
        return {"url": "", "token": ""}
    if not bool(tls.get("https_ready")):
        return {"url": "", "token": ""}
    domain = str(tls.get("domain") or "").strip()
    if not domain:
        return {"url": "", "token": ""}
    port = int(config.public_port)
    suffix = "" if port == 443 else f":{port}"
    url = _https_peer_url(f"https://{domain}{suffix}/cascade/peer-state")
    return {"url": url, "token": ensure_peer_token()}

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


def _status_url(value: object) -> str:
    """Only allow the narrow read-only HTTPS status endpoint."""
    try:
        url = _https_peer_url(str(value or ""))
        parts = urlsplit(url)
        if parts.path != STATUS_PATH or parts.query or parts.port == 0:
            return ""
        return url
    except (ValueError, TypeError):
        return ""


def _public_peer_ip(value: object) -> str:
    try:
        ip = ipaddress.ip_address(str(value or ""))
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback:
            return ""
        return str(ip)
    except ValueError:
        return ""


def _status_descriptor() -> str:
    # Called only for an event, never by the forwarding process.
    try:
        from app.security.tls import overview as tls_overview
        tls = tls_overview()
        if not tls.get("https_ready"):
            return ""
        domain = str(tls.get("domain") or "")
        port = int(tls.get("public_port") or load_config().public_port)
        suffix = "" if port == 443 else f":{port}"
        return _status_url(f"https://{domain}{suffix}{STATUS_PATH}")
    except Exception:
        return ""


def _normalize_peer_document(document: object, *, remote_address: str = "") -> dict:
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
        "sync_mode": "event" if document.get("sync_mode") == "event" else "heartbeat",
        # Never connect back to an address chosen from an unverified JSON field.
        "status_url": _status_url(document.get("status_url")),
        "status_ip": _public_peer_ip(remote_address),
    }
    return payload


def accept_peer_state(document: object, bearer_token: str, *, remote_address: str = "") -> dict:
    if not peer_token_valid(bearer_token):
        raise PermissionError("invalid Cascade peer token")
    payload = _normalize_peer_document(document, remote_address=remote_address)
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{uuid.uuid4().hex}")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return payload


def _read_peer_snapshot() -> dict:
    try:
        payload = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        payload = {}
    return payload if isinstance(payload, dict) else {}


def _peer_view(payload: dict, *, live_ttl_seconds: int = 45,
               verified: bool = False, verification_failed: bool = False) -> dict:
    selected = _clean_channel_list(payload.get("selected_channels"), limit=4)
    by_id = CHANNEL_TITLES
    active = str(payload.get("active_channel") or "")
    ready = set(_clean_channel_list(payload.get("ready_channels")))
    rows = [
        {
            "id": channel_id,
            "title": by_id.get(channel_id, channel_id),
            "rank": index + 1,
            "active": bool(payload.get("enabled")) and channel_id == active,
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
    event_mode = payload.get("sync_mode") == "event"
    reported_enabled = bool(selected and payload.get("enabled") and active in selected)
    # A recorded event is not a continuous liveness assertion. Legacy A still
    # uses its original heartbeat expiry; event A never expires by age alone.
    live = reported_enabled and (
        event_mode or (age_seconds is not None and age_seconds <= max(1, int(live_ttl_seconds)))
    )
    if verification_failed:
        status_label = "статус не подтверждён"
    elif verified:
        status_label = "включён · проверен" if live else "выключен · проверен"
    elif event_mode:
        status_label = "включён · последний статус" if live else "выключен · последний статус"
    else:
        status_label = "подключён" if live else ("нет связи" if selected else "ожидание")
    for row in rows:
        row["active"] = bool(live and row["id"] == active)
    return {
        "connected": live,
        "verified": verified,
        "event_mode": event_mode,
        "status_label": status_label,
        "active_label": "Последний активный" if event_mode and not verified else "Активный",
        "age_label": "Проверка статуса" if verified else "Последнее сообщение",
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


def peer_state_overview(*, live_ttl_seconds: int = 45) -> dict:
    return _peer_view(_read_peer_snapshot(), live_ttl_seconds=live_ttl_seconds)


def _fetch_status_at_peer(url: str, address: str, token: str, *, timeout: float = 3.0) -> dict:
    """Connect only to the observed public IP; verify the advertised HTTPS hostname.
    No DNS redirection, proxy environment, redirect following or unbounded response.
    """
    parts = urlsplit(_status_url(url))
    ip = _public_peer_ip(address)
    if not parts.hostname or not ip:
        raise ValueError("Invalid Cascade status endpoint")
    conn = http.client.HTTPSConnection(parts.hostname, parts.port or 443,
                                       timeout=timeout, context=ssl.create_default_context())
    # HTTPSConnection still uses the original hostname for TLS SNI and verification.
    conn._create_connection = lambda _address, *args, **kwargs: socket.create_connection(
        (ip, parts.port or 443), *args, **kwargs)
    try:
        conn.request("GET", STATUS_PATH, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json",
            "Connection": "close", "User-Agent": "SG-Gateway-Cascade/23.07",
        })
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Gateway A status is unavailable")
        raw = response.read(32769)
        if len(raw) > 32768:
            raise ValueError("Gateway A status is too large")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("Invalid Gateway A status")
        return result
    finally:
        conn.close()


def refresh_peer_view() -> dict:
    """Only called by the authenticated Gateway B page while it is visible."""
    snapshot = _read_peer_snapshot()
    if snapshot.get("sync_mode") != "event":
        return _peer_view(snapshot)
    url = _status_url(snapshot.get("status_url"))
    address = _public_peer_ip(snapshot.get("status_ip"))
    if not url or not address:
        return _peer_view(snapshot)
    if not _STATUS_LOCK.acquire(blocking=False):
        return _peer_view(snapshot)
    try:
        document = _fetch_status_at_peer(url, address, ensure_peer_token())
        if document.get("sync_mode") != "event":
            raise ValueError("Unexpected status format")
        current = _normalize_peer_document(document, remote_address=address)
        # No writes or polling daemon. A newer event is authoritative.
        latest = _read_peer_snapshot()
        if latest.get("received_at") != snapshot.get("received_at"):
            return _peer_view(latest)
        return _peer_view(current, verified=True)
    except (OSError, ValueError, http.client.HTTPException):
        return _peer_view(_read_peer_snapshot(), verification_failed=True)
    finally:
        _STATUS_LOCK.release()


def local_status_document(cascade_state: dict) -> dict:
    selected = _clean_channel_list(cascade_state.get("selected_channels"), limit=4)
    channels = cascade_state.get("channels") if isinstance(cascade_state.get("channels"), list) else []
    ready = [str(item.get("id")) for item in channels if isinstance(item, dict) and item.get("ready")]
    config = load_config()
    from app.config import _runtime_env_value
    return {
        "gateway_a": str(os.getenv("SG_GATEWAY_SERVER_NAME") or _runtime_env_value("SG_GATEWAY_SERVER_NAME") or config.server_name or "Gateway A"),
        "gateway_a_address": str(config.public_address or _runtime_env_value("SG_GATEWAY_PUBLIC_ADDRESS") or ""),
        "selected_channels": selected,
        "priority": list(cascade_state.get("priority") or selected),
        "active_channel": str(cascade_state.get("active_channel") or "") if cascade_state.get("enabled") else "",
        "ready_channels": ready,
        "enabled": bool(cascade_state.get("enabled")),
        "reported_at": _utc_now(),
        "sync_mode": "event",
    }


def authorized_local_status(cascade_state: dict, bearer_token: str) -> dict:
    control = cascade_state.get("peer_control")
    expected = str(control.get("token") or "") if isinstance(control, dict) else ""
    if (cascade_state.get("role") != "client" or not expected or not bearer_token
            or not hmac.compare_digest(expected, bearer_token)):
        raise PermissionError("invalid Cascade status token")
    document = local_status_document(cascade_state)
    # Verify the local service, not just the saved enable flag. No data probe.
    if document["enabled"]:
        import subprocess
        try:
            active = subprocess.run(
                ["systemctl", "is-active", "--quiet", "sg-gateway-cascade.service"],
                capture_output=True, timeout=2, check=False,
            ).returncode == 0
        except (OSError, subprocess.SubprocessError):
            active = False
        if not active:
            document["enabled"] = False
            document["active_channel"] = ""
    return document


def push_peer_state(cascade_state: dict, *, timeout: float = 3.0) -> dict:
    control = cascade_state.get("peer_control") if isinstance(cascade_state, dict) else None
    if not isinstance(control, dict):
        return {"ok": False, "skipped": True, "message": "peer control is not configured"}
    url = str(control.get("url") or "").strip()
    token = str(control.get("token") or "").strip()
    if not url or not token:
        return {"ok": False, "skipped": True, "message": "peer control is incomplete"}
    try:
        url = _https_peer_url(url)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    document = local_status_document(cascade_state)
    document["status_url"] = _status_descriptor()
    body = json.dumps(document, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "SG-Gateway-Cascade/23.07",
        },
    )
    try:
        with _peer_open(request, timeout=timeout) as response:
            if 200 <= int(getattr(response, "status", 200)) < 300:
                return {"ok": True, "message": "Gateway B state updated", "url": url}
            return {"ok": False, "message": "Gateway B rejected peer state"}
    except (OSError, urllib.error.URLError, urllib.error.HTTPError) as exc:
        return {"ok": False, "message": str(exc)}

def fetch_peer_bundle(control: dict, *, timeout: float = 5.0) -> dict:
    if not isinstance(control, dict):
        raise ValueError("peer control is not configured")
    url = str(control.get("url") or "").strip()
    token = str(control.get("token") or "").strip()
    if not url or not token:
        raise ValueError("peer control is incomplete")
    url = _https_peer_url(url)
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
                "User-Agent": "SG-Gateway-Cascade/23.07",
            },
        )
        try:
            with _peer_open(request, timeout=timeout) as response:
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

    try:
        raw = request_once(url)
    except ValueError:
        raise
    except (OSError, UnicodeDecodeError, urllib.error.URLError) as exc:
        raise ValueError(f"Gateway B channel refresh failed: {exc}") from exc

    if not raw:
        raise ValueError("Gateway B channel refresh failed: empty response")
    try:
        document = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Gateway B returned invalid Cascade bundle") from exc
    if not isinstance(document, dict):
        raise ValueError("Gateway B returned invalid Cascade bundle")
    return document
