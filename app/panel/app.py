from __future__ import annotations

from pathlib import Path

from flask import Flask, Response, redirect, render_template, request, send_from_directory, session, url_for
from jinja2 import ChoiceLoader, FileSystemLoader
from werkzeug.security import check_password_hash

from app.cascade import configure_peer, overview as cascade_overview, select_channels, set_enabled, set_role
from app.clients import add_device, create_client, delete_client, delete_device, device_by_token, list_clients, rename_client, rename_device, subscription_text, toggle_client, toggle_device
from app.config import load_config
from app.connections import overview as connections_overview
from app.help_content import overview as help_overview
from app.maintenance import overview as maintenance_overview
from app.outbounds import overview as outbounds_overview
from app.routing import add_rule, delete_rule, overview as routing_overview
from app.security import overview as security_overview
from app.system_info import overview as system_overview


PAGES = (
    ("system", "System"),
    ("connections", "Connections"),
    ("clients", "Clients"),
    ("outbounds", "Outbounds"),
    ("routing", "Routing"),
    ("cascade", "Cascade"),
    ("security", "Security"),
    ("maintenance", "Maintenance"),
    ("help", "Практическая справка"),
)


def create_app() -> Flask:
    cfg = load_config()
    root = Path(__file__).resolve().parent

    app = Flask(
        __name__,
        template_folder=str(root / "templates"),
        static_folder=str(root / "static"),
        static_url_path="/static",
    )
    app.secret_key = cfg.secret_key

    web24_root = root.parent / "web24"
    app.jinja_loader = ChoiceLoader([
        FileSystemLoader(str(web24_root / "templates")),
        app.jinja_loader,
    ])

    @app.before_request
    def auth_guard():
        if request.path == "/health" or request.path.startswith("/static/") or request.path.startswith("/web24-static/"):
            return None
        if request.endpoint == "login":
            return None
        if not session.get("sg_admin"):
            return redirect(url_for("login", next=request.path))
        return None

    @app.get("/web24-static/<path:filename>")
    def web24_static(filename: str):
        return send_from_directory(web24_root / "static", filename)

    @app.get("/health")
    def health():
        return {"status": "ok", "version": "24.01"}

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = ""
        if request.method == "POST":
            supplied = request.form.get("password", "")
            if cfg.password_hash and check_password_hash(cfg.password_hash, supplied):
                session["sg_admin"] = True
                target = request.args.get("next") or "/system"
                if not target.startswith("/") or target.startswith("//"):
                    target = "/system"
                return redirect(target)
            error = "Неверный пароль"
        return render_template("login.html", error=error)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    def root_redirect():
        return redirect("/system")

    @app.get("/system")
    def system():
        return render_template("system.html", pages=PAGES, active_page="system", system=system_overview())

    @app.get("/connections")
    def connections():
        return render_template(
            "connections.html",
            pages=PAGES,
            active_page="connections",
            connections=connections_overview(),
        )

    @app.get("/clients")
    def clients():
        return render_template("clients.html", pages=PAGES, active_page="clients", clients=list_clients())

    @app.post("/clients/create")
    def clients_create():
        create_client(request.form.get("name", ""))
        return redirect("/clients")

    @app.post("/clients/<int:client_id>/devices")
    def clients_add_device(client_id: int):
        try:
            add_device(client_id, request.form.get("name", ""))
        except (KeyError, ValueError):
            pass
        return redirect("/clients")

    @app.post("/clients/<int:client_id>/rename")
    def clients_rename(client_id: int):
        try:
            rename_client(client_id, request.form.get("name", ""))
        except (KeyError, ValueError):
            pass
        return redirect("/clients")

    @app.post("/clients/<int:client_id>/toggle")
    def clients_toggle(client_id: int):
        try:
            toggle_client(client_id)
        except KeyError:
            pass
        return redirect("/clients")

    @app.post("/clients/<int:client_id>/devices/<device_id>/rename")
    def devices_rename(client_id: int, device_id: str):
        try:
            rename_device(client_id, device_id, request.form.get("name", ""))
        except (KeyError, ValueError):
            pass
        return redirect("/clients")

    @app.post("/clients/<int:client_id>/devices/<device_id>/toggle")
    def devices_toggle(client_id: int, device_id: str):
        try:
            toggle_device(client_id, device_id)
        except KeyError:
            pass
        return redirect("/clients")

    @app.post("/clients/<int:client_id>/devices/<device_id>/delete")
    def devices_delete(client_id: int, device_id: str):
        try:
            delete_device(client_id, device_id)
        except KeyError:
            pass
        return redirect("/clients")

    @app.get("/s/<token>")
    def device_subscription(token: str):
        found = device_by_token(token)
        if found is None:
            return Response("Not found\n", status=404, mimetype="text/plain")
        client, device = found
        return Response(subscription_text(client, device), mimetype="text/plain")

    @app.get("/qr/<token>.svg")
    def device_qr(token: str):
        found = device_by_token(token)
        if found is None:
            return Response("Not found\n", status=404, mimetype="text/plain")
        import io
        import qrcode
        import qrcode.image.svg
        payload = request.url_root.rstrip("/") + "/s/" + token
        image = qrcode.make(payload, image_factory=qrcode.image.svg.SvgPathImage)
        stream = io.BytesIO()
        image.save(stream)
        return Response(stream.getvalue(), mimetype="image/svg+xml")

    @app.post("/clients/<int:client_id>/delete")
    def clients_delete(client_id: int):
        delete_client(client_id)
        return redirect("/clients")

    @app.get("/outbounds")
    def outbounds():
        return render_template(
            "outbounds.html",
            pages=PAGES,
            active_page="outbounds",
            outbounds=outbounds_overview(),
        )

    @app.get("/routing")
    def routing():
        return render_template("routing.html", pages=PAGES, active_page="routing", routing=routing_overview())

    @app.post("/routing/add")
    def routing_add():
        add_rule(
            request.form.get("name", ""),
            request.form.get("destination", ""),
            request.form.get("outbound", "direct4"),
            request.form.get("family", "both"),
        )
        return redirect("/routing")

    @app.post("/routing/<int:rule_id>/delete")
    def routing_delete(rule_id: int):
        delete_rule(rule_id)
        return redirect("/routing")

    @app.get("/cascade")
    def cascade():
        return render_template(
            "cascade.html",
            pages=PAGES,
            active_page="cascade",
            cascade=cascade_overview(),
        )

    @app.post("/cascade/role")
    def cascade_role():
        set_role(request.form.get("role", ""))
        return redirect("/cascade")

    @app.post("/cascade/peer")
    def cascade_peer():
        configure_peer(request.form.get("name", ""), request.form.get("address", ""))
        return redirect("/cascade")

    @app.post("/cascade/channels")
    def cascade_channels():
        try:
            select_channels(request.form.getlist("channels"))
        except ValueError:
            pass
        return redirect("/cascade")

    @app.post("/cascade/toggle")
    def cascade_toggle():
        set_enabled(request.form.get("enabled") == "1")
        return redirect("/cascade")

    @app.get("/security")
    def security():
        return render_template(
            "security.html",
            pages=PAGES,
            active_page="security",
            security=security_overview(),
        )

    @app.get("/maintenance")
    def maintenance():
        return render_template(
            "maintenance.html",
            pages=PAGES,
            active_page="maintenance",
            maintenance=maintenance_overview(),
        )

    @app.get("/help")
    def help_page():
        return render_template("help.html", pages=PAGES, active_page="help", help=help_overview())

    return app


app = create_app()
