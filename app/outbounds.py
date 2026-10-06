from __future__ import annotations

from app.service_status import is_active


def overview() -> dict:
    return {
        "items": [
            {"id": "direct4", "title": "Direct IPv4", "state": "available", "note": "Выход через IPv4 сервера"},
            {"id": "direct6", "title": "Direct IPv6", "state": "available", "note": "Выход через IPv6 сервера"},
            {"id": "warp", "title": "WARP", "state": "active" if is_active("wg-quick@wgcf.service") else "off", "note": "Опциональный WARP outbound"},
            {"id": "block", "title": "Block", "state": "available", "note": "Явная блокировка правила"},
        ]
    }
