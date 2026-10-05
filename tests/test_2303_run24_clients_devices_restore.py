from __future__ import annotations

import json
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOSTD = ROOT / "hostd"
if str(HOSTD) not in sys.path:
    sys.path.insert(0, str(HOSTD))

from app.db import SCHEMA
from sg_hostd import data_backup_runtime


def _make_db(path: Path, *, host: str, restored: bool) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript(SCHEMA)
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS sg_subscription_tokens (
                client_id INTEGER PRIMARY KEY,
                token TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS router_subscription_tokens (
                device_id INTEGER PRIMARY KEY,
                token TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        con.execute(
            "INSERT INTO connection_settings(engine, enabled, host, port, config_json) "
            "VALUES ('xray', 1, ?, 443, ?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(engine) DO UPDATE SET enabled=1, host=excluded.host, port=excluded.port, config_json=excluded.config_json",
            (host, json.dumps({"security":"reality","public_key":"DEST-PUB","short_id":"0123456789abcdef"})),
        )
        if restored:
            con.execute(
                "INSERT INTO clients(id,name,enabled,expires_at,created_at) VALUES (41,'Alice',1,NULL,'2026-10-01 00:00:00')"
            )
            devices = [
                (71, 41, "Основной доступ", 1),
                (72, 41, "Phone", 0),
                (73, 41, "Laptop", 0),
            ]
            for device_id, client_id, name, primary in devices:
                con.execute(
                    "INSERT INTO devices(id,client_id,name,enabled,expires_at,is_primary,last_seen_at,created_at) "
                    "VALUES (?,?,?,1,NULL,?,NULL,'2026-10-01 00:00:00')",
                    (device_id, client_id, name, primary),
                )
                payload = {
                    "uuid": f"00000000-0000-4000-8000-{device_id:012d}",
                    "profiles": ["reality_tcp"],
                    "client_name": "Alice" if primary else f"Alice · {name}",
                }
                con.execute(
                    "INSERT INTO device_credentials(id,device_id,engine,status,engine_object_id,config_json,rotated_at,created_at) "
                    "VALUES (?,?,?,?,?,?,NULL,'2026-10-01 00:00:00')",
                    (100 + device_id, device_id, "xray", "applied", payload["uuid"], json.dumps(payload)),
                )
                con.execute(
                    "INSERT INTO router_subscription_tokens(device_id,token) VALUES (?,?)",
                    (device_id, f"sgr1_device_{device_id}"),
                )
            con.execute(
                "INSERT INTO sg_subscription_tokens(client_id,token) VALUES (41,'sg1_client_41')"
            )
        else:
            con.execute(
                "INSERT INTO clients(id,name,enabled,expires_at,created_at) VALUES (1,'Destination old',1,NULL,'2026-10-01 00:00:00')"
            )
            con.execute(
                "INSERT INTO devices(id,client_id,name,enabled,expires_at,is_primary,last_seen_at,created_at) "
                "VALUES (1,1,'Основной доступ',1,NULL,1,NULL,'2026-10-01 00:00:00')"
            )
        con.commit()
    finally:
        con.close()


def test_run24_clients_keys_roundtrip_preserves_all_additional_devices(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source_out = tmp_path / "source-out"
    data_store = tmp_path / "data-store"
    work = tmp_path / "work"
    full_store = tmp_path / "full-store"
    for item in (source, destination, source_out, data_store, work, full_store):
        item.mkdir()

    _make_db(source / "sg-gateway.sqlite", host="old.example", restored=True)
    _make_db(destination / "sg-gateway.sqlite", host="new.example", restored=False)

    created = data_backup_runtime.create_data_backup_archive(
        source_data_dir=source,
        destination_dir=source_out,
    )
    shutil.copy2(
        Path(created["path"]),
        data_store / data_backup_runtime.RESTORE_UPLOAD_NAME,
    )

    monkeypatch.setattr(data_backup_runtime, "_data_backup_dir", lambda: data_store)
    monkeypatch.setattr(data_backup_runtime, "_work_dir", lambda: work)
    monkeypatch.setattr(data_backup_runtime, "assert_runtime_contract", lambda **kwargs: {"ok": True})
    monkeypatch.setattr(data_backup_runtime.full, "_data_dir", lambda: destination)
    monkeypatch.setattr(data_backup_runtime.full, "_destination_public_address", lambda: "new.example")
    monkeypatch.setattr(data_backup_runtime.full, "_restored_tls_state", lambda: {})
    monkeypatch.setattr(data_backup_runtime.full, "_ensure_dirs", lambda: None)
    monkeypatch.setattr(data_backup_runtime.full, "_backup_dir", lambda: full_store)

    promoted = data_backup_runtime.promote_uploaded_data_backup()
    extracted = tmp_path / "promoted"
    extracted.mkdir()
    data_backup_runtime.full._extract_archive(
        Path(promoted["full_restore_upload"]), extracted
    )
    db_path = extracted / "payload/var/lib/sg-gateway/sg-gateway.sqlite"

    con = sqlite3.connect(db_path)
    try:
        devices = con.execute(
            "SELECT id,name,is_primary FROM devices WHERE client_id=41 ORDER BY id"
        ).fetchall()
        credentials = con.execute(
            "SELECT device_id,engine,engine_object_id FROM device_credentials ORDER BY device_id"
        ).fetchall()
        router_tokens = con.execute(
            "SELECT device_id,token FROM router_subscription_tokens ORDER BY device_id"
        ).fetchall()
        client_token = con.execute(
            "SELECT token FROM sg_subscription_tokens WHERE client_id=41"
        ).fetchone()[0]
    finally:
        con.close()

    assert devices == [
        (71, "Основной доступ", 1),
        (72, "Phone", 0),
        (73, "Laptop", 0),
    ]
    assert [row[0] for row in credentials] == [71, 72, 73]
    assert all(row[1] == "xray" for row in credentials)
    assert router_tokens == [
        (71, "sgr1_device_71"),
        (72, "sgr1_device_72"),
        (73, "sgr1_device_73"),
    ]
    assert client_token == "sg1_client_41"


def test_run24_restore_keeps_devices_when_runtime_reconcile_throws() -> None:
    source = (
        ROOT / "hostd" / "sg_hostd" / "clients_keys_portable_restore_patch.py"
    ).read_text(encoding="utf-8")
    assert "except Exception as runtime_exc:" in source
    assert "Клиенты, устройства и ключи сохранены" in source
    runtime_except = source.split("except Exception as runtime_exc:", 1)[1]
    rollback = runtime_except.split("except Exception as restore_exc:", 1)[0]
    assert "raise runtime_exc" not in rollback
