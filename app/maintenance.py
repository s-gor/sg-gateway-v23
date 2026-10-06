from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.service_status import is_active

UNITS = (
    "sg-gateway.service",
    "xray.service",
    "mihomo.service",
    "sg-gateway-singbox.service",
    "sg-gateway-awg31.service",
    "sg-gateway-naiveproxy.service",
)


def overview() -> dict:
    services = [{"unit": unit, "active": is_active(unit)} for unit in UNITS]
    return {
        "services": services,
        "active_count": sum(1 for item in services if item["active"]),
        "total_count": len(services),
        "data_dir": str(Path("/var/lib/sg-gateway")),
        "now": datetime.now(timezone.utc).isoformat(),
    }
