"""Production WSGI entrypoint for SG-Gateway 0.1.0-022.04+."""
from __future__ import annotations

from app.naiveproxy.integration import install as install_naiveproxy

# Register the 22.07 engine before repository/export modules are imported.
install_naiveproxy()

from app.clients.mieru_router_http import register_mieru_router_http
from app.clients.router_subscription_http import register_router_subscription
from app.clients.sg_subscription_http_v4 import register_sg_subscription
from app.main import app
from app.main import _CLIENT_SUBSCRIPTION_SOURCES
from app.sgnet_status import sgnet_status
from app.security.tls import overview as tls_overview
from flask import jsonify, request, redirect, url_for, flash
from app.hostd.client import run_hostd_command
from app.naiveproxy.http import register_naiveproxy_http
from app.runtime_ui import runtime_engine_state
from app.system_disk_cleanup_http import register_system_disk_cleanup
from app.xray.xmux_http import register_xmux_http


@app.context_processor
def _runtime_ui_helpers():
    return {"runtime_engine_state": runtime_engine_state}


# Extend SG Client subscription sources without modifying the RUN08-frozen main.py.
_CLIENT_SUBSCRIPTION_SOURCES.add("sgnet")


@app.context_processor
def _sgnet_client_readiness():
    if request.endpoint in {"clients", "client_detail"}:
        return {"sgnet_ready": sgnet_status()["status"] == "ok"}
    return {}


# app.production can be re-imported in tests; the Flask app is a singleton.
# Keep the status endpoint idempotent, like existing SG Subscription routes.
if "api_sgnet_status" not in app.view_functions:
    @app.get("/api/sgnet/status")
    def api_sgnet_status():
        # The panel's existing authentication applies to this endpoint.
        state = sgnet_status()
        state["host"] = str(tls_overview().get("domain") or "")
        return jsonify(state), 200 if state["status"] == "ok" else 503


# SG-Net standalone actions; keep RUN08 main.py frozen and unchanged.
if "sgnet_recover" not in app.view_functions:
    @app.post("/connections/sgnet/recover")
    def sgnet_recover():
        result = run_hostd_command("sgnet.recover", timeout=20)
        flash(result.message or "Операция SG-Net завершена",
              "success" if result.status == "ok" else "error")
        return redirect(url_for("connections") + "#sgnet-settings")


if "sgnet_restart" not in app.view_functions:
    @app.post("/connections/sgnet/restart")
    def sgnet_restart():
        result = run_hostd_command("sgnet.restart", timeout=30)
        flash(result.message or "Операция SG-Net завершена",
              "success" if result.status == "ok" else "error")
        return redirect(url_for("connections") + "#runtime-restart")


register_sg_subscription(app)
register_router_subscription(app)
register_mieru_router_http(app)
register_xmux_http(app)
register_system_disk_cleanup(app)
register_naiveproxy_http(app)
