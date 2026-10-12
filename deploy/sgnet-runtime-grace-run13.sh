#!/usr/bin/env bash
# SG-Gateway 23.05 RUN13 - SG-Net TLS ALPN readiness wait after restart.
set -Eeuo pipefail
ROOT=/opt/sg-gateway
BACKUPS=/root/sg-gateway-panel-backups
MARKER=__SG_RUN13_PAYLOAD__
EXPECTED=@PAYLOAD_SHA256@
SELF="$(readlink -f "$0")"
LINE="$(awk -v marker="$MARKER" '$0==marker {print NR+1;exit}' "$SELF")"
[[ "$LINE" =~ ^[0-9]+$ ]] || { echo "[RUN13] Embedded archive missing"; exit 1; }
MODE=install
if [[ $# -gt 0 ]]; then MODE="$1"; fi
if [[ "$MODE" == "--verify-only" ]]; then
  WORK="$(mktemp -d)"
else
  [[ $EUID == 0 ]] || { echo "[RUN13] Use sudo bash"; exit 1; }
  install -d -m 0700 "$BACKUPS"
  WORK="$(mktemp -d "$BACKUPS/run13-stage-XXXXXXXX")"
fi
trap 'rm -rf "$WORK"' EXIT
tail -n "+$LINE" "$SELF" > "$WORK/payload.tar.gz"
echo "$EXPECTED  $WORK/payload.tar.gz" | sha256sum -c -
tar -xzf "$WORK/payload.tar.gz" -C "$WORK"
if [[ "$MODE" == "--verify-only" ]]; then
  test -f "$WORK/python3.12/hostd/sg_hostd/sgnet_recovery.pyc"
  test -f "$WORK/python3.14/hostd/sg_hostd/sgnet_recovery.pyc"
  echo "[RUN13] Integrity and payload OK"
  exit 0
fi
PYVER="$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
case "$PYVER" in 3.12|3.14) ;; *) echo "[RUN13] Unsupported Python $PYVER"; exit 1;; esac
SRC="$WORK/python$PYVER/hostd/sg_hostd/sgnet_recovery.pyc"
TARGET="$ROOT/hostd/sg_hostd/sgnet_recovery.pyc"
[[ -f "$SRC" && -f "$TARGET" ]] || { echo "[RUN13] Requires SG-Gateway 23.05 RUN12"; exit 1; }
systemctl is-active --quiet sg-hostd.service || { echo "[RUN13] sg-hostd must be active"; exit 1; }
BACKUP="$(mktemp "$BACKUPS/sgnet-runtime-before-run13-XXXXXXXX.pyc")"
cp -a "$TARGET" "$BACKUP"
rollback() {
  rc=$?
  trap - ERR
  cp -a "$BACKUP" "$TARGET" || true
  timeout 30 systemctl restart sg-hostd.service || true
  echo "[RUN13] Hostd rollback attempted; original backup: $BACKUP" >&2
  exit "$rc"
}
trap rollback ERR
install -D -m 0644 -o root -g root "$SRC" "$TARGET"
timeout 30 systemctl restart sg-hostd.service
healthy=0
for i in $(seq 1 20); do
  if curl -fsS --max-time 3 http://127.0.0.1:8090/health | \
    python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("service")=="sg-hostd" and d.get("status")=="ok" else 1)' 2>/dev/null; then
    healthy=1
    break
  fi
  sleep 1
done
[[ "$healthy" == 1 ]] || { echo "[RUN13] Hostd health failed"; false; }
trap - ERR
echo "[RUN13] OK: SG-Net runtime restart checks TLS 1.3 ALPN sg-net/1 with 25s startup grace."
echo "[RUN13] SG-Net itself was NOT restarted. Other protocols and Nginx unchanged."
echo "[RUN13] Backup: $BACKUP"
exit 0
