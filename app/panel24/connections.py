from __future__ import annotations

from app.connections.settings import list_connection_settings
from app.security.tls import overview as tls_overview


def _status(enabled: bool, ready: bool = True) -> str:
    if not enabled:
        return "off"
    return "ok" if ready else "warning"


def build_connections_view() -> dict:
    try:
        settings = list_connection_settings(("mihomo", "amneziawg31", "xray"))
    except Exception:
        settings = {}
    try:
        tls = dict(tls_overview() or {})
    except Exception:
        tls = {}
    https_ready = bool(tls.get("https_ready"))

    awg = settings.get("amneziawg31")
    mihomo = settings.get("mihomo")
    xray = settings.get("xray")
    mihomo_cfg = dict(getattr(mihomo, "config", {}) or {})
    xray_cfg = dict(getattr(xray, "config", {}) or {})

    protocols = [
        {"id":"awg31","title":"AmneziaWG 3.1","engine":"AWG","transport":"UDP","port":getattr(awg,"port",587) if awg else 587,"state":_status(bool(getattr(awg,"enabled",False))),"note":"Основной UDP-транспорт."},
        {"id":"mieru","title":"Mieru","engine":"Mihomo","transport":"TCP","port":int(mihomo_cfg.get("mieru_port") or getattr(mihomo,"port",443) or 443),"state":_status(bool(getattr(mihomo,"enabled",False))),"note":"Отдельный listener Mihomo."},
        {"id":"anytls","title":"AnyTLS","engine":"sing-box","transport":"TCP/TLS","port":int(mihomo_cfg.get("anytls_port") or 443),"state":_status(bool(getattr(mihomo,"enabled",False)),https_ready),"note":"Использует HTTPS/TLS."},
        {"id":"tuic","title":"TUIC v5","engine":"sing-box","transport":"UDP/TLS","port":int(mihomo_cfg.get("tuic_port") or 443),"state":_status(bool(getattr(mihomo,"enabled",False)),https_ready),"note":"QUIC-транспорт; требует TLS."},
        {"id":"xhttp_tls","title":"XHTTP TLS","engine":"Xray","transport":"TCP/TLS","port":int(xray_cfg.get("xhttp_tls_port") or 443),"state":_status(bool(getattr(xray,"enabled",False)),https_ready),"note":"TLS-профиль Xray без Reality."},
        {"id":"hysteria2","title":"Hysteria 2","engine":"Xray","transport":"UDP/TLS","port":int(xray_cfg.get("hysteria2_port") or 443),"state":_status(bool(getattr(xray,"enabled",False)),https_ready),"note":"UDP/TLS профиль. Reality в новом UI не используется."},
    ]
    return {"https_ready":https_ready,"protocols":protocols,"active_count":sum(1 for x in protocols if x["state"]=="ok"),"warning_count":sum(1 for x in protocols if x["state"]=="warning")}
