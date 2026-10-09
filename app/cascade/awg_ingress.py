from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path


MARK = "0x2302"
TABLE = "10940"
PRIORITY = "10940"
TPROXY_PORT = 10491
SOCKS_PORT = 10492
NFT_TABLE = "sg_routing_ingress"
AWG_INTERFACES = ("awg0", "awg31")


def _interface_exists(name: str) -> bool:
    return _run(
        ["ip", "link", "show", "dev", name],
        check=False,
        timeout=5,
    ).returncode == 0


def active_awg_interfaces() -> tuple[str, ...]:
    return tuple(name for name in AWG_INTERFACES if _interface_exists(name))


def bridge_required() -> bool:
    """Return true only when AWG traffic must enter active Cascade routing."""
    try:
        from app.cascade import runtime as cascade_runtime

        if not cascade_runtime.enabled():
            return False
        if not cascade_runtime._routing_uses_cascade():
            return False
    except Exception:
        return False

    return bool(active_awg_interfaces())


class CascadeAwgIngressError(RuntimeError):
    pass


def _run(command: list[str], *, check: bool = True, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    if check and result.returncode != 0:
        raise CascadeAwgIngressError(
            (result.stderr or result.stdout or "command failed").strip()
        )
    return result


def _cleanup() -> None:
    _run(["nft", "delete", "table", "ip", NFT_TABLE], check=False)
    while True:
        result = _run(
            ["ip", "rule", "delete", "priority", PRIORITY],
            check=False,
        )
        if result.returncode != 0:
            break
    _run(["ip", "route", "flush", "table", TABLE], check=False)


def cleanup_runtime() -> None:
    """Idempotently remove every policy object owned by the AWG bridge."""
    _cleanup()


def _configure_policy() -> None:
    _run([
        "ip", "route", "replace", "local", "0.0.0.0/0",
        "dev", "lo", "table", TABLE,
    ])
    _run([
        "ip", "rule", "add", "priority", PRIORITY,
        "fwmark", MARK, "lookup", TABLE,
    ])


def _configure_nft() -> None:
    _run(["nft", "add", "table", "ip", NFT_TABLE])
    _run([
        "nft", "add", "chain", "ip", NFT_TABLE, "prerouting",
        "{", "type", "filter", "hook", "prerouting",
        "priority", "mangle", ";", "policy", "accept", ";", "}",
    ])
    for iface in active_awg_interfaces():
        for proto in ("tcp", "udp"):
            _run([
                "nft", "add", "rule", "ip", NFT_TABLE, "prerouting",
                "iifname", iface,
                "meta", "l4proto", proto,
                "tproxy", "to", f":{TPROXY_PORT}",
                "meta", "mark", "set", MARK,
                "accept",
            ])


def _config() -> dict:
    return {
        "log": {"level": "warn", "timestamp": True},
        "inbounds": [
            {
                "type": "tproxy",
                "tag": "awg-cascade-tcp",
                "listen": "0.0.0.0",
                "listen_port": TPROXY_PORT,
                "network": "tcp",
            },
            {
                "type": "tproxy",
                "tag": "awg-cascade-udp",
                "listen": "0.0.0.0",
                "listen_port": TPROXY_PORT,
                "network": "udp",
            },
        ],
        "outbounds": [
            {
                "type": "socks",
                "tag": "cascade",
                "server": "127.0.0.1",
                "server_port": SOCKS_PORT,
                "version": "5",
            }
        ],
        "route": {"final": "cascade"},
    }


def run() -> int:
    if not bridge_required():
        _cleanup()
        return 0

    binary = shutil.which("sing-box") or "/usr/local/bin/sing-box"
    if not Path(binary).is_file():
        raise CascadeAwgIngressError("sing-box не найден для AWG Cascade ingress")

    runtime = Path("/run/sg-gateway/cascade-awg-ingress")
    runtime.mkdir(parents=True, exist_ok=True)
    config_path = runtime / "awg-ingress.json"
    config_path.write_text(
        json.dumps(_config(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.chmod(config_path, 0o600)

    checked = _run([str(binary), "check", "-c", str(config_path)], check=False)
    if checked.returncode != 0:
        raise CascadeAwgIngressError(
            (checked.stderr or checked.stdout or "sing-box check failed").strip()
        )

    _cleanup()
    _configure_policy()
    _configure_nft()

    process = subprocess.Popen(
        [str(binary), "run", "-c", str(config_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    stopping = False

    def stop(*_args) -> None:
        nonlocal stopping
        stopping = True
        if process.poll() is None:
            process.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        returncode = process.wait()
        if returncode != 0 and not stopping:
            detail = process.stderr.read().strip() if process.stderr else ""
            raise CascadeAwgIngressError(
                detail or f"AWG Cascade ingress завершился с кодом {returncode}"
            )
        return 0
    finally:
        _cleanup()


def main() -> int:
    try:
        return run()
    except Exception as exc:
        print(f"SG Routing AWG ingress: {exc}", file=sys.stderr, flush=True)
        _cleanup()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
