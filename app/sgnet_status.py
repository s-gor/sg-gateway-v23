"""Read-only SG-Net service health for Connections. No credentials or control paths."""
from __future__ import annotations

import socket
import subprocess


SGNET_SERVICE = "sg-gateway-sgnet.service"
SGNET_LISTEN = ("127.0.0.1", 18443)


def sgnet_status() -> dict[str, object]:
    """Check the isolated SG-Net add-on without modifying Gateway or devices."""
    try:
        service = subprocess.run(
            ["systemctl", "is-active", "--quiet", SGNET_SERVICE],
            capture_output=True,
            timeout=2,
            check=False,
        )
        active = service.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        active = False

    listening = False
    if active:
        try:
            with socket.create_connection(SGNET_LISTEN, timeout=0.7):
                listening = True
        except OSError:
            pass

    ready = active and listening
    message = (
        "Служба и внутренний порт доступны"
        if ready else
        ("Служба работает, но порт 18443 недоступен" if active
         else "Служба SG-Net не запущена")
    )
    return {
        "status": "ok" if ready else "unavailable",
        "service_active": active,
        "port_listening": listening,
        "message": message,
    }
