from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIT = (ROOT / "deploy/systemd/sg-gateway.service").read_text(encoding="utf-8")
REPAIR = (ROOT / "deploy/repair-panel-data-permissions.sh").read_text(encoding="utf-8")


def test_panel_service_repairs_sqlite_before_every_start() -> None:
    assert "StateDirectory=sg-gateway" in UNIT
    assert "StateDirectoryMode=0750" in UNIT
    assert "ExecStartPre=+/bin/bash /opt/sg-gateway/deploy/repair-panel-data-permissions.sh" in UNIT


def test_repair_is_narrow_and_covers_sqlite_wal_files() -> None:
    assert 'install -d -o "$PANEL_USER" -g "$PANEL_GROUP" -m 0750 "$DATA_DIR"' in REPAIR
    assert 'sg-gateway.sqlite-wal' in REPAIR
    assert 'sg-gateway.sqlite-shm' in REPAIR
    assert 'chown "$PANEL_USER:$PANEL_GROUP" "$path"' in REPAIR
    assert 'chmod 0660 "$path"' in REPAIR
    assert "chown -R" not in REPAIR


def test_repair_validates_real_panel_user_write_access() -> None:
    assert 'runuser -u "$PANEL_USER" -- test -w "$DATA_DIR"' in REPAIR
    assert "PRAGMA quick_check" in REPAIR
    assert 'connection.execute("BEGIN IMMEDIATE")' in REPAIR
