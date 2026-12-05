from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess
import time
from typing import Callable

from sg_hostd.operation_jobs import (
    rollback_xray_runtime,
    run_tls_maintenance,
    start_tls_issue_job,
    start_xray_apply_job,
    start_xray_update_job,
    start_panel_update_job,
    start_core_update_job,
    start_full_backup_restore_job,
    start_awg3_repair_job,
)

from sg_hostd.client_runtime import (
    apply_all_clients,
    apply_changed_clients,
    apply_split_mihomo_singbox_runtime,
    apply_xray_runtime,
    test_xray_candidate,
)

from sg_hostd.privileged_runtime import execute_privileged_action

from sg_hostd.mihomo_runtime import execute_mihomo_action
from sg_hostd.full_backup_runtime import create_full_backup_archive, restore_uploaded_full_backup
from sg_hostd.data_backup_runtime import (
    create_data_backup_archive,
    promote_uploaded_data_backup,
    verify_uploaded_data_backup,
)
from sg_hostd.runtime_contracts import inspect_runtime_contract


@dataclass(frozen=True)
class HostCommandResult:
    command: str
    status: str
    message: str
    payload: dict


def list_allowed_commands() -> list[str]:
    return sorted(_COMMANDS)


def execute_command(command: str) -> HostCommandResult:
    handler = _COMMANDS.get(command)
    if handler is None:
        return HostCommandResult(
            command=command,
            status="error",
            message="Command is not allowed",
            payload={},
        )

    return handler()



def _mihomo_hostd_result(
    command: str,
    action: str,
) -> HostCommandResult:
    result = execute_mihomo_action(action)
    return HostCommandResult(
        command=command,
        status=result.status,
        message=result.message,
        payload=result.payload,
    )


def _mihomo_apply() -> HostCommandResult:
    return _mihomo_hostd_result("mihomo.apply", "apply")


def _mihomo_split_apply() -> HostCommandResult:
    try:
        payload = apply_split_mihomo_singbox_runtime()
    except Exception as exc:
        return HostCommandResult(
            command="mihomo.split.apply",
            status="error",
            message=str(exc),
            payload={},
        )
    return HostCommandResult(
        command="mihomo.split.apply",
        status="ok" if payload.get("ok") else "error",
        message=str(payload.get("message") or "Mieru / AnyTLS / TUIC применены"),
        payload={key: value for key, value in payload.items() if key not in {"ok", "message"}},
    )


def _mihomo_test() -> HostCommandResult:
    return _mihomo_hostd_result("mihomo.test", "test")


def _mihomo_restart() -> HostCommandResult:
    return _mihomo_hostd_result("mihomo.restart", "restart")


def _mihomo_rollback() -> HostCommandResult:
    return _mihomo_hostd_result("mihomo.rollback", "rollback")


