"""SG-Gateway 23.07 CPU/Cascade low-overhead browser polling contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_cpu_refresh_uses_small_endpoint_instead_of_full_system_page():
    js = source("app/web/static/sg-cpu-breakdown-v1.js")
    assert 'fetch("/system/cpu-fragment"' in js
    assert "window.location.href" not in js
    assert "window.setInterval(() => refreshCpu(false), 20000);" in js
    html = source("app/web/templates/_cpu_card_2307.html")
    assert 'data-sg-cpu-card="1"' in html
    assert "resources.cpu" in html
    assert "resources.disk" not in html
    assert "health_checks" not in html


def test_cpu_only_route_does_not_read_full_dashboard():
    main = source("app/main.py")
    begin = main.index('    @app.get("/system/cpu-fragment")')
    end = main.index('    @app.get("/outbounds")', begin)
    route = main[begin:end]
    assert "collect_cpu_activity(" in route
    assert "_dashboard_resources(" not in route
    assert "_sg_gateway_system_context(" not in route
    assert "collect_health_checks(" not in route
    assert "Cache-Control" in route


def test_cascade_status_not_overpolled():
    js = source("app/web/static/sg-cascade-v23-02.js")
    assert "window.setInterval(refresh, 15000);" in js
    assert "window.setInterval(refreshLiveState, 15000);" in js
    assert "window.setInterval(() => refreshReadiness(" not in js
    assert "if (peerBusy || document.hidden) return;" in js
    assert "if (liveBusy || submitBusy || document.hidden" in js
    heartbeat = source("app/cascade/peer_heartbeat.py")
    peer = source("app/cascade/peer_state.py")
    assert "while " not in heartbeat
    assert "_start_peer_heartbeat" not in source("app/cascade/sidecar.py")
    assert "live_ttl_seconds: int = 45" in peer
    assert "refresh_peer_view()" in peer
