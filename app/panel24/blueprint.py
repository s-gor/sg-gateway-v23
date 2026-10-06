from flask import Blueprint, render_template

from app.panel24.system import build_system_view
from app.panel24.connections import build_connections_view
from app.panel24.clients import build_clients_view, build_client_detail_view
from app.panel24.outbounds import build_outbounds_view
from app.panel24.routing import build_routing_view
from app.panel24.cascade import build_cascade_view
from app.panel24.security import build_security_view
from app.panel24.maintenance import build_maintenance_view
from app.panel24.help_view import build_help_view, build_help_topic_view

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


def _render(template: str, active_page: str, **context):
    return render_template(
        template,
        active_page=active_page,
        pages=PAGES,
        **context,
    )


def create_panel24_blueprint() -> Blueprint:
    bp = Blueprint(
        "panel24",
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/panel24-static",
    )

    @bp.get("/panel24")
    @bp.get("/panel24/system")
    def system():
        return _render("system.html", "system", system=build_system_view())

    @bp.get("/panel24/connections")
    def connections():
        return _render("connections.html", "connections", connections=build_connections_view())

    @bp.get("/panel24/clients")
    def clients():
        return _render("clients.html", "clients", clients=build_clients_view())

    @bp.get("/panel24/clients/<int:client_id>")
    def client_detail(client_id: int):
        client = build_client_detail_view(client_id)
        if client is None:
            return ("Client not found", 404)
        return _render("client_detail.html", "clients", client=client)

    @bp.get("/panel24/outbounds")
    def outbounds():
        return _render("outbounds.html", "outbounds", outbounds=build_outbounds_view())

    @bp.get("/panel24/routing")
    def routing():
        return _render("routing.html", "routing", routing=build_routing_view())

    @bp.get("/panel24/cascade")
    def cascade():
        return _render("cascade.html", "cascade", cascade=build_cascade_view())

    @bp.get("/panel24/security")
    def security():
        return _render("security.html", "security", security=build_security_view())

    @bp.get("/panel24/maintenance")
    def maintenance():
        return _render("maintenance.html", "maintenance", maintenance=build_maintenance_view())

    @bp.get("/panel24/help")
    def help():
        return _render("help.html", "help", help=build_help_view())

    @bp.get("/panel24/help/<slug>")
    def help_topic(slug: str):
        topic = build_help_topic_view(slug)
        if topic is None:
            return ("Help topic not found", 404)
        return _render("help_topic.html", "help", topic=topic)

    return bp
