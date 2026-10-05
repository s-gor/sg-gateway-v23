import sqlite3
from pathlib import Path

import pytest

from app import db


def test_connect_context_manager_closes_descriptor(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SG_GATEWAY_DATA_DIR", str(tmp_path))
    connection = db.connect()
    with connection as active:
        active.execute("CREATE TABLE IF NOT EXISTS t(id INTEGER PRIMARY KEY)")
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_many_context_managed_connections_do_not_accumulate_open_db_fds(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SG_GATEWAY_DATA_DIR", str(tmp_path))
    database = tmp_path / "sg-gateway.sqlite"

    with db.connect() as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS t(id INTEGER PRIMARY KEY)")

    proc_fd = Path("/proc/self/fd")
    if not proc_fd.is_dir():
        pytest.skip("/proc/self/fd is unavailable")

    def db_fds() -> int:
        count = 0
        for item in proc_fd.iterdir():
            try:
                if item.resolve() == database.resolve():
                    count += 1
            except OSError:
                pass
        return count

    before = db_fds()
    for _ in range(200):
        with db.connect() as connection:
            connection.execute("SELECT 1").fetchone()
    after = db_fds()
    assert after == before
