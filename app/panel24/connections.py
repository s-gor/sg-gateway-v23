from __future__ import annotations

from app.connections.public_endpoint import public_host
from app.connections.settings import list_connection_settings
from app.security.tls import overview as tls_overview
from app.single_edge import PUBLIC_TCP_PORT, PUBLIC_UDP_PORT


def _state(enabled: bool, ready: bool = True) -> str:
    if not enabled:
        return "off"
    return "ok" if ready else "warning"


def _endpoint(settings, port: int) -> str:
    host = public_host(getattr(settings, "host", "")) if settings else ""
    return f"{host}:{port}" if host else f":{port}"


def build_connections_view() -> dict:
    try:
        settings = list_connection_settings(("mihomo", "amneziawg31", "xray", "naiveproxy"))
    except Exception:
        settings = {}
    try:
        tls = dict(tls_overview() or {})
    except Exception:
        tls = {}

    https_ready = bool(tls.get("https_ready"))
    domain = str(tls.get("domain") or "")
    awg = settings.get("amneziawg31")
    mihomo = settings.get("mihomo")
    xray = settings.get("xray")
    naive = settings.get("naiveproxy")

    specs = [
        ("awg31","AmneziaWG 3.1","AWG","UDP",PUBLIC_UDP_PORT,bool(getattr(awg,"enabled",False)),True,"UDP через общий Single Edge."),
        ("mieru","Mieru","Mihomo","TCP",PUBLIC_TCP_PORT,bool(getattr(mihomo,"enabled",False)),True,"TCP через общий Single Edge."),
        ("anytls","AnyTLS","sing-box","TCP/TLS",PUBLIC_TCP_PORT,bool(getattr(mihomo,"enabled",False)),https_ready,"TLS через общий TCP/443."),
        ("tuic","TUIC v5","sing-box","UDP/TLS",PUBLIC_UDP_PORT,bool(getattr(mihomo,"enabled",False)),https_ready,"QUIC через общий UDP/443."),
        ("hysteria2","Hysteria 2","Xray","UDP/TLS",PUBLIC_UDP_PORT,bool(getattr(xray,"enabled",False)),https_ready,"UDP/TLS через общий UDP/443."),
        ("xhttp_tls","XHTTP TLS","Xray","TCP/TLS",PUBLIC_TCP_PORT,bool(getattr(xray,"enabled",False)),https_ready,"XHTTP через обычный TLS."),
        ("naiveproxy","NaiveProxy","NaiveProxy","TCP/TLS",PUBLIC_TCP_PORT,bool(getattr(naive,"enabled",False)),https_ready,"NaiveProxy через общий TCP/443."),
    ]

    protocols = []
    for pid,title,engine,transport,port,enabled,ready,note in specs:
        source = (
            awg if pid == "awg31"
            else naive if pid == "naiveproxy"
            else mihomo if pid in {"mieru","anytls","tuic"}
            else xray
        )
        protocols.append({
            "id":pid,
            "title":title,
            "engine":engine,
            "transport":transport,
            "port":port,
            "endpoint":_endpoint(source, port),
            "state":_state(enabled, ready),
            "note":note,
            "tls_required":transport.endswith("TLS"),
            "tls_ready":https_ready if transport.endswith("TLS") else True,
            "reserved":False,
        })

    protocols.append({
        "id":"sgnet",
        "title":"SG-Net",
        "engine":"SG",
        "transport":"RESERVED",
        "port":"—",
        "endpoint":"Резерв",
        "state":"reserved",
        "note":"Слот зарезервирован под SG-Net.",
        "tls_required":False,
        "tls_ready":True,
        "reserved":True,
    })

    return {
        "https_ready":https_ready,
        "domain":domain or "Не настроен",
        "protocols":protocols,
        "active_count":sum(1 for x in protocols if x["state"]=="ok"),
        "warning_count":sum(1 for x in protocols if x["state"]=="warning"),
        "off_count":sum(1 for x in protocols if x["state"]=="off"),
        "reserved_count":1,
    }
