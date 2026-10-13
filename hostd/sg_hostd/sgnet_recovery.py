"""Privileged SG-Net recovery with delayed restart and preserved panel credentials."""
from __future__ import annotations

import base64
import json
import os
import pwd
import socket
import ssl
import subprocess
import time
from pathlib import Path

SERVICE = "sg-gateway-sgnet.service"
UNIT = Path("/etc/systemd/system/sg-gateway-sgnet.service")
CONFIG = Path("/etc/sg-gateway/sgnet/server.json")
TLS_DIR = CONFIG.parent / "tls"
RESTART_MARKER = CONFIG.parent / ".restart-required"
BINARY = Path("/usr/local/lib/sg-gateway/sgnet-server")
STREAM = Path("/etc/nginx/stream-conf.d/sg-gateway-443.conf")
DOMAIN = "dc1.casacam.net"
CERT = Path("/etc/letsencrypt/live") / DOMAIN / "fullchain.pem"
KEY = Path("/etc/letsencrypt/live") / DOMAIN / "privkey.pem"
LISTEN = ("127.0.0.1", 18443)
TLS_STATE = Path("/var/lib/sg-gateway/security/tls-state.json")

def _effective_tls_files():
    """Resolve the actual server domain; do not assume the Google hostname on VMware."""
    try:
        state = json.loads(TLS_STATE.read_text(encoding="utf-8"))
        domain = str(state.get("domain") or "")
        if state.get("https_ready") and domain:
            from re import fullmatch
            if not fullmatch(r"[A-Za-z0-9.-]+", domain):
                raise RuntimeError("Недопустимое имя домена SG-Net")
            return (domain, Path("/etc/letsencrypt/live") / domain / "fullchain.pem",
                    Path("/etc/letsencrypt/live") / domain / "privkey.pem")
    except (OSError, ValueError, TypeError):
        pass
    # Retain existing test and legacy recovery compatibility. On a new
    # VMware host, missing files are rejected rather than generating keys.
    return DOMAIN, CERT, KEY


UNIT_BODY = """[Unit]
Description=SG-Net isolated server for SG-Gateway (TLS 1.3 / ALPN sg-net/1)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=sgnet
Group=sgnet
ExecStart=/usr/local/lib/sg-gateway/sgnet-server -config /etc/sg-gateway/sgnet/server.json
Restart=on-failure
RestartSec=3
LimitNOFILE=8192
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
LockPersonality=true

[Install]
WantedBy=multi-user.target
"""


