#!/usr/bin/env bash
set -Eeuo pipefail

DATA_DIR="/var/lib/sg-gateway"
PANEL_USER="sg-gateway"
PANEL_GROUP="sg-gateway"

install -d -o "$PANEL_USER" -g "$PANEL_GROUP" -m 0750 "$DATA_DIR"

for path in   "$DATA_DIR/sg-gateway.sqlite"   "$DATA_DIR/sg-gateway.sqlite-wal"   "$DATA_DIR/sg-gateway.sqlite-shm"
do
  [[ -e "$path" ]] || continue
  chown "$PANEL_USER:$PANEL_GROUP" "$path"
  chmod 0660 "$path"
done

# SQLite needs write permission on the containing directory for WAL/journal files.
runuser -u "$PANEL_USER" -- test -r "$DATA_DIR"
runuser -u "$PANEL_USER" -- test -w "$DATA_DIR"

if [[ -f "$DATA_DIR/sg-gateway.sqlite" ]]; then
  runuser -u "$PANEL_USER" --     /opt/sg-gateway/.venv/bin/python - "$DATA_DIR/sg-gateway.sqlite" <<'PY'
import sqlite3
import sys

path = sys.argv[1]
connection = sqlite3.connect(path)
try:
    row = connection.execute("PRAGMA quick_check").fetchone()
    if not row or str(row[0]).lower() != "ok":
        raise SystemExit("SQLite quick_check failed")
    connection.execute("BEGIN IMMEDIATE")
    connection.rollback()
finally:
    connection.close()
PY
fi
