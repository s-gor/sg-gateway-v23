from __future__ import annotations

import json
import sqlite3
import subprocess
from pathlib import Path

import app.db as db


ROOT = Path(__file__).resolve().parents[1]


def _fingerprint(database: Path) -> str:
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    marker = "<<'PYCLIENTFP'\n"
    start = installer.index(marker) + len(marker)
    end = installer.index("\nPYCLIENTFP", start)
    program = installer[start:end]
    result = subprocess.run(
        ["python3", "-", str(database)],
        input=program,
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


def _identity_db(path: Path) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript(
            """
            CREATE TABLE clients (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                enabled INTEGER NOT NULL,
                expires_at TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE devices (
                id INTEGER PRIMARY KEY,
                client_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                enabled INTEGER NOT NULL,
                expires_at TEXT,
                is_primary INTEGER NOT NULL,
                last_seen_at TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE device_credentials (
                id INTEGER PRIMARY KEY,
                device_id INTEGER NOT NULL,
                engine TEXT NOT NULL,
                status TEXT NOT NULL,
                engine_object_id TEXT,
                config_json TEXT,
                rotated_at TEXT,
                created_at TEXT NOT NULL
            );
            INSERT INTO clients VALUES
                (1, 'Alice', 1, NULL, '2026-01-01 00:00:00');
            INSERT INTO devices VALUES
                (1, 1, 'Основной доступ', 1, NULL, 1, NULL, '2026-01-01 00:00:00');
            """
        )
        con.execute(
            "INSERT INTO device_credentials VALUES (1,1,'xray','applied','uuid-1',?,NULL,'2026-01-01 00:00:00')",
            (
                json.dumps(
                    {
                        "uuid": "uuid-1",
                        "public_key": "public-1",
                        "short_id": "abcd",
                        "hysteria_auth": "auth-1",
                    },
                    sort_keys=True,
                ),
            ),
        )
        con.execute(
            "INSERT INTO device_credentials VALUES (2,1,'sgclient','applied','sgclient-1',?,NULL,'2026-01-01 00:00:00')",
            (
                json.dumps(
                    {"subscription_token": "stable-subscription-token-1234567890"},
                    sort_keys=True,
                ),
            ),
        )
        con.commit()
    finally:
        con.close()


def test_update_fingerprint_ignores_runtime_status_and_timestamps(tmp_path: Path) -> None:
    database = tmp_path / "sg-gateway.sqlite"
    _identity_db(database)
    before = _fingerprint(database)

    con = sqlite3.connect(database)
    try:
        con.execute("UPDATE devices SET last_seen_at='2026-10-03 13:00:00' WHERE id=1")
        con.execute(
            "UPDATE device_credentials SET status='checking', rotated_at='2026-10-03 13:01:00' WHERE id=1"
        )
        con.commit()
    finally:
        con.close()

    assert _fingerprint(database) == before


def test_update_fingerprint_detects_real_secret_rotation(tmp_path: Path) -> None:
    database = tmp_path / "sg-gateway.sqlite"
    _identity_db(database)
    before = _fingerprint(database)

    con = sqlite3.connect(database)
    try:
        payload = json.loads(
            con.execute("SELECT config_json FROM device_credentials WHERE id=1").fetchone()[0]
        )
        payload["uuid"] = "uuid-CHANGED"
        con.execute(
            "UPDATE device_credentials SET config_json=? WHERE id=1",
            (json.dumps(payload, sort_keys=True),),
        )
        con.commit()
    finally:
        con.close()

    assert _fingerprint(database) != before


def test_update_fingerprint_detects_subscription_token_rotation(tmp_path: Path) -> None:
    database = tmp_path / "sg-gateway.sqlite"
    _identity_db(database)
    before = _fingerprint(database)

    con = sqlite3.connect(database)
    try:
        payload = json.loads(
            con.execute("SELECT config_json FROM device_credentials WHERE id=2").fetchone()[0]
        )
        payload["subscription_token"] = "changed-subscription-token-0987654321"
        con.execute(
            "UPDATE device_credentials SET config_json=? WHERE id=2",
            (json.dumps(payload, sort_keys=True),),
        )
        con.commit()
    finally:
        con.close()

    assert _fingerprint(database) != before


def test_init_db_does_not_create_missing_legacy_sgclient_token(
    tmp_path: Path, monkeypatch
) -> None:
    database = tmp_path / "sg-gateway.sqlite"
    monkeypatch.setattr(db, "get_database_path", lambda: database)
    db.init_db()

    with db.connect() as con:
        con.execute(
            "INSERT INTO clients(name, enabled) VALUES ('Legacy', 1)"
        )
        client_id = int(con.execute("SELECT last_insert_rowid()").fetchone()[0])
        con.execute(
            "INSERT INTO devices(client_id, name, enabled, is_primary) VALUES (?, 'Основной доступ', 1, 1)",
            (client_id,),
        )
        device_id = int(con.execute("SELECT last_insert_rowid()").fetchone()[0])
        original = json.dumps(
            {"client_name": "Legacy", "format": "base64-links-v2"},
            sort_keys=True,
        )
        con.execute(
            """
            INSERT INTO device_credentials(
                device_id, engine, status, engine_object_id, config_json
            ) VALUES (?, 'sgclient', 'applied', 'sgclient-legacy', ?)
            """,
            (device_id, original),
        )

    before = _fingerprint(database)
    db.init_db()

    with db.connect() as con:
        after_json = con.execute(
            "SELECT config_json FROM device_credentials WHERE engine='sgclient'"
        ).fetchone()[0]

    assert after_json == original
    assert _fingerprint(database) == before