def _cmd(*args: str, timeout: int = 8) -> bool:
    try:
        return subprocess.run(args, capture_output=True, timeout=timeout,
                              check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _listener() -> bool:
    try:
        with socket.create_connection(LISTEN, timeout=0.7):
            return True
    except OSError:
        return False


def inspect_sgnet() -> dict:
    """Never expose credentials in the health result."""
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.is_file() else {}
        valid = (isinstance(data, dict)
                 and data.get("listen") == "127.0.0.1:18443"
                 and isinstance(data.get("devices"), dict)
                 and bool(data.get("cert_file")) and bool(data.get("key_file"))
                 and Path(str(data["cert_file"])).is_file()
                 and Path(str(data["key_file"])).is_file())
    except (OSError, ValueError, TypeError):
        valid = False
    active = _cmd("systemctl", "is-active", "--quiet", SERVICE, timeout=3)
    bound = _listener() if active else False
    pending = RESTART_MARKER.exists()
    missing = []
    if not UNIT.is_file():
        missing.append("unit")
    if not CONFIG.is_file() or not valid:
        missing.append("config")
    if not BINARY.is_file():
        missing.append("binary")
    return {
        "service_active": active, "port_listening": bound,
        "unit_present": UNIT.is_file(), "config_present": CONFIG.is_file(),
        "config_valid": valid, "binary_present": BINARY.is_file(),
        "ready": active and bound and not missing and not pending,
        "restart_required": pending,
        "needs_recovery": bool(missing), "missing": missing,
    }


def _exclusive_write(path: Path, body: bytes, mode: int, gid: int) -> None:
    """Fail closed on an existing path: never truncate saved credentials."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchmod(fd, mode)
        os.fchown(fd, 0, gid)
        with os.fdopen(fd, "wb", closefd=False) as file:
            file.write(body)
            file.flush()
            os.fsync(file.fileno())
    finally:
        os.close(fd)


def recover_sgnet() -> dict:
    """Recreate lost files but do NOT restart the active SG-Net process."""
    if CONFIG.exists() or CONFIG.is_symlink():
        raise RuntimeError("server.json уже существует: действующие ключи не перезаписываются")
    if not BINARY.is_file() or not os.access(BINARY, os.X_OK):
        raise RuntimeError("Бинарный файл SG-Net отсутствует")
    if not STREAM.is_file() or "sg-net/1" not in STREAM.read_text(encoding="utf-8"):
        raise RuntimeError("Маршрут SG-Net ALPN в Nginx не найден")
    domain, cert, key = _effective_tls_files()
    if not cert.is_file() or not key.is_file():
        raise RuntimeError("Сертификат SG-Net не найден: проверьте Security")
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(str(cert), str(key))
    except (OSError, ssl.SSLError) as exc:
        raise RuntimeError("Сертификат и ключ SG-Net несовместимы") from exc
    try:
        sgnet = pwd.getpwnam("sgnet")
    except KeyError as exc:
        raise RuntimeError("Системный пользователь sgnet отсутствует") from exc
    if UNIT.is_symlink():
        raise RuntimeError("Файл службы является ссылкой: восстановление отменено")
    from sg_hostd.client_runtime import _deployment_rows
    devices = {}
    for row in _deployment_rows("sgnet"):
        config = json.loads(row["config_json"] or "{}")
        device_id = "sggw-" + str(int(row["client_id"]))
        secret = str(config.get("secret_base64") or "")
        if config.get("device_id") != device_id or len(base64.b64decode(secret, validate=True)) != 32:
            raise RuntimeError("В базе обнаружен повреждённый ключ SG-Net")
        devices[device_id] = {"secret_base64": secret, "revoked": False}
    made: list[Path] = []
    try:
        CONFIG.parent.mkdir(parents=True, mode=0o750, exist_ok=True)
        os.chown(CONFIG.parent, 0, sgnet.pw_gid)
        os.chmod(CONFIG.parent, 0o750)
        if not RESTART_MARKER.exists():
            _exclusive_write(RESTART_MARKER, b"restart required after recovery\n", 0o640, sgnet.pw_gid)
            made.append(RESTART_MARKER)
        TLS_DIR.mkdir(mode=0o750, exist_ok=True)
        os.chown(TLS_DIR, 0, sgnet.pw_gid)
        os.chmod(TLS_DIR, 0o750)
        for src, dest, mode in ((cert, TLS_DIR / "fullchain.pem", 0o644),
                                (key, TLS_DIR / "privkey.pem", 0o640)):
            if not dest.exists():
                _exclusive_write(dest, src.read_bytes(), mode, sgnet.pw_gid)
                made.append(dest)
        body = json.dumps({
            "listen": "127.0.0.1:18443",
            "cert_file": str(TLS_DIR / "fullchain.pem"),
            "key_file": str(TLS_DIR / "privkey.pem"),
            "devices": devices,
        }, indent=2).encode() + b"\n"
        _exclusive_write(CONFIG, body, 0o640, sgnet.pw_gid)
        made.append(CONFIG)
        if not UNIT.exists():
            _exclusive_write(UNIT, UNIT_BODY.encode(), 0o644, 0)
            made.append(UNIT)
        if not _cmd("systemctl", "daemon-reload", timeout=12):
            raise RuntimeError("systemd daemon-reload не выполнен")
        if not _cmd("systemctl", "enable", SERVICE, timeout=12):
            raise RuntimeError("Не удалось включить автозапуск SG-Net")
    except Exception:
        for path in reversed(made):
            path.unlink(missing_ok=True)
        _cmd("systemctl", "daemon-reload", timeout=12)
        raise
    return {"restored": True, "device_count": len(devices), "restart_required": True,
            "message": "Файлы SG-Net восстановлены. Перезапустите SG-Net через Runtime. Старые тестовые ключи без резервной копии утрачены."}


def _tls_ready() -> bool:
    """Proof of real SG-Net TLS 1.3 + ALPN, not just an open TCP socket."""
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # Loopback-only liveness; cert checked during recovery.
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.set_alpn_protocols(["sg-net/1"])
        with socket.create_connection(LISTEN, timeout=1) as plain:
            with ctx.wrap_socket(plain, server_hostname=_effective_tls_files()[0]) as tls:
                return tls.version() == "TLSv1.3" and tls.selected_alpn_protocol() == "sg-net/1"
    except (OSError, ssl.SSLError):
        return False


def restart_sgnet() -> dict:
    """Wait for real TLS readiness after systemd returns, then clear the marker."""
    state = inspect_sgnet()
    if not all((state["config_valid"], state["unit_present"], state["binary_present"])):
        raise RuntimeError("Перезапуск заблокирован: сначала восстановите файлы SG-Net")
    if not _cmd("systemctl", "restart", SERVICE, timeout=20):
        raise RuntimeError("Ошибка перезапуска SG-Net: проверьте журнал службы")
    # systemd may return before the Go listener is accepting TLS handshakes.
    # Don't use an immediate is-active check; it races and can hang briefly.
    end = time.monotonic() + 25
    while time.monotonic() < end:
        if _tls_ready():
            RESTART_MARKER.unlink(missing_ok=True)
            return {"restarted": True, "message": "SG-Net runtime перезапущен; TLS 1.3 и ALPN sg-net/1 готовы"}
        time.sleep(0.5)
    raise RuntimeError("SG-Net не подтвердил готовность TLS 1.3 / ALPN sg-net/1 за 25 секунд")
