from __future__ import annotations

import json
import os
from typing import Any

from app.connections.settings import get_connection_settings, update_connection_settings
from app.clients.repository import count_clients, create_client
from app.db import connect, get_database_path, init_db
from app.maintenance.seeded_admin_awg3 import mark_seeded_admin_pending

_PLACEHOLDER_PREFIXES = ("PLACEHOLDER_", "CHANGEME", "TODO")


def _text(name: str, default: str = "") -> str:
    return str(os.environ.get(name, default)).strip()


def _port(value: Any, fallback: int) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError):
        return fallback
    return port if 1 <= port <= 65535 else fallback


def _usable(value: Any) -> bool:
    text = str(value or "").strip()
    return bool(text) and not text.upper().startswith(_PLACEHOLDER_PREFIXES)


def _country(config: dict[str, Any], detected: str) -> None:
    if detected and detected != "unknown":
        config["country_code"] = detected


def _save(engine: str, host: str, port: int, config: dict[str, Any]) -> None:
    if not update_connection_settings(engine, host, port, config):
        raise RuntimeError(
            f"Не удалось сохранить {engine}: host={host!r}, port={port!r}"
        )


def _synchronize_xray_credentials(
    *,
    host: str,
    port: int,
    fingerprint: str,
    vless_encryption: str,
) -> int:
    synchronized = 0
    server_values = {
        "host": host,
        "port": int(port),
        "fingerprint": fingerprint,
        "vless_encryption": vless_encryption,
    }
    with connect() as connection:
        rows = connection.execute(
            "SELECT id, config_json FROM device_credentials WHERE engine = 'xray'"
        ).fetchall()
        for row in rows:
            try:
                config = json.loads(row["config_json"] or "{}")
            except (TypeError, ValueError, json.JSONDecodeError):
                config = {}
            if not isinstance(config, dict):
                config = {}
            changed = False
            for key, value in server_values.items():
                if config.get(key) != value:
                    config[key] = value
                    changed = True
            if not changed:
                continue
            connection.execute(
                "UPDATE device_credentials SET config_json = ? WHERE id = ?",
                (
                    json.dumps(config, ensure_ascii=False, sort_keys=True),
                    int(row["id"]),
                ),
            )
            synchronized += 1
    return synchronized


def seed_or_migrate() -> None:
    init_db()

    update_mode = _text("SG_UPDATE_MODE") == "1"
    public_host = _text("SG_SEED_PUBLIC_ADDRESS")
    if not public_host:
        raise RuntimeError("Публичный IP сервера не передан в инициализацию базы")

    country = _text("SG_GATEWAY_COUNTRY_CODE", "unknown").lower()
    vless_encryption = _text("SG_SEED_VLESS_ENCRYPTION")
    xray = get_connection_settings("xray")
    xray_config = dict(xray.config)
    # RUN33: retired Reality identity must not survive update/restore seeds.
    xray_config.pop("public_key", None)
    xray_config.pop("short_id", None)
    xray_host = str(xray.host or "").strip() or public_host
    xray_port = _port(xray.port, _port(_text("SG_SEED_XRAY_PORT"), 443))
    xray_config.setdefault("xhttp_tls_mode", "auto")
    _country(xray_config, country)
    if not _usable(xray_config.get("vless_encryption")):
        xray_config["vless_encryption"] = vless_encryption

    if not update_mode:
        xray_config.update(
            {
                "vless_encryption": vless_encryption,
                "xhttp_tls_enabled": False,
                "xhttp_tls_port": 8445,
                "xhttp_tls_path": "/sg-xhttp-tls",
                "xhttp_tls_mode": "auto",
                "hysteria2_enabled": False,
                "hysteria2_port": 8446,
            }
        )
    _save("xray", xray_host, xray_port, xray_config)

    # AWG2 and AWG3.0 are retired. They are intentionally not seeded here.
    # AWG3.1 is provisioned independently by the Stage3A migration after the
    # database and privileged host service are ready.

    mihomo = get_connection_settings("mihomo")
    mihomo_config = dict(mihomo.config)
    mihomo_host = str(mihomo.host or "").strip() or public_host
    mihomo_port = _port(mihomo.port, 2099)
    _country(mihomo_config, country)
    if not update_mode:
        mihomo_config.update(
            {
                "mieru_enabled": True,
                "mieru_port": 2099,
                "anytls_enabled": False,
                "anytls_port": 9443,
                "tuic_enabled": False,
                "tuic_port": 10453,
            }
        )
    _save("mihomo", mihomo_host, mihomo_port, mihomo_config)

    synchronized_credentials = _synchronize_xray_credentials(
        host=xray_host,
        port=xray_port,
        fingerprint=str(xray_config.get("fingerprint") or "firefox"),
        vless_encryption=vless_encryption,
    )

    created_admin = False
    if _text("SG_SEED_CREATE_ADMIN", "1") == "1" and count_clients() == 0:
        admin_client_id = create_client(
            "sg-admin",
            "amneziawg31,mihomo,sgclient",
        )
        if not admin_client_id:
            raise RuntimeError("Не удалось создать первого клиента sg-admin")
        created_admin = True
        if not update_mode:
            # Historical marker remains a compatibility no-op; it no longer
            # provisions AWG3.0.
            mark_seeded_admin_pending(get_database_path())

    mode = "migration" if update_mode else "seed"
    print(
        "Database "
        f"{mode}: OK; host={public_host}; country={country}; "
        f"xray_credentials_synchronized={synchronized_credentials}; "
        f"sg_admin_created={int(created_admin)}"
    )


if __name__ == "__main__":
    seed_or_migrate()
