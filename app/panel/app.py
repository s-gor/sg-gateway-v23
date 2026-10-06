from __future__ import annotations
from pathlib import Path
from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from app.config import load_config
from app.system_info import overview as system_overview

PAGES=(("system","System"),("connections","Connections"),("clients","Clients"),("outbounds","Outbounds"),("routing","Routing"),("cascade","Cascade"),("security","Security"),("maintenance","Maintenance"),("help","Практическая справка"))

def create_app():
    cfg=load_config()
    root=Path(__file__).resolve().parent
    app=Flask(__name__,template_folder=str(root/"templates"),static_folder=str(root/"static"),static_url_path="/static")
    app.secret_key=cfg.secret_key

    @app.before_request
    def guard():
        if request.path=="/health" or request.path.startswith("/static/") or request.endpoint=="login": return None
        if not session.get("sg_admin"): return redirect(url_for("login",next=request.path))
        return None

    @app.get("/health")
    def health(): return {"status":"ok","version":"24.01"}

    @app.route("/login",methods=["GET","POST"])
    def login():
        error=""
        if request.method=="POST":
            supplied=request.form.get("password","")
            if cfg.password_hash and check_password_hash(cfg.password_hash,supplied):
                session["sg_admin"]=True
                target=request.args.get("next") or "/system"
                if not target.startswith("/") or target.startswith("//"): target="/system"
                return redirect(target)
            error="Неверный пароль"
        return render_template("login.html",error=error)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    def root(): return redirect("/system")

    @app.get("/system")
    def system():
        return render_template("system.html",pages=PAGES,active_page="system",system=system_overview())

    def placeholder(slug):
        return render_template("placeholder.html",pages=PAGES,active_page=slug,page=slug)

    for slug,_ in PAGES:
        if slug=="system": continue
        app.add_url_rule(f"/{slug}",endpoint=slug,view_func=lambda slug=slug: placeholder(slug),methods=["GET"])

    return app

app=create_app()