def _service_is_active(unit: str) -> bool:
    return (
        subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


def _listener_rows() -> list[list[str]]:
    result = subprocess.run(
        ["ss", "-H", "-lntup"],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    if result.returncode != 0:
        return []
    return [line.split() for line in result.stdout.splitlines() if line.strip()]


def _listener_is_bound(
    rows: list[list[str]],
    network: str,
    port: int,
    process_name: str,
) -> bool:
    expected_net = network.strip().lower()
    expected_port = str(port)
    expected_process = process_name.strip().lower()
    for parts in rows:
        if len(parts) < 5 or parts[0].lower() != expected_net:
            continue
        local = parts[4]
        actual_port = local.rsplit(":", 1)[-1].rstrip("]")
        if actual_port != expected_port:
            continue
        line = " ".join(parts).lower()
        if expected_process in line:
            return True
    return False


def _mihomo_safe_runtime_status() -> HostCommandResult:
    """Return listener truth without exposing passwords or TLS key material."""

    protocols: dict[str, dict] = {
        "mieru": {"active": False, "port": None, "transport": "TCP", "engine": "mihomo"},
        "anytls": {"active": False, "port": None, "transport": "TCP", "engine": "sing-box"},
        "tuic": {"active": False, "port": None, "transport": "UDP", "engine": "sing-box"},
    }
    rows = _listener_rows()
    mihomo_active = _service_is_active("mihomo.service")
    singbox_active = _service_is_active("sg-gateway-singbox.service")

    mihomo_config = Path("/etc/mihomo/config.yaml")
    if mihomo_active and mihomo_config.is_file():
        try:
            current = ""
            for raw in mihomo_config.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line in {"proxies:", "rules:"}:
                    current = ""
                    continue
                if line in {"- name: mieru-in", "name: mieru-in"}:
                    current = "mieru"
                    protocols[current]["engine"] = "mihomo"
                    continue
                if line in {"- name: anytls-in", "name: anytls-in"}:
                    current = "anytls"
                    protocols[current]["engine"] = "mihomo"
                    continue
                if line in {"- name: tuicv5-in", "name: tuicv5-in"}:
                    current = "tuic"
                    protocols[current]["engine"] = "mihomo"
                    continue
                if current and line.startswith("port:"):
                    try:
                        protocols[current]["port"] = int(line.partition(":")[2].strip())
                    except ValueError:
                        pass
                if current == "mieru" and line.startswith("transport:"):
                    value = line.partition(":")[2].strip().upper()
                    protocols[current]["transport"] = "UDP" if value == "UDP" else "TCP"
        except OSError:
            pass

    singbox_config = Path("/etc/sing-box/config.json")
    if singbox_active and singbox_config.is_file():
        try:
            payload = json.loads(singbox_config.read_text(encoding="utf-8"))
            inbounds = payload.get("inbounds") if isinstance(payload, dict) else None
            if isinstance(inbounds, list):
                for inbound in inbounds:
                    if not isinstance(inbound, dict):
                        continue
                    kind = str(inbound.get("type") or "").strip().lower()
                    tag = str(inbound.get("tag") or "").strip().lower()
                    protocol = ""
                    if kind == "anytls" or tag == "sg-anytls-in":
                        protocol = "anytls"
                    elif kind == "tuic" or tag == "sg-tuic-in":
                        protocol = "tuic"
                    if not protocol:
                        continue
                    try:
                        protocols[protocol]["port"] = int(inbound.get("listen_port"))
                    except (TypeError, ValueError):
                        continue
                    protocols[protocol]["engine"] = "sing-box"
                    protocols[protocol]["transport"] = "UDP" if protocol == "tuic" else "TCP"
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    for protocol, item in protocols.items():
        port = item.get("port")
        if not isinstance(port, int) or not (1 <= port <= 65535):
            continue
        engine = str(item.get("engine") or "")
        network = str(item.get("transport") or "TCP").lower()
        process = "sing-box" if engine == "sing-box" else "mihomo"
        service_ok = singbox_active if engine == "sing-box" else mihomo_active
        item["active"] = bool(
            service_ok and _listener_is_bound(rows, network, port, process)
        )

    active_engines = {
        str(item.get("engine"))
        for item in protocols.values()
        if item.get("active")
    }
    if active_engines == {"mihomo", "sing-box"}:
        source = "mihomo+singbox"
    elif active_engines == {"sing-box"}:
        source = "singbox"
    elif active_engines == {"mihomo"}:
        source = "mihomo"
    else:
        source = "none"

    active_count = sum(1 for item in protocols.values() if item.get("active"))
    return HostCommandResult(
        command="mihomo.status",
        status="ok",
        message=f"Mihomo/sing-box runtime: {active_count}/3 listeners active",
        payload={
            "runtime_source": source,
            "listener_active": active_count,
            "listener_total": 3,
            "protocols": protocols,
        },
    )


def _mihomo_status() -> HostCommandResult:
    return _mihomo_safe_runtime_status()


def _sg_gateway_privileged_result(command: str) -> HostCommandResult:
    result = execute_privileged_action(command)
    return HostCommandResult(
        command=command,
        status=result.status,
        message=result.message,
        payload=result.payload,
    )


def _geofiles_check() -> HostCommandResult:
    return _sg_gateway_privileged_result("geofiles.check")


def _geofiles_apply() -> HostCommandResult:
    return _sg_gateway_privileged_result("geofiles.apply")


def _geofiles_rollback() -> HostCommandResult:
    return _sg_gateway_privileged_result("geofiles.rollback")


def _routing_apply() -> HostCommandResult:
    result = _sg_gateway_privileged_result("routing.apply")
    if result.status != "ok":
        return result
    ingress = _cascade_ingress_refresh()
    if ingress.status != "ok":
        return HostCommandResult(
            command="routing.apply",
            status="error",
            message=ingress.message,
            payload={"routing": result.payload, "ingress": ingress.payload},
        )
    return HostCommandResult(
        command="routing.apply",
        status="ok",
        message=result.message,
        payload={"routing": result.payload, "ingress": ingress.payload},
    )


def _routing_rollback() -> HostCommandResult:
    result = _sg_gateway_privileged_result("routing.rollback")
    if result.status != "ok":
        return result
    ingress = _cascade_ingress_refresh()
    if ingress.status != "ok":
        return HostCommandResult(
            command="routing.rollback",
            status="error",
            message=ingress.message,
            payload={"routing": result.payload, "ingress": ingress.payload},
        )
    return HostCommandResult(
        command="routing.rollback",
        status="ok",
        message=result.message,
        payload={"routing": result.payload, "ingress": ingress.payload},
    )


def _warp_install() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.install")


def _warp_recreate() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.recreate")


def _warp_enable() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.enable")


def _warp_disable() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.disable")


def _warp_remove() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.remove")


def _warp_test() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.test")


def _warp_export_json() -> HostCommandResult:
    return _sg_gateway_privileged_result("warp.export_json")


def _cascade_awg_test() -> HostCommandResult:
    return _sg_gateway_privileged_result("cascade.awg.test")


def _cascade_xray_refresh() -> HostCommandResult:
    return _sg_gateway_privileged_result("cascade.xray.refresh")


PROTOCOL_RUNTIME_UNITS = (
    "xray.service",
    "mihomo.service",
    "sg-gateway-singbox.service",
    "sg-gateway-naiveproxy.service",
    "sg-gateway-awg.service",
    "sg-gateway-awg3.service",
    "sg-gateway-awg31.service",
    "sg-gateway-udp-edge.service",
    "sg-gateway-cascade.service",
    "sg-gateway-cascade-awg-ingress.service",
)


def _restart_runtime_unit(command: str, unit: str) -> HostCommandResult:
    try:
        exists = subprocess.run(
            ["systemctl", "cat", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if exists.returncode != 0:
            return HostCommandResult(
                command=command,
                status="error",
                message=f"{unit}: служба не установлена",
                payload={"unit": unit},
            )
        result = subprocess.run(
            ["systemctl", "restart", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        if result.returncode != 0:
            return HostCommandResult(
                command=command,
                status="error",
                message=(result.stderr or result.stdout or f"{unit}: restart failed").strip(),
                payload={"unit": unit},
            )
        active = subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        ).returncode == 0
        return HostCommandResult(
            command=command,
            status="ok" if active else "error",
            message=f"{unit}: перезапущен" if active else f"{unit}: после restart не активен",
            payload={"unit": unit, "active": active},
        )
    except Exception as exc:
        return HostCommandResult(
            command=command,
            status="error",
            message=f"{unit}: {exc}",
            payload={"unit": unit},
        )


def _restart_active_protocol_runtimes() -> HostCommandResult:
    command = "runtime.restart.all"
    restarted: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []
    for unit in PROTOCOL_RUNTIME_UNITS:
        exists = subprocess.run(
            ["systemctl", "cat", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if exists.returncode != 0:
            skipped.append(unit)
            continue
        active = subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if active.returncode != 0:
            skipped.append(unit)
            continue
        result = subprocess.run(
            ["systemctl", "restart", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        if result.returncode != 0:
            failed.append(unit)
            continue
        verify = subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if verify.returncode == 0:
            restarted.append(unit)
        else:
            failed.append(unit)
    return HostCommandResult(
        command=command,
        status="ok" if not failed else "error",
        message=(
            "Протоколы перезапущены: " + ", ".join(restarted)
            if not failed
            else "Не удалось перезапустить: " + ", ".join(failed)
        ),
        payload={"restarted": restarted, "skipped": skipped, "failed": failed},
    )


def _runtime_restart_xray() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.xray", "xray.service")


def _runtime_restart_mihomo() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.mihomo", "mihomo.service")


def _runtime_restart_singbox() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.singbox", "sg-gateway-singbox.service")


def _runtime_restart_naiveproxy() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.naiveproxy", "sg-gateway-naiveproxy.service")


def _runtime_restart_awg() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.awg", "sg-gateway-awg.service")


def _runtime_restart_awg3() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.awg3", "sg-gateway-awg3.service")


def _runtime_restart_awg31() -> HostCommandResult:
    return _restart_runtime_unit("runtime.restart.awg31", "sg-gateway-awg31.service")


def _runtime_restart_cascade_ingress() -> HostCommandResult:
    return _restart_runtime_unit(
        "runtime.restart.cascade-ingress",
        "sg-gateway-cascade-awg-ingress.service",
    )


def _verify_cascade_ingress_units(units: list[str], *, timeout: float = 12.0) -> dict:
    """Observe required services without restarting an already-applied runtime.

    Type=simple can be briefly active before its process binds listeners.
    Require two consecutive active samples and report systemd state on failure.
    A failure is never turned into success by skipping an inactive unit.
    """
    deadline = time.monotonic() + timeout
    consecutive = 0
    failed = list(units)
    while True:
        failed = [unit for unit in units if not _service_is_active(unit)]
        consecutive = 0 if failed else consecutive + 1
        if consecutive >= 2:
            return {"ok": True, "verified": units, "failed": []}
        if time.monotonic() >= deadline:
            return {"ok": False, "verified": [], "failed": failed or units}
        time.sleep(0.5)


def _cascade_ingress_refresh() -> HostCommandResult:
    command = "cascade.ingress.refresh"
    try:
        from app.cascade.service_control import prepare_planned_restart
        from app.mihomo.service import build_candidate
        build_candidate()
        for changed in ("mihomo.service", "sg-gateway-singbox.service"):
            prepare_planned_restart(changed, optional=True)
        split = apply_split_mihomo_singbox_runtime()
        if not split.get("ok"):
            return HostCommandResult(
                command=command, status="error",
                message="Mihomo / sing-box runtime не применён",
                payload={"split": split},
            )

        naive_state = Path("/var/lib/sg-gateway/naiveproxy/state.json")
        naive_refreshed = False
        if naive_state.is_file():
            from app.naiveproxy.runtime import (
                NaiveProxySettings,
                NaiveProxyUser,
                validate_runtime,
                write_runtime,
            )

            raw = json.loads(naive_state.read_text(encoding="utf-8"))
            settings_raw = raw.get("settings") if isinstance(raw, dict) else None
            users_raw = raw.get("users") if isinstance(raw, dict) else None
            if isinstance(settings_raw, dict) and isinstance(users_raw, list):
                settings = NaiveProxySettings(**settings_raw)
                users = [
                    NaiveProxyUser(**item)
                    for item in users_raw
                    if isinstance(item, dict)
                ]
                write_runtime(settings, users)
                validate_runtime()
                prepare_planned_restart("sg-gateway-naiveproxy.service")
                restart = subprocess.run(
                    ["systemctl", "restart", "sg-gateway-naiveproxy.service"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=90,
                )
                if restart.returncode != 0:
                    return HostCommandResult(
                        command=command,
                        status="error",
                        message=(restart.stderr or restart.stdout or "NaiveProxy restart failed").strip(),
                        payload={"split": split},
                    )
                naive_refreshed = True

        unit = "sg-gateway-cascade-awg-ingress.service"
        enable = subprocess.run(
            ["systemctl", "enable", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        if enable.returncode != 0:
            return HostCommandResult(
                command=command,
                status="error",
                message=(enable.stderr or enable.stdout or "AWG shared Routing ingress enable failed").strip(),
                payload={"split": split},
            )
        prepare_planned_restart(unit)
        service = subprocess.run(
            ["systemctl", "restart", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        if service.returncode != 0:
            return HostCommandResult(
                command=command,
                status="error",
                message=(service.stderr or service.stdout or "AWG shared Routing ingress restart failed").strip(),
                payload={"split": split},
            )

        # The transport was applied by Cascade before this command, Xray by
        # refresh-xray, Mihomo/sing-box by split apply, and Caddy/bridge above.
        # Restarting all of them a second time races systemd and disrupts AWG
        # sessions. The separate runtime.restart.all command is unchanged.
        from app.cascade.runtime import enabled as cascade_enabled
        required = ["xray.service", unit]
        if cascade_enabled():
            required.append("sg-gateway-cascade.service")
        if naive_refreshed:
            required.append("sg-gateway-naiveproxy.service")
        # Split apply knows which listeners were intentionally stopped.
        # A required listener that subsequently crashed must never be skipped.
        expected = split.get("expected_active")
        if not isinstance(expected, dict) or set(expected) != {
            "mihomo.service", "sg-gateway-singbox.service"
        }:
            return HostCommandResult(
                command=command, status="error",
                message="Не подтверждено ожидаемое состояние Mihomo / sing-box",
                payload={"split": split},
            )
        required.extend(name for name, active in expected.items() if active)
        barrier = _verify_cascade_ingress_units(required)
        return HostCommandResult(
            command=command,
            status="ok" if barrier["ok"] else "error",
            message=("Cascade ingress runtimes applied and verified" if barrier["ok"]
                     else "Cascade runtime не активен: " + ", ".join(barrier["failed"])),
            payload={"split": split, "awg_bridge": unit not in barrier["failed"],
                     "naiveproxy": naive_refreshed, "restart_barrier": barrier},
        )
    except Exception as exc:
        return HostCommandResult(
            command=command,
            status="error",
            message=str(exc),
            payload={},
        )


def _cascade_service(action: str) -> HostCommandResult:
    command = f"cascade.service.{action}"
    if action not in {"start", "stop", "restart", "status"}:
        return HostCommandResult(command=command, status="error", message="Unsupported Cascade service action", payload={})
    if action == "status":
        result = subprocess.run(
            ["systemctl", "is-active", "sg-gateway-cascade.service"],
            capture_output=True, text=True, check=False,
        )
        active = result.returncode == 0
        return HostCommandResult(
            command=command,
            status="ok",
            message="Cascade transport active" if active else "Cascade transport inactive",
            payload={"active": active, "state": (result.stdout or "").strip()},
        )
    systemctl_args = (
        ["systemctl", "disable", "--now", "sg-gateway-cascade.service"]
        if action == "stop"
        else (
            ["systemctl", "enable", "--now", "sg-gateway-cascade.service"]
            if action == "start"
            else ["systemctl", "restart", "sg-gateway-cascade.service"]
        )
    )
    if action in {"start", "restart"}:
        from app.cascade.service_control import prepare_planned_restart
        try:
            prepare_planned_restart("sg-gateway-cascade.service")
        except Exception as exc:
            return HostCommandResult(command=command, status="error", message=str(exc), payload={})
    if action == "restart":
        enabled_unit = subprocess.run(
            ["systemctl", "enable", "sg-gateway-cascade.service"],
            capture_output=True, text=True, timeout=30, check=False,
        )
        if enabled_unit.returncode != 0:
            return HostCommandResult(command=command, status="error",
                                     message="Cannot enable Cascade service", payload={})
    result = subprocess.run(
        systemctl_args,
        capture_output=True, text=True, timeout=30, check=False,
    )
    if result.returncode != 0:
        return HostCommandResult(
            command=command, status="error",
            message=(result.stderr or result.stdout or "Cascade service action failed").strip(),
            payload={},
        )
    if action != "stop":
        verify = subprocess.run(
            ["systemctl", "is-active", "--quiet", "sg-gateway-cascade.service"],
            check=False,
        )
        if verify.returncode != 0:
            return HostCommandResult(
                command=command, status="error",
                message="sg-gateway-cascade.service не активен после запуска",
                payload={},
            )
    return HostCommandResult(
        command=command, status="ok",
        message=f"Cascade transport {action} complete",
        payload={"service": "sg-gateway-cascade.service"},
    )


def _cascade_service_start() -> HostCommandResult:
    return _cascade_service("start")


def _cascade_service_stop() -> HostCommandResult:
    return _cascade_service("stop")


def _cascade_service_restart() -> HostCommandResult:
    return _cascade_service("restart")


def _cascade_service_status() -> HostCommandResult:
    return _cascade_service("status")



def _tls_renew() -> HostCommandResult:
    try:
        payload = run_tls_maintenance("renew")
        return HostCommandResult(
            command="tls.renew",
            status="ok",
            message=str(payload.get("message") or "Сертификат проверен"),
            payload={
                key: value
                for key, value in payload.items()
                if key not in {"ok", "message"}
            },
        )
    except Exception as exc:
        return HostCommandResult(
            command="tls.renew",
            status="error",
            message=str(exc),
            payload={},
        )


def _tls_rollback() -> HostCommandResult:
    try:
        payload = run_tls_maintenance("rollback")
        return HostCommandResult(
            command="tls.rollback",
            status="ok",
            message=str(payload.get("message") or "HTTPS-конфигурация восстановлена"),
            payload={
                key: value
                for key, value in payload.items()
                if key not in {"ok", "message"}
            },
        )
    except Exception as exc:
        return HostCommandResult(
            command="tls.rollback",
            status="error",
            message=str(exc),
            payload={},
        )


def _clients_apply_changed() -> HostCommandResult:
    try:
        payload = apply_changed_clients()
    except Exception as exc:
        return HostCommandResult(
            command="clients.apply.changed",
            status="error",
            message=str(exc),
            payload={},
        )
    return HostCommandResult(
        command="clients.apply.changed",
        status="ok" if payload.get("ok") else "error",
        message=str(payload.get("message") or "Changed client runtime applied"),
        payload={
            key: value
            for key, value in payload.items()
            if key not in {"ok", "message"}
        },
    )


def _clients_apply() -> HostCommandResult:
    try:
        payload = apply_all_clients()
    except Exception as exc:
        return HostCommandResult(
            command="clients.apply",
            status="error",
            message=str(exc),
            payload={},
        )

    return HostCommandResult(
        command="clients.apply",
        status="ok" if payload.get("ok") else "error",
        message=str(payload.get("message") or "Client runtime applied"),
        payload={
            key: value
            for key, value in payload.items()
            if key not in {"ok", "message"}
        },
    )


def _tls_issue_start() -> HostCommandResult:
    try:
        payload = start_tls_issue_job()
        return HostCommandResult(
            command="tls.issue.start",
            status="ok",
            message=str(payload.get("message") or "HTTPS job started"),
            payload=payload,
        )
    except Exception as exc:
        return HostCommandResult(
            command="tls.issue.start",
            status="error",
            message=str(exc),
            payload={},
        )


def _xray_apply() -> HostCommandResult:
    try:
        payload = apply_xray_runtime()
    except Exception as exc:
        return HostCommandResult(
            command="xray.apply",
            status="error",
            message=str(exc),
            payload={},
        )
    return HostCommandResult(
        command="xray.apply",
        status="ok" if payload.get("ok") else "error",
        message=str(payload.get("message") or "Xray runtime applied"),
        payload={
            key: value
            for key, value in payload.items()
            if key not in {"ok", "message"}
        },
    )


def _xray_restore_apply() -> HostCommandResult:
    try:
        payload = apply_xray_runtime(force_profiles=True)
    except Exception as exc:
        return HostCommandResult(
            command="xray.restore.apply",
            status="error",
            message=str(exc),
            payload={},
        )
    return HostCommandResult(
        command="xray.restore.apply",
        status="ok" if payload.get("ok") else "error",
        message=str(payload.get("message") or "Restored Xray runtime applied"),
        payload={key: value for key, value in payload.items() if key not in {"ok", "message"}},
    )


def _xray_apply_start() -> HostCommandResult:
    try:
        payload = start_xray_apply_job()
        return HostCommandResult(command="xray.apply.start", status="ok", message=str(payload.get("message") or "Xray job started"), payload=payload)
    except Exception as exc:
        return HostCommandResult(command="xray.apply.start", status="error", message=str(exc), payload={})


def _xray_update_start(channel: str) -> HostCommandResult:
    command = f"xray.update.{channel}.start"
    try:
        payload = start_xray_update_job(channel)
        return HostCommandResult(
            command=command,
            status="ok",
            message=str(payload.get("message") or "Xray update job started"),
            payload=payload,
        )
    except Exception as exc:
        return HostCommandResult(command=command, status="error", message=str(exc), payload={})


def _xray_update_stable_start() -> HostCommandResult:
    return _xray_update_start("stable")


def _xray_update_prerelease_start() -> HostCommandResult:
    return _xray_update_start("prerelease")




def _panel_update_start() -> HostCommandResult:
    try:
        payload = start_panel_update_job()
        return HostCommandResult(command="panel.update.start", status="ok", message=str(payload.get("message") or "Panel update job started"), payload=payload)
    except Exception as exc:
        return HostCommandResult(command="panel.update.start", status="error", message=str(exc), payload={})


def _core_update_start(engine: str) -> HostCommandResult:
    command = f"core.update.{engine}.start"
    try:
        payload = start_core_update_job(engine)
        return HostCommandResult(command=command, status="ok", message=str(payload.get("message") or "Core update job started"), payload=payload)
    except Exception as exc:
        return HostCommandResult(command=command, status="error", message=str(exc), payload={})


def _core_update_mihomo_start() -> HostCommandResult:
    return _core_update_start("mihomo")


def _core_update_sing_box_start() -> HostCommandResult:
    return _core_update_start("sing-box")


def _core_update_wgcf_start() -> HostCommandResult:
    return _core_update_start("wgcf")

def _xray_runtime_test() -> HostCommandResult:
    payload = test_xray_candidate()
    return HostCommandResult(command="xray.test", status="ok" if payload.get("ok") else "error", message=str(payload.get("message") or "Xray test"), payload=payload)


def _xray_runtime_rollback() -> HostCommandResult:
    try:
        payload = rollback_xray_runtime()
        return HostCommandResult(command="xray.rollback", status="ok", message=str(payload.get("message") or "Xray rollback complete"), payload=payload)
    except Exception as exc:
        return HostCommandResult(command="xray.rollback", status="error", message=str(exc), payload={})

def _probe(command: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _awg_status() -> HostCommandResult:
    awg = shutil.which("awg")
    if not awg:
        return HostCommandResult(
            command="awg.status",
            status="error",
            message="AmneziaWG runtime не установлен: команда awg не найдена",
            payload={"interface": "awg0", "ready": False, "connected": False},
        )

    module_ready = _probe(["modinfo", "amneziawg"]).returncode == 0
    if not module_ready:
        return HostCommandResult(
            command="awg.status",
            status="error",
            message="AmneziaWG runtime не готов: kernel module amneziawg не найден",
            payload={"interface": "awg0", "ready": False, "connected": False},
        )

    service_active = _probe(["systemctl", "is-active", "--quiet", "sg-gateway-awg.service"]).returncode == 0
    interface_active = _probe(["ip", "link", "show", "awg0"]).returncode == 0
    if service_active != interface_active:
        return HostCommandResult(
            command="awg.status",
            status="warning",
            message="AmneziaWG runtime установлен, но состояние sg-gateway-awg.service и awg0 не совпадает",
            payload={"interface": "awg0", "ready": True, "connected": interface_active},
        )

    message = (
        "AmneziaWG runtime готов; интерфейс awg0 активен"
        if interface_active
        else "AmneziaWG runtime готов; активных AmneziaWG-клиентов сейчас нет"
    )
    return HostCommandResult(
        command="awg.status",
        status="ok",
        message=message,
        payload={"interface": "awg0", "ready": True, "connected": interface_active},
    )


def _xray_status() -> HostCommandResult:
    xray = shutil.which("xray") or ("/usr/local/bin/xray" if Path("/usr/local/bin/xray").is_file() else "")
    if not xray:
        return HostCommandResult(
            command="xray.status",
            status="error",
            message="Xray runtime не установлен",
            payload={"ready": False, "connected": False},
        )

    version = _probe([xray, "version"])
    if version.returncode != 0:
        return HostCommandResult(
            command="xray.status",
            status="error",
            message="Xray binary найден, но не проходит проверку version",
            payload={"ready": False, "connected": False},
        )

    service_active = _probe(["systemctl", "is-active", "--quiet", "xray.service"]).returncode == 0
    first_line = (version.stdout or version.stderr or "Xray").splitlines()[0].strip()
    message = (
        f"{first_line}; xray.service активен"
        if service_active
        else f"{first_line}; runtime готов, служба сейчас не используется"
    )
    return HostCommandResult(
        command="xray.status",
        status="ok",
        message=message,
        payload={"ready": True, "connected": service_active},
    )


def _xray_salamander_status() -> HostCommandResult:
    """Inspect root-only Xray config and return no secret material."""
    from app.connections.settings import get_connection_settings

    path = Path("/usr/local/etc/xray/config.json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return HostCommandResult(
            command="xray.salamander.status", status="error",
            message="Xray config not found", payload={"readable": False},
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return HostCommandResult(
            command="xray.salamander.status", status="error",
            message=f"Xray config is unreadable: {exc}", payload={"readable": False},
        )

    inbound = None
    for item in payload.get("inbounds", []) if isinstance(payload, dict) else []:
        if isinstance(item, dict) and str(item.get("tag") or "") == "sg-hysteria2":
            inbound = item
            break

    live_active = False
    live_password = ""
    if isinstance(inbound, dict):
        stream = inbound.get("streamSettings")
        finalmask = stream.get("finalmask") if isinstance(stream, dict) else None
        udp = finalmask.get("udp") if isinstance(finalmask, dict) else None
        if isinstance(udp, list):
            for item in udp:
                if not isinstance(item, dict) or str(item.get("type") or "").strip().lower() != "salamander":
                    continue
                live_active = True
                settings = item.get("settings")
                if isinstance(settings, dict):
                    live_password = str(settings.get("password") or "")
                break

    db = get_connection_settings("xray")
    db_config = dict(db.config)
    db_mode = str(db_config.get("hysteria2_obfs_mode") or "none").strip().lower()
    db_password = str(db_config.get("hysteria2_obfs_password") or "")
    database_enabled = db_mode == "salamander"
    password_matches = bool(database_enabled and live_active and db_password and live_password and db_password == live_password)

    return HostCommandResult(
        command="xray.salamander.status", status="ok",
        message="Hysteria2 Salamander runtime inspected",
        payload={
            "readable": True,
            "inbound_present": inbound is not None,
            "finalmask_udp_active": live_active,
            "live_password_configured": bool(live_password),
            "password_matches_database": password_matches,
        },
    )


def _nftables_status() -> HostCommandResult:
    return HostCommandResult(
        command="nftables.status",
        status="warning",
        message="nftables integration is not connected yet",
        payload={"connected": False},
    )


def _system_diagnostics() -> HostCommandResult:
    return HostCommandResult(
        command="system.diagnostics",
        status="ok",
        message="Host helper mock diagnostics are available",
        payload={
            "mode": "mock",
            "shell": "disabled",
            "arbitrary_commands": False,
        },
    )


# SG_GATEWAY_02206_DATA_BACKUP_COMMANDS_V1
def _runtime_contract_status() -> HostCommandResult:
    try:
        payload = inspect_runtime_contract(
            strict_optional=False,
            include_all_critical=True,
        )
    except Exception as exc:
        return HostCommandResult(
            command="runtime.contract", status="error",
            message=f"Runtime Contract не выполнен: {exc}", payload={},
        )
    return HostCommandResult(
        command="runtime.contract",
        status="ok" if payload.get("ok") else "error",
        message=str(payload.get("message") or "Runtime Contract"),
        payload=payload,
    )


# SG_GATEWAY_02206_AWG3_REPAIR_COMMAND_V2
def _awg3_runtime_repair_start() -> HostCommandResult:
    try:
        payload = start_awg3_repair_job()
    except Exception as exc:
        return HostCommandResult(
            command="runtime.awg3.repair.start",
            status="error",
            message=f"Не удалось запустить восстановление AWG3 runtime: {exc}",
            payload={},
        )
    return HostCommandResult(
        command="runtime.awg3.repair.start",
        status="ok",
        message="Восстановление AWG3 runtime запущено",
        payload=payload,
    )


def _data_backup_create() -> HostCommandResult:
    try:
        payload = create_data_backup_archive()
    except Exception as exc:
        return HostCommandResult(
            command="backup.data.create", status="error",
            message=f"Не удалось создать backup клиентов и настроек: {exc}", payload={},
        )
    return HostCommandResult(
        command="backup.data.create", status="ok",
        message=f"Backup клиентов и настроек создан: {payload.get('name', '')}", payload=payload,
    )


def _data_backup_verify() -> HostCommandResult:
    try:
        payload = verify_uploaded_data_backup()
    except Exception as exc:
        return HostCommandResult(
            command="backup.data.verify", status="error",
            message=f"DATA backup не прошёл проверку: {exc}", payload={},
        )
    return HostCommandResult(
        command="backup.data.verify", status="ok",
        message="DATA backup проверен", payload=payload,
    )


def _data_backup_promote() -> HostCommandResult:
    try:
        payload = promote_uploaded_data_backup()
    except Exception as exc:
        return HostCommandResult(
            command="backup.data.promote", status="error",
            message=f"DATA restore не подготовлен: {exc}", payload={},
        )
    return HostCommandResult(
        command="backup.data.promote", status="ok",
        message="DATA backup проверен Runtime Contract и подготовлен к переносимому restore",
        payload=payload,
    )


def _full_backup_create() -> HostCommandResult:
    try:
        payload = create_full_backup_archive()
    except Exception as exc:
        return HostCommandResult(
            command="backup.full.create", status="error",
            message=f"Не удалось создать полный backup: {exc}", payload={},
        )
    return HostCommandResult(
        command="backup.full.create", status="ok",
        message=f"Полный backup создан: {payload.get('name', '')}", payload=payload,
    )


def _full_backup_restore_start() -> HostCommandResult:
    try:
        payload = start_full_backup_restore_job()
    except Exception as exc:
        return HostCommandResult(
            command="backup.full.restore.start", status="error",
            message=f"Не удалось запустить Full Restore: {exc}", payload={},
        )
    return HostCommandResult(
        command="backup.full.restore.start", status="ok",
        message="Full Restore запущен в фоновом терминале", payload=payload,
    )


def _full_backup_restore() -> HostCommandResult:
    try:
        payload = restore_uploaded_full_backup()
    except Exception as exc:
        return HostCommandResult(
            command="backup.full.restore", status="error",
            message=f"Полный restore отменён: {exc}", payload={},
        )
    return HostCommandResult(
        command="backup.full.restore", status="ok",
        message="Полный backup восстановлен; службы будут перезапущены", payload=payload,
    )


_COMMANDS: dict[str, Callable[[], HostCommandResult]] = {
    "runtime.restart.all": _restart_active_protocol_runtimes,
    "runtime.restart.xray": _runtime_restart_xray,
    "runtime.restart.mihomo": _runtime_restart_mihomo,
    "runtime.restart.singbox": _runtime_restart_singbox,
    "runtime.restart.naiveproxy": _runtime_restart_naiveproxy,
    "runtime.restart.awg31": _runtime_restart_awg31,
    "runtime.restart.cascade-ingress": _runtime_restart_cascade_ingress,
    "tls.issue.start": _tls_issue_start,
    "xray.apply": _xray_apply,
    "xray.restore.apply": _xray_restore_apply,
    "xray.apply.start": _xray_apply_start,
    "xray.update.stable.start": _xray_update_stable_start,
    "xray.update.prerelease.start": _xray_update_prerelease_start,
    "panel.update.start": _panel_update_start,
    "core.update.mihomo.start": _core_update_mihomo_start,
    "core.update.sing-box.start": _core_update_sing_box_start,
    "core.update.wgcf.start": _core_update_wgcf_start,
    "xray.test": _xray_runtime_test,
    "xray.rollback": _xray_runtime_rollback,
    "clients.apply": _clients_apply,
    "clients.apply.changed": _clients_apply_changed,
    "geofiles.check": _geofiles_check,
    "geofiles.apply": _geofiles_apply,
    "geofiles.rollback": _geofiles_rollback,
    "routing.apply": _routing_apply,
    "routing.rollback": _routing_rollback,
    "warp.install": _warp_install,
    "warp.recreate": _warp_recreate,
    "warp.enable": _warp_enable,
    "warp.disable": _warp_disable,
    "warp.remove": _warp_remove,
    "warp.test": _warp_test,
    "warp.export_json": _warp_export_json,
    "cascade.awg.test": _cascade_awg_test,
    "cascade.xray.refresh": _cascade_xray_refresh,
    "cascade.ingress.refresh": _cascade_ingress_refresh,
    "cascade.service.start": _cascade_service_start,
    "cascade.service.stop": _cascade_service_stop,
    "cascade.service.restart": _cascade_service_restart,
    "cascade.service.status": _cascade_service_status,
    "tls.renew": _tls_renew,
    "tls.rollback": _tls_rollback,
    "mihomo.apply": _mihomo_apply,
    "mihomo.split.apply": _mihomo_split_apply,
    "mihomo.test": _mihomo_test,
    "mihomo.restart": _mihomo_restart,
    "mihomo.rollback": _mihomo_rollback,
    "mihomo.status": _mihomo_status,
    "awg.status": _awg_status,
    "xray.status": _xray_status,
    "xray.salamander.status": _xray_salamander_status,
    "nftables.status": _nftables_status,
    "system.diagnostics": _system_diagnostics,
    "runtime.contract": _runtime_contract_status,
    "runtime.awg3.repair.start": _awg3_runtime_repair_start,
    "backup.data.create": _data_backup_create,
    "backup.data.verify": _data_backup_verify,
    "backup.data.promote": _data_backup_promote,
    "backup.full.create": _full_backup_create,
    "backup.full.restore.start": _full_backup_restore_start,
    "backup.full.restore": _full_backup_restore,
}