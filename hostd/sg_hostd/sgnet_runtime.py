"""Apply SG-Net device credentials to the isolated server add-on.

Only IDs owned by the panel (sggw-*) are managed. Existing manually provisioned
devices are preserved. Never touch Nginx, UFW, SG-Gateway core units, or TLS files.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import tempfile
from pathlib import Path

from app.db import connect
from sg_hostd.client_runtime import (
    EngineResult, _deployment_rows, _set_engine_status, _set_failure_status,
    _status_snapshot,
)

SERVICE = "sg-gateway-sgnet.service"
CONFIG = Path("/etc/sg-gateway/sgnet/server.json")
UNIT = Path("/etc/systemd/system/sg-gateway-sgnet.service")
PREFIX = "sggw-"


def _run_service() -> bool:
    """Restart once, then wait for SG-Net TLS 1.3 + ALPN instead of racing systemd."""
    from sg_hostd.sgnet_recovery import _tls_ready
    try:
        result = subprocess.run(
            ["systemctl", "restart", SERVICE],
            capture_output=True, timeout=30, check=False,
        )
        if result.returncode:
            return False
    except (OSError, subprocess.TimeoutExpired):
        return False

    # systemctl may return before the Go listener finishes binding its port.
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if _tls_ready():
            return True
        time.sleep(0.5)
    return False

def _atomic_write(path: Path, body: bytes) -> None:
    stat = path.stat()
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".sgnet-", delete=False) as f:
            name = f.name
            os.fchmod(f.fileno(), stat.st_mode & 0o777)
            os.fchown(f.fileno(), stat.st_uid, stat.st_gid)
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def apply_sgnet():
    rows = _deployment_rows("sgnet")
    ids = [int(row["client_id"]) for row in rows]
    previous = _status_snapshot("sgnet")
    if not UNIT.is_file() or not CONFIG.is_file():
        if rows:
            return EngineResult("sgnet", False, "SG-Net не установлен: установите SG-Net addon", len(rows))
        return EngineResult("sgnet", True, "SG-Net не установлен, изменений нет", 0)

    try:
        # Validate ALL credentials before modifying the server configuration.
        managed = {}
        for row in rows:
            device_id = int(row["client_id"])
            config = json.loads(row["config_json"] or "{}")
            expected = PREFIX + str(device_id)
            if config.get("device_id") != expected:
                raise ValueError("Неверный ID устройства SG-Net")
            secret = str(config["secret_base64"])
            decoded = base64.b64decode(secret, validate=True)
            if len(decoded) != 32:
                raise ValueError("Неверная длина секрета SG-Net")
            managed[expected] = {"secret_base64": secret, "revoked": False}

        old_data = CONFIG.read_bytes()
        old = json.loads(old_data)
        if not isinstance(old, dict) or not isinstance(old.get("devices"), dict):
            raise ValueError("Некорректный исходный server.json SG-Net")
        # Never delete legacy manually provisioned devices, including the first Windows test.
        devices = {key: value for key, value in old["devices"].items() if not key.startswith(PREFIX)}
        devices.update(managed)
        candidate = {**old, "devices": devices}
        new_data = (json.dumps(candidate, ensure_ascii=False, indent=2) + "\n").encode()
        # Full client apply is common: never restart a working SG-Net server if
        # the device set is already correct. Preserve current TCP sessions.
        if candidate == old:
            live = subprocess.run(
                ["systemctl", "is-active", "--quiet", SERVICE],
                capture_output=True, timeout=4, check=False,
            ).returncode == 0
            if not live and rows:
                raise RuntimeError("SG-Net service is not active")
            _set_engine_status("sgnet", ids, "applied")
            return EngineResult("sgnet", True, "SG-Net: устройства без изменений", len(rows))

        _set_engine_status("sgnet", ids, "applying")
        _atomic_write(CONFIG, new_data)
        try:
            if not _run_service():
                raise RuntimeError("SG-Net не запустился после применения устройств")
        except Exception:
            _atomic_write(CONFIG, old_data)
            _run_service()
            raise
        _set_engine_status("sgnet", ids, "applied")
        return EngineResult("sgnet", True, f"SG-Net: устройства применены ({len(rows)})", len(rows))
    except Exception as exc:
        # Do not surface secrets or raw JSON in error messages.
        _set_failure_status("sgnet", ids, previous, runtime_restored=True)
        return EngineResult("sgnet", False, f"SG-Net: применение отклонено ({type(exc).__name__})", len(rows))
