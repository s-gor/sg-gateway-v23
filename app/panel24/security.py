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
    cert = tls.get("certificate") if isinstance(tls.get("certificate"), dict) else {}
    return {
        "panel": {
            "host": str(config.public_address or config.host),
            "port": int(config.public_port),
            "environment": str(config.environment),
            "password_default": bool(password_is_default()),
        },
        "tls": {
            "ready": bool(tls.get("https_ready")),
            "domain": str(tls.get("domain") or "Не настроен"),
            "public_url": str(tls.get("public_url") or "—"),
            "nginx_active": bool(tls.get("nginx_active")),
            "certbot_timer": bool(tls.get("certbot_timer")),
            "issuer": str(cert.get("issuer") or cert.get("issuer_name") or "—"),
            "expires": str(cert.get("not_after") or cert.get("expires_at") or "—"),
            "days_left": cert.get("days_left"),
            "last_action": str(tls.get("last_action") or "—"),
            "last_message": str(tls.get("last_message") or "—"),
            "updated_at": str(tls.get("updated_at") or "—"),
        },
    }
