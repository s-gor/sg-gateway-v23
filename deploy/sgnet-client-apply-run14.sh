#!/usr/bin/env bash
# SG-Gateway 23.05 RUN14: apply readiness and permanent ALPN generation.
set -Eeuo pipefail
ROOT=/opt/sg-gateway
BACKUPS=/root/sg-gateway-panel-backups
MARKER=__SG_RUN14_PAYLOAD__
EXPECTED=@PAYLOAD_SHA256@
SELF="$(readlink -f "$0")"
MODE=install
if [[ $# -gt 0 ]]; then MODE="$1"; fi
for command in tar gzip awk tail sha256sum python3 bash; do
  command -v "$command" >/dev/null || { echo "[RUN14] $command missing"; exit 1; }
done
if [[ "$MODE" == "--verify-only" ]]; then
  WORK="$(mktemp -d)"
else
  [[ "$EUID" -eq 0 ]] || { echo "[RUN14] Use sudo bash"; exit 1; }
  install -d -m 0700 "$BACKUPS"
  WORK="$(mktemp -d "$BACKUPS/sgnet-stage-run14-XXXXXXXX")"
fi
trap 'rm -rf "$WORK"' EXIT
LINE="$(awk -v marker="$MARKER" '$0==marker {print NR+1;exit}' "$SELF")"
[[ "$LINE" =~ ^[0-9]+$ ]] || { echo "[RUN14] Embedded payload not found"; exit 1; }
tail -n "+$LINE" "$SELF" > "$WORK/payload.tar.gz"
echo "$EXPECTED  $WORK/payload.tar.gz" | sha256sum -c -
tar -xzf "$WORK/payload.tar.gz" -C "$WORK"
for version in 3.12 3.14; do
  test -f "$WORK/python$version/hostd/sg_hostd/sgnet_runtime.pyc"
done
test -f "$WORK/assets/deploy/configure-panel-access.sh"
bash -n "$WORK/assets/deploy/configure-panel-access.sh"
if [[ "$MODE" == "--verify-only" ]]; then
  echo "[RUN14] Payload and scripts verified"
  exit 0
fi
test "$(cat "$ROOT/VERSION" 2>/dev/null)" = "0.1.0-023.05" || {
  echo "[RUN14] Requires SG-Gateway 23.05 RUN12 / RUN13"; exit 1; }
PYVER="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
case "$PYVER" in 3.12|3.14) ;; *) echo "[RUN14] Unsupported Python $PYVER"; exit 1 ;; esac

# This patch depends on the TLS-ALPN probe introduced in RUN13.
if ! PYTHONPATH="$ROOT/hostd:$ROOT" python3 -c 'from sg_hostd.sgnet_recovery import _tls_ready' >/dev/null 2>&1; then
  echo "[RUN14] RUN13 SG-Net runtime readiness fix is required; install RUN13 first"
  exit 1
fi
SRC_PY="$WORK/python$PYVER/hostd/sg_hostd/sgnet_runtime.pyc"
SRC_SCRIPT="$WORK/assets/deploy/configure-panel-access.sh"
DST_PY="$ROOT/hostd/sg_hostd/sgnet_runtime.pyc"
DST_SCRIPT="$ROOT/deploy/configure-panel-access.sh"
test -f "$DST_PY" && test -f "$DST_SCRIPT" || {
  echo "[RUN14] SG-Net runtime or HTTPS generator missing"; exit 1; }
command -v systemctl >/dev/null
command -v curl >/dev/null
timeout 8 systemctl is-active --quiet sg-hostd.service || {
  echo "[RUN14] sg-hostd service inactive"; exit 1; }

BACKUP="$(mktemp -d "$BACKUPS/sgnet-before-run14-XXXXXXXX")"
cp -a "$DST_PY" "$BACKUP/sgnet_runtime.pyc"
cp -a "$DST_SCRIPT" "$BACKUP/configure-panel-access.sh"
CHANGED=0
rollback() {
  rc=$?
  trap - ERR
  if [[ "$CHANGED" == 1 ]]; then
    echo "[RUN14] Failed; restoring previous files" >&2
    cp -a "$BACKUP/sgnet_runtime.pyc" "$DST_PY" || true
    cp -a "$BACKUP/configure-panel-access.sh" "$DST_SCRIPT" || true
    timeout 30 systemctl restart sg-hostd.service || true
  fi
  echo "[RUN14] Backup remains: $BACKUP"
  exit "$rc"
}
trap rollback ERR
CHANGED=1
install -D -o root -g root -m 0644 "$SRC_PY" "$DST_PY"
install -D -o root -g root -m 0755 "$SRC_SCRIPT" "$DST_SCRIPT"
bash -n "$DST_SCRIPT"
timeout 30 systemctl restart sg-hostd.service

HEALTHY=0
for attempt in $(seq 1 20); do
  if curl -fsS --max-time 3 http://127.0.0.1:8090/health 2>/dev/null | \
     python3 -c 'import json,sys; p=json.load(sys.stdin);sys.exit(0 if p.get("service")=="sg-hostd" and p.get("status")=="ok" else 1)' 2>/dev/null; then
    HEALTHY=1
    break
  fi
  sleep 1
done
[[ "$HEALTHY" == 1 ]] || { echo "[RUN14] sg-hostd health failed"; false; }

CHANGED=0
trap - ERR
echo "[RUN14] OK: client apply waits up to 25s for SG-Net TLS 1.3 / ALPN readiness"
echo "[RUN14] OK: canonical HTTPS generator preserves SG-Net route sg-net/1 -> 18443"
echo "[RUN14] SG-Net, Nginx, Xray, Mihomo, Cascade, AWG and other cores not restarted."
echo "[RUN14] The existing live Nginx file was not modified."
echo "[RUN14] Backup: $BACKUP"
exit 0
