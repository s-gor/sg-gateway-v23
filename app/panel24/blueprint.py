from flask import Blueprint, render_template

PAGES = (
    ("system", "System", "Состояние сервера"),
    ("connections", "Connections", "Транспортные протоколы"),
    ("clients", "Clients", "Клиенты и устройства"),
    ("outbounds", "Outbounds", "Выходные подключения"),
    ("routing", "Routing", "Маршрутизация"),
    ("cascade", "Cascade", "Каскад Gateway A → Gateway B"),
    ("security", "Security", "TLS и доступ"),
    ("maintenance", "Maintenance", "Резервные копии и обслуживание"),
    ("help", "Практическая справка", "Краткие инструкции"),
)


def create_panel24_blueprint() -> Blueprint:
    bp = Blueprint(
        "panel24",
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/panel24-static",
    )

    @bp.get("/panel24-preview")
    def preview_root():
        return render_template(
            "page.html",
            active_page="system",
            page_title="System",
            page_subtitle="Состояние сервера",
            pages=PAGES,
        )

    for key, title, subtitle in PAGES:
        endpoint = f"preview_{key}"

        def view(key=key, title=title, subtitle=subtitle):
            return render_template(
                "page.html",
                active_page=key,
                page_title=title,
                page_subtitle=subtitle,
                pages=PAGES,
            )

        bp.add_url_rule(
            f"/panel24-preview/{key}",
            endpoint=endpoint,
            view_func=view,
            methods=["GET"],
        )

    return bp
