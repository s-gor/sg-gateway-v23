from __future__ import annotations

TOPICS = (
    {
        "title": "System",
        "text": "Показывает состояние сервера: uptime, CPU, память, диск и load average.",
    },
    {
        "title": "Connections",
        "text": "Транспортные профили SG-Gateway используют общий публичный edge 443. SG-Net пока зарезервирован.",
    },
    {
        "title": "Clients",
        "text": "Клиент может иметь до четырёх устройств. Устройства и токены хранятся отдельно для каждого клиента.",
    },
    {
        "title": "Routing",
        "text": "Правила задают назначение, outbound и IP family: Both, IPv4 или IPv6.",
    },
    {
        "title": "Cascade",
        "text": "Gateway A направляет трафик через Gateway B. На Gateway A выбираются ровно четыре приоритетных канала.",
    },
)


def overview() -> dict:
    return {"topics": list(TOPICS)}
