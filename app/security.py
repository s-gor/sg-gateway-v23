from __future__ import annotations

import os
import socket

from app.config import load_config


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.35):
            return True
    except OSError:
        return False


def overview() -> dict:
    cfg = load_config()
    return {
        "panel_port": cfg.port,
        "panel_listening": _port_open(cfg.port),
        "https_ready": _port_open(443),
        "ports": [
            {"port": 22, "label": "SSH", "transport": "TCP"},
            {"port": 80, "label": "HTTP", "transport": "TCP"},
            {"port": 443, "label": "Single Edge", "transport": "TCP / UDP"},
            {"port": cfg.port, "label": "Panel", "transport": "TCP"},
        ],
        "environment": os.getenv("SG_GATEWAY_ENVIRONMENT", "production"),
    }
