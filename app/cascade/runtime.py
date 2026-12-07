from __future__ import annotations

import json
import logging
import os
import shutil
import socket
import subprocess
import tempfile
import threading
from functools import wraps
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.cascade.bundle import CHANNEL_SPECS, CascadeBundleError, validate_bundle


class CascadeError(RuntimeError):
    pass


# Serialize state mutations in the single Waitress panel process. Hostd reads
# the published state while applying runtime changes; it must not take this lock.
_mutation_lock = threading.RLock()


def _serialized_mutation(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not _mutation_lock.acquire(blocking=False):
            raise CascadeError("Другая операция Cascade выполняется. Дождитесь её завершения.")
        try:
            return fn(*args, **kwargs)
        finally:
            _mutation_lock.release()
    return wrapped


CASCADE_CORE_TAG = "cascade-core"
CASCADE_ROUTING_TAGS = {"cascade4", "cascade6"}
_ALLOWED_PROTOCOLS = {"vless"}


def state_path() -> Path:
    explicit = os.getenv("SG_GATEWAY_CASCADE_STATE_PATH", "").strip()
    if explicit:
        return Path(explicit)
    from app.config import load_config

    return load_config().data_dir / "cascade.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_state() -> dict:
    try:
        payload = json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _atomic_write_json(path: Path, payload: dict, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp-{uuid.uuid4().hex}")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def _clone(value: object) -> object:
    return json.loads(json.dumps(value))


def normalize_outbound(document: object) -> dict:
    """Validate a Gateway-B Xray outbound and reserve the SG Cascade tag.

    23.02 deliberately starts with VLESS because Gateway A must have one
    deterministic, testable server-to-server transport before more protocols
    are added. The complete outbound settings remain Xray-native, so Reality,
    TLS and transport parameters are preserved rather than re-invented here.
    """
    if not isinstance(document, dict):
        raise CascadeError("Cascade outbound должен быть JSON-объектом")

    result = _clone(document)
    assert isinstance(result, dict)
    protocol = str(result.get("protocol") or "").strip().lower()
    if protocol not in _ALLOWED_PROTOCOLS:
        raise CascadeError("Cascade 23.02 пока поддерживает только VLESS outbound")

    settings = result.get("settings")
    if not isinstance(settings, dict):
        raise CascadeError("Cascade VLESS outbound не содержит settings")
    vnext = settings.get("vnext")
    if not isinstance(vnext, list) or not vnext or not isinstance(vnext[0], dict):
        raise CascadeError("Cascade VLESS outbound не содержит vnext")

    peer = vnext[0]
    address = str(peer.get("address") or "").strip()
    try:
        port = int(peer.get("port") or 0)
    except (TypeError, ValueError) as exc:
        raise CascadeError("Cascade VLESS outbound содержит неверный port") from exc
    users = peer.get("users")
    if not address or port < 1 or port > 65535:
        raise CascadeError("Cascade VLESS outbound содержит неверный endpoint")
    if not isinstance(users, list) or not users or not isinstance(users[0], dict):
        raise CascadeError("Cascade VLESS outbound не содержит пользователя")
    if not str(users[0].get("id") or "").strip():
        raise CascadeError("Cascade VLESS outbound не содержит UUID")

    # A cascade outbound is an egress only. Never accept fields that can alter
    # the local Gateway-A routing graph.
    for forbidden in ("routing", "inbounds", "dns"):
        result.pop(forbidden, None)
    result["tag"] = CASCADE_CORE_TAG
    return result



CHANNEL_IDS = tuple(item[0] for item in CHANNEL_SPECS)
DEFAULT_PRIORITY = ["awg31", "reality_tcp", "xhttp_reality", "mieru"] + [
    item for item in CHANNEL_IDS
    if item not in {"awg31", "reality_tcp", "xhttp_reality", "mieru"}
]


def _selected_channel_ids(state: dict | None = None) -> list[str]:
    payload = state if isinstance(state, dict) else _read_state()
    raw = payload.get("selected_channels") if isinstance(payload, dict) else None
    cleaned = []
    if isinstance(raw, list):
        for item in raw:
            token = str(item or "").strip()
            if token in CHANNEL_IDS and token not in cleaned:
                cleaned.append(token)
    if cleaned:
        return cleaned
    channels = _channel_map(payload)
    configured = [item for item in DEFAULT_PRIORITY if item in channels]
    return configured[:4] or list(DEFAULT_PRIORITY[:4])
XRAY_ROUTABLE_CHANNELS = {"reality_tcp", "xhttp_reality"}
SIDECAR_SOCKS_PORT = 10490
VALID_MODES = {"auto", "manual", "priority"}
VALID_ROLES = {"client", "exit"}


def _channel_map(state: dict | None = None) -> dict[str, dict]:
    payload = state if isinstance(state, dict) else _read_state()
    raw = payload.get("channels")
    return raw if isinstance(raw, dict) else {}


def _choose_active_channel(state: dict) -> str:
    channels = _channel_map(state)
    ready = {
        key for key, value in channels.items()
        if isinstance(value, dict) and value.get("ready")
    }
    if not ready:
        return ""
    mode = str(state.get("mode") or "auto")
    selected = _selected_channel_ids(state)
    if mode == "manual":
        manual = str(state.get("manual_channel") or "")
        return manual if manual in ready and manual in selected else ""
    priority = state.get("priority")
    order = [item for item in priority if item in selected] if isinstance(priority, list) else selected
    return next((str(item) for item in order if str(item) in ready), "")


def _service_action(action: str, *, required: bool) -> None:
    unit = Path("/etc/systemd/system/sg-gateway-cascade.service")
    if not unit.exists():
        if required and os.getenv("SG_GATEWAY_CASCADE_REQUIRE_SERVICE", "") == "1":
            raise CascadeError("Служба sg-gateway-cascade.service не установлена")
        return
    from app.hostd.client import run_hostd_command

    result = run_hostd_command(f"cascade.service.{action}", timeout=60)
    if result.status != "ok" and required:
        raise CascadeError(result.message or f"Cascade service {action} failed")


def _refresh_xray_runtime_root() -> None:
    """Root-only rebuild of the live Xray config with current Cascade state."""
    from app.routing.runtime import (
        atomic_write_json,
        build_full_config,
        restart_xray,
        service_is_active,
        xray_config_path,
        xray_test_config,
    )

    target = xray_config_path()
    try:
        old = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else None
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise CascadeError(f"Рабочий Xray config не читается: {exc}") from exc
    if old is None:
        return

    candidate = build_full_config(base_config=old)
    status, message = xray_test_config(candidate)
    if status == "error":
        raise CascadeError(message)

    was_active = service_is_active()
    # REALITY, XHTTP and Mieru share the same local SOCKS endpoint. If their
    # routing JSON is identical, the already running Xray needs no restart.
    if was_active and candidate == old:
        return
    from app.cascade.service_control import prepare_planned_restart
    try:
        atomic_write_json(target, candidate, 0o600)
        if was_active:
            prepare_planned_restart("xray.service")
            restart_status, restart_message = restart_xray(required=True)
            if restart_status == "error":
                raise CascadeError(restart_message)
    except Exception as exc:
        try:
            atomic_write_json(target, old, 0o600)
            if was_active:
                prepare_planned_restart("xray.service")
                restart_xray(required=False)
        finally:
            if isinstance(exc, CascadeError):
                raise
            raise CascadeError(str(exc)) from exc


def _refresh_xray_runtime() -> None:
    """Refresh Xray through the privileged host helper from the web process."""
    if os.geteuid() == 0:
        _refresh_xray_runtime_root()
        return

    from app.hostd.client import run_hostd_command

    result = run_hostd_command("cascade.xray.refresh", timeout=180)
    if result.status != "ok":
        raise CascadeError(
            result.message or "Не удалось применить Cascade в Xray через sg-hostd"
        )


def _refresh_ingress_runtime() -> None:
    """Refresh Mihomo, sing-box and transparent AWG ingress through hostd."""
    from app.hostd.client import run_hostd_command

    result = run_hostd_command("cascade.ingress.refresh", timeout=300)
    if result.status != "ok":
        raise CascadeError(
            result.message or "Не удалось применить Cascade для всех входящих протоколов"
        )


def _routing_uses_cascade() -> bool:
    from app.routing.runtime import managed_routing_path

    path = managed_routing_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return False
    routing = payload.get("routing") if isinstance(payload, dict) else None
    rules = routing.get("rules") if isinstance(routing, dict) else None
    if not isinstance(rules, list):
        return False
    return any(
        isinstance(rule, dict)
        and str(rule.get("outboundTag") or "").strip().lower() in CASCADE_ROUTING_TAGS
        for rule in rules
    )


@_serialized_mutation
def set_role(role: str) -> dict:
    selected = str(role or "").strip().lower()
    if selected not in VALID_ROLES:
        raise CascadeError("Неизвестная роль Cascade")
    payload = _read_state()
    configured = bool(_channel_map(payload)) or bool(payload.get("outbound"))
    current = str(payload.get("role") or "").strip().lower()
    if configured and current and current != selected:
        raise CascadeError("Сначала удалите текущую конфигурацию Cascade перед сменой роли")
    payload["format"] = str(payload.get("format") or "sg-cascade-state-v2")
    payload["role"] = selected
    payload["updated_at"] = _utc_now()
    _atomic_write_json(state_path(), payload, 0o600)
    return overview()


@_serialized_mutation
def clear_role() -> dict:
    payload = _read_state()
    if bool(_channel_map(payload)) or bool(payload.get("outbound")):
        raise CascadeError("Сначала удалите текущую конфигурацию Cascade")
    path = state_path()
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    return overview()


@_serialized_mutation
def import_bundle(document: object, *, name: str = "Gateway B", ipv4_ready: bool = True, ipv6_ready: bool = False) -> dict:
    try:
        parsed = validate_bundle(document)
    except CascadeBundleError as exc:
        raise CascadeError(str(exc)) from exc
    rows = {str(item["id"]): dict(item) for item in parsed["channels"]}
    selected_ids = list(parsed.get("selected_channels") or rows.keys())[:4]
    selected_set = set(selected_ids)
    channels = {}
    for channel_id, title, kind, engine in CHANNEL_SPECS:
        row = rows.get(channel_id)
        if row is None:
            continue
        channels[channel_id] = {
            "id": channel_id,
            "title": title,
            "kind": kind,
            "engine": engine,
            "payload": str(row.get("payload") or "") if row else "",
            "status": "unchecked" if row else "missing",
            "ready": False,
            "routable": True,
            "last_test": {},
        }
    payload = {
        "format": "sg-cascade-state-v2",
        "role": "client",
        "enabled": False,
        "name": str(name or parsed.get("exit_name") or "Gateway B").strip() or "Gateway B",
        "peer_address": str(parsed.get("exit_address") or ""),
        "peer_country_code": str(parsed.get("exit_country_code") or "unknown"),
        "peer_name": str(parsed.get("exit_name") or ""),
        "mode": "priority",
        "selected_channels": selected_ids,
        "priority": list(selected_ids),
        "manual_channel": "",
        "active_channel": "",
        "bundle_created_at": str(parsed.get("created_at") or ""),
        "bundle_complete": bool(parsed.get("complete")),
        "peer_control": dict(parsed.get("peer_control") or {}),
        "channels": channels,
        "requested_families": {"ipv4": bool(ipv4_ready), "ipv6": bool(ipv6_ready)},
        "families": {"ipv4": False, "ipv6": False},
        "last_test": {},
        "updated_at": _utc_now(),
    }
    _atomic_write_json(state_path(), payload, 0o600)
    return overview()


@_serialized_mutation
def refresh_from_bundle(document: object) -> dict:
    try:
        parsed = validate_bundle(document)
    except CascadeBundleError as exc:
        raise CascadeError(str(exc)) from exc

    payload = _read_state()
    if str(payload.get("role") or "").strip().lower() != "client":
        raise CascadeError("Обновление каналов доступно только на Gateway A")

    before = _clone(payload)
    previous = _channel_map(payload)
    rows = {str(item["id"]): dict(item) for item in parsed["channels"]}
    channels: dict[str, dict] = {}
    for channel_id, title, kind, engine in CHANNEL_SPECS:
        row = rows.get(channel_id)
        if row is None:
            continue
        new_payload = str(row.get("payload") or "")
        old = previous.get(channel_id) if isinstance(previous.get(channel_id), dict) else {}
        same_payload = bool(old) and str(old.get("payload") or "") == new_payload
        channels[channel_id] = {
            "id": channel_id,
            "title": title,
            "kind": kind,
            "engine": engine,
            "payload": new_payload,
            "status": str(old.get("status") or "unchecked") if same_payload else "unchecked",
            "ready": bool(old.get("ready")) if same_payload else False,
            "routable": True,
            "last_test": dict(old.get("last_test") or {}) if same_payload and isinstance(old.get("last_test"), dict) else {},
        }

    available = list(channels)
    selected = [item for item in _selected_channel_ids(payload) if item in channels]
    for item in list(parsed.get("selected_channels") or []):
        token = str(item or "").strip()
        if token in channels and token not in selected:
            selected.append(token)
        if len(selected) >= 4:
            break
    for token in available:
        if token not in selected:
            selected.append(token)
        if len(selected) >= 4:
            break
    selected = selected[:4]

    payload["channels"] = channels
    payload["selected_channels"] = selected
    priority = [item for item in list(payload.get("priority") or []) if item in selected]
    priority.extend(item for item in selected if item not in priority)
    payload["priority"] = priority
    if str(payload.get("manual_channel") or "") not in selected:
        payload["manual_channel"] = ""
        if str(payload.get("mode") or "auto") == "manual":
            payload["mode"] = "priority"
    # Refreshing Gateway B must not erase a working route. Re-evaluate the
    # active channel from the preserved ready state and current priority.
    payload["active_channel"] = _choose_active_channel(payload)
    payload["bundle_created_at"] = str(parsed.get("created_at") or "")
    payload["bundle_complete"] = bool(parsed.get("complete"))
    payload["peer_name"] = str(parsed.get("exit_name") or payload.get("peer_name") or payload.get("name") or "Gateway B")
    payload["peer_address"] = str(parsed.get("exit_address") or payload.get("peer_address") or "")
    payload["peer_country_code"] = str(parsed.get("exit_country_code") or payload.get("peer_country_code") or "unknown")
    payload["peer_control"] = dict(parsed.get("peer_control") or payload.get("peer_control") or {})
    return _apply_selection_state(before, payload)


def _update_active_families(payload: dict) -> None:
    """Only the running channel can provide an address family.

    Bundle probes always test both families. Routing remains explicitly
    configured by the administrator; detecting IPv6 does not select it.
    Legacy snapshots without per-family probes retain IPv4 only until retest.
    """
    channels = _channel_map(payload)
    if not channels:
        return
    active = channels.get(str(payload.get("active_channel") or ""))
    if not isinstance(active, dict) or not active.get("ready"):
        payload["families"] = {"ipv4": False, "ipv6": False}
        return
    tests = active.get("last_test") or {}
    if not any(isinstance(tests.get(key), dict) for key in ("ipv4", "ipv6")):
        old = payload.get("families") or {}
        # Older state has no family evidence. Never infer IPv6 from it.
        if old.get("ipv6"):
            payload["families"] = {"ipv4": bool(old.get("ipv4")), "ipv6": False}
        return
    payload["families"] = {
        key: bool(isinstance(tests.get(key), dict) and tests[key].get("ok"))
        for key in ("ipv4", "ipv6")
    }


def _apply_selection_state(previous: dict, payload: dict) -> dict:
    """Commit once, apply only necessary changes, roll back on failure."""
    _update_active_families(payload)
    if payload == previous:
        return overview()
    was_enabled = bool(previous.get("enabled"))
    if was_enabled and not payload.get("active_channel"):
        # An untested selection is saved, but never fall back to an old channel.
        payload["enabled"] = False
    is_enabled = bool(payload.get("enabled"))
    restart = was_enabled != is_enabled or (
        is_enabled and previous.get("active_channel") != payload.get("active_channel")
    )
    refresh = restart or (is_enabled and previous.get("families") != payload.get("families"))
    payload["updated_at"] = _utc_now()
    _atomic_write_json(state_path(), payload, 0o600)
    try:
        if restart:
            _service_action("restart" if is_enabled else "stop", required=True)
        if refresh:
            _refresh_xray_runtime()
            _refresh_ingress_runtime()
    except Exception as exc:
        _atomic_write_json(state_path(), previous, 0o600)
        try:
            if restart:
                _service_action("restart" if was_enabled else "stop", required=False)
            if refresh:
                _refresh_xray_runtime()
                _refresh_ingress_runtime()
        except Exception:
            logging.getLogger(__name__).exception("Cascade rollback runtime failed")
        if isinstance(exc, CascadeError):
            raise
        raise CascadeError(str(exc)) from exc
    return overview()


@_serialized_mutation
def set_selected_channels(channel_ids: list[str]) -> dict:
    previous = _read_state()
    mode = str(previous.get("mode") or "priority")
    manual = str(previous.get("manual_channel") or "")
    if mode == "manual" and manual not in channel_ids:
        mode = "priority"
    return set_mode(mode, manual_channel=manual, channel_ids=channel_ids)


@_serialized_mutation
def set_mode(mode: str, *, manual_channel: str = "", priority: list[str] | None = None,
             channel_ids: list[str] | None = None) -> dict:
    previous = _read_state()
    payload = _clone(previous)
    selected = str(mode or "").strip().lower()
    if selected not in VALID_MODES:
        raise CascadeError("Неизвестный режим Каскада")
    if channel_ids is not None:
        channels = _channel_map(payload)
        cleaned = []
        for item in channel_ids:
            token = str(item or "").strip()
            if token in channels and token not in cleaned:
                cleaned.append(token)
        if len(cleaned) != 4:
            raise CascadeError("Выберите ровно 4 разных доступных канала Cascade")
        payload["selected_channels"] = cleaned
        payload["priority"] = list(cleaned)
    selected_ids = _selected_channel_ids(payload)
    if priority is not None:
        cleaned = []
        for item in priority:
            token = str(item or "").strip()
            if token in selected_ids and token not in cleaned:
                cleaned.append(token)
        cleaned.extend(item for item in selected_ids if item not in cleaned)
        payload["priority"] = cleaned
    if selected == "manual":
        manual = str(manual_channel or "").strip()
        if manual not in selected_ids:
            raise CascadeError("Выберите один из четырёх каналов для ручного режима")
        channel = _channel_map(payload).get(manual)
        if not isinstance(channel, dict) or not channel.get("ready"):
            raise CascadeError("Выбранный ручной канал сейчас не готов")
        payload["manual_channel"] = manual
    elif payload.get("manual_channel") not in selected_ids:
        payload["manual_channel"] = ""
    payload["mode"] = selected
    payload["active_channel"] = _choose_active_channel(payload)
    return _apply_selection_state(previous, payload)


@_serialized_mutation
def test_all_channels(*, timeout: int = 25) -> dict:
    previous = _read_state()
    payload = _clone(previous)
    channels = _channel_map(payload)
    if not channels:
        raise CascadeError("Сначала импортируйте Cascade bundle второго сервера")
    from app.cascade.channel_test import test_channel
    selected_ids = _selected_channel_ids(payload)
    for channel_id in selected_ids:
        item = channels.get(channel_id)
        if not isinstance(item, dict) or not str(item.get("payload") or "").strip():
            if isinstance(item, dict):
                item["status"] = "missing"
                item["ready"] = False
            continue
        item["status"] = "checking"
        item["ready"] = False
        try:
            result = test_channel(item, timeout=timeout)
            ipv4 = result.get("ipv4") if isinstance(result, dict) else {}
            ipv6 = result.get("ipv6") if isinstance(result, dict) else {}
            ok = bool(
                (isinstance(ipv4, dict) and ipv4.get("ok"))
                or (isinstance(ipv6, dict) and ipv6.get("ok"))
            )
            item["last_test"] = {
                "ok": ok,
                "ipv4": ipv4 if isinstance(ipv4, dict) else {},
                "ipv6": ipv6 if isinstance(ipv6, dict) else {},
                "checked_at": _utc_now(),
            }
            item["ready"] = ok
            item["status"] = "ready" if ok else "error"
        except Exception as exc:
            item["last_test"] = {"ok": False, "message": str(exc), "checked_at": _utc_now()}
            item["ready"] = False
            item["status"] = "error"
    ready_items = [channels[key] for key in selected_ids
                   if isinstance(channels.get(key), dict) and channels[key].get("ready")]
    # The bundle form historically omitted ipv6_ready. Both families are
    # actually probed; capability must reflect the active channel, not that form.
    payload["requested_families"] = {"ipv4": True, "ipv6": True}
    payload["active_channel"] = _choose_active_channel(payload)
    _update_active_families(payload)
    payload["last_test"] = {
        "ok": bool(ready_items),
        "ready_count": len(ready_items),
        "required_count": len(selected_ids),
        "checked_at": _utc_now(),
    }
    return _apply_selection_state(previous, payload)


def _multi_channel_enabled(state: dict) -> bool:
    if not bool(state.get("enabled")):
        return False
    channels = _channel_map(state)
    selected = _selected_channel_ids(state)
    return bool(channels) and any(
        isinstance(channels.get(channel_id), dict) and channels[channel_id].get("ready")
        for channel_id in selected
    ) and bool(_choose_active_channel(state))

@_serialized_mutation
def configure(
    document: object,
    *,
    name: str = "Gateway B",
    ipv4_ready: bool = True,
    ipv6_ready: bool = False,
) -> dict:
    normalized = normalize_outbound(document)
    payload = {
        "enabled": False,
        "name": str(name or "Gateway B").strip() or "Gateway B",
        "outbound": normalized,
        "requested_families": {
            "ipv4": bool(ipv4_ready),
            "ipv6": bool(ipv6_ready),
        },
        # Readiness is earned only by test_connection(); saving JSON alone
        # must never make a Cascade route selectable.
        "families": {"ipv4": False, "ipv6": False},
        "last_test": {},
        "updated_at": _utc_now(),
    }
    _atomic_write_json(state_path(), payload, 0o600)
    return overview()


@_serialized_mutation
def enable() -> dict:
    payload = _read_state()
    previous = _clone(payload)
    channels = _channel_map(payload)
    if channels:
        active = _choose_active_channel(payload)
        if not active:
            raise CascadeError("Нет готового канала, который можно сделать активным")
        payload["active_channel"] = active
        _update_active_families(payload)
    else:
        if not payload or payload.get("outbound") is None:
            raise CascadeError("Каскад ещё не настроен")
        normalize_outbound(payload.get("outbound"))

    families = payload.get("families")
    if not isinstance(families, dict) or not any(
        bool(families.get(key)) for key in ("ipv4", "ipv6")
    ):
        raise CascadeError("Для Каскада не подтверждено ни одного семейства IP")
    payload["enabled"] = True
    payload["updated_at"] = _utc_now()
    _atomic_write_json(state_path(), payload, 0o600)
    phase = "service-start"
    try:
        if channels:
            _service_action("restart", required=True)
        phase = "xray-refresh"
        _refresh_xray_runtime()
        phase = "ingress-refresh"
        _refresh_ingress_runtime()
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Cascade activation failed at %s (%s); restoring previous state",
            phase, type(exc).__name__,
        )
        _atomic_write_json(state_path(), previous, 0o600)
        if channels:
            _service_action("stop", required=False)
        try:
            _refresh_xray_runtime()
            _refresh_ingress_runtime()
        except Exception:
            pass
        if isinstance(exc, CascadeError):
            raise
        raise CascadeError(str(exc)) from exc
    return overview()

@_serialized_mutation
def disable() -> dict:
    payload = _read_state()
    if not payload:
        return overview()
    previous = _clone(payload)
    payload["enabled"] = False
    payload["updated_at"] = _utc_now()
    _atomic_write_json(state_path(), payload, 0o600)
    try:
        _service_action("stop", required=False)
        _refresh_xray_runtime()
        _refresh_ingress_runtime()
    except Exception as exc:
        _atomic_write_json(state_path(), previous, 0o600)
        _service_action("restart", required=False)
        try:
            _refresh_xray_runtime()
            _refresh_ingress_runtime()
        except Exception:
            pass
        if isinstance(exc, CascadeError):
            raise
        raise CascadeError(str(exc)) from exc
    return overview()

@_serialized_mutation
def remove() -> dict:
    payload = _read_state()
    path = state_path()
    if not payload and not path.exists():
        return overview()

    previous = _clone(payload)
    was_enabled = bool(payload.get("enabled"))
    had_channels = bool(_channel_map(payload))
    try:
        _service_action("stop", required=False)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        _refresh_xray_runtime()
        _refresh_ingress_runtime()
    except Exception as exc:
        if previous:
            _atomic_write_json(path, previous, 0o600)
        if was_enabled and had_channels:
            _service_action("restart", required=False)
        try:
            _refresh_xray_runtime()
            _refresh_ingress_runtime()
        except Exception:
            pass
        if isinstance(exc, CascadeError):
            raise
        raise CascadeError(str(exc)) from exc
    return overview()


def family_capabilities() -> dict[str, bool]:
    state = _read_state()
    if not bool(state.get("enabled")):
        return {"ipv4": False, "ipv6": False}
    families = state.get("families")
    if not isinstance(families, dict):
        return {"ipv4": False, "ipv6": False}
    return {
        "ipv4": bool(families.get("ipv4")),
        "ipv6": bool(families.get("ipv6")),
    }


def enabled() -> bool:
    state = _read_state()
    if _channel_map(state):
        return _multi_channel_enabled(state) and any(family_capabilities().values())
    if not bool(state.get("enabled")):
        return False
    try:
        normalize_outbound(state.get("outbound"))
    except CascadeError:
        return False
    return any(family_capabilities().values())


def outbound(*, require_enabled: bool = True) -> dict | None:
    state = _read_state()
    if require_enabled and not enabled():
        return None

    channels = _channel_map(state)
    if channels:
        active_id = str(state.get("active_channel") or _choose_active_channel(state))
        if active_id not in _selected_channel_ids(state):
            return None
        channel = channels.get(active_id)
        if not isinstance(channel, dict) or not channel.get("ready"):
            return None
        address = "169.254.231.2" if active_id == "awg31" else "127.0.0.1"
        return {
            "tag": CASCADE_CORE_TAG,
            "protocol": "socks",
            "settings": {
                "servers": [
                    {
                        "address": address,
                        "port": SIDECAR_SOCKS_PORT,
                    }
                ]
            },
        }

    raw = state.get("outbound")
    if raw is None:
        return None
    return normalize_outbound(raw)


def _free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@_serialized_mutation
def test_connection(*, timeout: int = 25) -> dict:
    """Send real HTTP traffic through Gateway B using an ephemeral local SOCKS inbound."""
    state = _read_state()
    document = normalize_outbound(state.get("outbound"))
    xray = shutil.which("xray") or (
        "/usr/local/bin/xray" if Path("/usr/local/bin/xray").is_file() else None
    )
    curl = shutil.which("curl")
    if not xray:
        raise CascadeError("Xray не найден: реальная проверка Каскада невозможна")
    if not curl:
        raise CascadeError("curl не найден: реальная проверка Каскада невозможна")

    port = _free_local_port()
    config = {
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "tag": "cascade-test-in",
                "listen": "127.0.0.1",
                "port": port,
                "protocol": "socks",
                "settings": {"auth": "noauth", "udp": False},
            }
        ],
        "outbounds": [document],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {
                    "type": "field",
                    "inboundTag": ["cascade-test-in"],
                    "outboundTag": CASCADE_CORE_TAG,
                }
            ],
        },
    }

    with tempfile.TemporaryDirectory(prefix="sg-gateway-cascade-test-") as directory:
        config_path = Path(directory) / "config.json"
        config_path.write_text(
            json.dumps(config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        process = subprocess.Popen(
            [str(xray), "run", "-config", str(config_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 6
            ready = False
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    break
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                        ready = True
                        break
                except OSError:
                    time.sleep(0.1)
            if not ready:
                stderr = ""
                if process.poll() is not None and process.stderr:
                    stderr = process.stderr.read().strip()
                raise CascadeError(
                    "Тестовый Xray не поднял локальный SOCKS"
                    + (f": {stderr}" if stderr else "")
                )

            results: dict[str, dict] = {}
            for family, url in (
                ("ipv4", "https://api4.ipify.org"),
                ("ipv6", "https://api6.ipify.org"),
            ):
                command = [
                    str(curl),
                    "-4" if family == "ipv4" else "-6",
                    "--silent",
                    "--show-error",
                    "--fail",
                    "--max-time",
                    str(max(5, min(timeout, 20))),
                    "--socks5-hostname",
                    f"127.0.0.1:{port}",
                    url,
                ]
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
                ip = (result.stdout or "").strip()
                ok = result.returncode == 0 and bool(ip)
                results[family] = {
                    "ok": ok,
                    "ip": ip if ok else "",
                    "message": "Соединение через второй SG-Gateway подтверждено"
                    if ok
                    else (result.stderr or result.stdout or "Проверка не пройдена").strip(),
                }
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)

    payload = _read_state()
    payload["last_test"] = {
        "ok": bool(results["ipv4"]["ok"] or results["ipv6"]["ok"]),
        "ipv4": results["ipv4"],
        "ipv6": results["ipv6"],
        "checked_at": _utc_now(),
    }
    # Availability is derived from a real end-to-end request, not from a UI
    # checkbox. A failed family becomes unavailable to Routing until re-tested.
    requested = payload.get("requested_families")
    requested = requested if isinstance(requested, dict) else {"ipv4": True, "ipv6": False}
    payload["families"] = {
        "ipv4": bool(requested.get("ipv4")) and bool(results["ipv4"]["ok"]),
        "ipv6": bool(requested.get("ipv6")) and bool(results["ipv6"]["ok"]),
    }
    payload["updated_at"] = _utc_now()
    _atomic_write_json(state_path(), payload, 0o600)
    return overview()


def overview() -> dict:
    state = _read_state()
    channels_map = _channel_map(state)
    stored_families = state.get("families")
    stored_families = stored_families if isinstance(stored_families, dict) else {}
    families = {
        "ipv4": bool(stored_families.get("ipv4")),
        "ipv6": bool(stored_families.get("ipv6")),
    }
    active = enabled()
    outbound_doc = None
    endpoint = ""
    protocol = ""
    try:
        outbound_doc = normalize_outbound(state.get("outbound")) if state.get("outbound") else None
    except CascadeError:
        outbound_doc = None
    if outbound_doc:
        protocol = str(outbound_doc.get("protocol") or "")
        settings = outbound_doc.get("settings")
        vnext = settings.get("vnext") if isinstance(settings, dict) else None
        if isinstance(vnext, list) and vnext and isinstance(vnext[0], dict):
            host = str(vnext[0].get("address") or "")
            port = int(vnext[0].get("port") or 0)
            endpoint = f"{host}:{port}" if host and port else host
    channel_rows = []
    selected_ids = _selected_channel_ids(state)
    selected_set = set(selected_ids)
    by_id = {item[0]: item for item in CHANNEL_SPECS}
    for channel_id in selected_ids:
        _id, title, kind, engine = by_id[channel_id]
        item = channels_map.get(channel_id)
        row = (
            dict(item)
            if isinstance(item, dict)
            else {
                "id": channel_id,
                "title": title,
                "kind": kind,
                "engine": engine,
                "status": "missing",
                "ready": False,
                "routable": True,
                "last_test": {},
            }
        )
        row["active"] = bool(
            active and str(state.get("active_channel") or "") == channel_id
        )
        channel_rows.append(row)
    ready_count = sum(1 for item in channel_rows if item.get("ready"))

    configured = bool(channels_map) or outbound_doc is not None
    role = str(state.get("role") or "").strip().lower()
    if role not in VALID_ROLES:
        role = "client" if configured else ""

    return {
        "role": role,
        "configured": configured,
        "enabled": active,
        "name": str(state.get("name") or "Gateway B"),
        "peer_name": str(state.get("peer_name") or state.get("name") or "Gateway B"),
        "peer_address": str(state.get("peer_address") or ""),
        "peer_country_code": str(state.get("peer_country_code") or "unknown"),
        "endpoint": endpoint,
        "protocol": protocol,
        "ipv4_ready": bool(families["ipv4"]),
        "ipv6_ready": bool(families["ipv6"]),
        "ipv4_requested": bool((state.get("requested_families") or {}).get("ipv4", True))
        if isinstance(state.get("requested_families") or {}, dict) else True,
        "ipv6_requested": bool((state.get("requested_families") or {}).get("ipv6", False))
        if isinstance(state.get("requested_families") or {}, dict) else False,
        "updated_at": str(state.get("updated_at") or ""),
        "last_test": state.get("last_test") if isinstance(state.get("last_test"), dict) else {},
        "mode": str(state.get("mode") or "auto"),
        "selected_channels": selected_ids,
        "available_channels": [
            {
                "id": channel_id,
                "title": str(item.get("title") or channel_id),
                "engine": str(item.get("engine") or ""),
                "ready": bool(item.get("ready")),
                "status": str(item.get("status") or "unchecked"),
            }
            for channel_id, item in channels_map.items()
            if isinstance(item, dict)
        ],
        "peer_control": dict(state.get("peer_control") or {}) if isinstance(state.get("peer_control"), dict) else {},
        "priority": [item for item in list(state.get("priority") or selected_ids) if item in selected_set],
        "manual_channel": str(state.get("manual_channel") or ""),
        "active_channel": str(state.get("active_channel") or ""),
        "channels": channel_rows,
        "ready_count": ready_count,
        "required_count": len(selected_ids),
        "bundle_complete": bool(state.get("bundle_complete")),
        "bundle_created_at": str(state.get("bundle_created_at") or ""),
    }
