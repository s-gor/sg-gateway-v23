from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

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


def _password_ok(value: str) -> bool:
    supplied = str(value or "")
    hashed = os.getenv("SG_GATEWAY_ADMIN_PASSWORD_HASH", "").strip()
    plain = os.getenv("SG_GATEWAY_ADMIN_PASSWORD", "")
    if hashed:
        try:
            return check_password_hash(hashed, supplied)
        except Exception:
            return False
    return bool(plain) and supplied == plain


def create_app() -> Flask:
    root = Path(__file__).resolve().parent
    app = Flask(
        __name__,
        template_folder=str(root / "templates"),
        static_folder=str(root / "static"),
        static_url_path="/panel24-static",
    )
    app.secret_key = os.getenv("SG_GATEWAY_SECRET_KEY", "sg-gateway-23.04-change-me")

    @app.before_request
    def _auth_guard():
        if request.path.startswith("/panel24-static/") or request.path == "/health":
            return None
        if request.endpoint in {"login"}:
            return None
        if not session.get("sg_admin"):
            return redirect(url_for("login", next=request.path))
        return None

    @app.get("/health")
    def health():
        return {"status": "ok", "panel": "23.04-clean-v2"}

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = ""
        if request.method == "POST":
            if _password_ok(request.form.get("password", "")):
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

    def page(name: str):
        return render_template("page.html", active_page=name, pages=PAGES, page=name)

    for route, _title in PAGES:
        app.add_url_rule(
            f"/{route}",
            endpoint=route,
            view_func=lambda route=route: page(route),
            methods=["GET"],
        )

    return app


app = create_app()
