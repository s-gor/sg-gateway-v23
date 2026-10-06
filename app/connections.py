from __future__ import annotations

from app.service_status import is_active

PROTOCOLS = (
    ("awg31", "AmneziaWG 3.1", "UDP", "sg-gateway-awg31.service"),
    ("mieru", "Mieru", "TCP", "mihomo.service"),
    ("anytls", "AnyTLS", "TCP", "sg-gateway-singbox.service"),
    ("tuic", "TUIC v5", "UDP", "sg-gateway-singbox.service"),
    ("hysteria2", "Hysteria 2", "UDP", "xray.service"),
    ("xhttp_tls", "XHTTP TLS", "TCP", "xray.service"),
    ("naiveproxy", "NaiveProxy", "TCP", "sg-gateway-naiveproxy.service"),
)


def overview() -> dict:
    rows = []
    for key, title, transport, unit in PROTOCOLS:
        rows.append(
            {
                "id": key,
                "title": title,
                "transport": transport,
                "unit": unit,
                "active": is_active(unit),
                "public_port": 443,
            }
        )
    rows.append(
        {
            "id": "sgnet",
            "title": "SG-Net",
            "transport": "RESERVED",
            "unit": "",
            "active": False,
            "public_port": 443,
            "reserved": True,
        }
    )
    return {"protocols": rows, "active_count": sum(1 for row in rows if row.get("active"))}
