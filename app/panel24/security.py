from __future__ import annotations

from app.config import load_config
from app.security.auth import password_is_default
from app.security.tls import overview as tls_overview


def build_security_view() -> dict:
    config = load_config()
    try:
        tls = dict(tls_overview() or {})
    except Exception:
        tls = {}
    return {
        "panel": {
            "host": str(config.public_address or config.host),
            "port": int(config.public_port),
            "environment": str(config.environment),
            "password_default": bool(password_is_default()),
        },
        "tls": {
            "ready": bool(tls.get("https_ready")),
            "domain": str(tls.get("domain") or tls.get("hostname") or "Не настроен"),
            "issuer": str(tls.get("issuer") or "—"),
            "expires": str(tls.get("expires_at") or tls.get("not_after") or "—"),
        },
    }
