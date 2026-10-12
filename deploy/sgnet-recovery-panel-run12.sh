#!/usr/bin/env bash
# SG-Gateway 23.05 RUN12: SG-Net safe recovery controls, no SG-Net restart.
set -Eeuo pipefail
ROOT=/opt/sg-gateway
BACKUPS=/root/sg-gateway-panel-backups
MARKER=__SG_GATEWAY_RUN12_SGNET_RECOVERY_PAYLOAD__
EXPECTED=@PAYLOAD_SHA256@
FILES="app/production.pyc app/sgnet_status.pyc hostd/sg_hostd/app.pyc hostd/sg_hostd/sgnet_recovery.pyc app/web/templates/_sgnet_panel.html app/web/templates/connections.html"
SELF="$(readlink -f "$0")"
MODE=install
if [[ $# -gt 0 ]]; then MODE="$1"; fi
for cmd in tar gzip sha256sum awk tail python3 systemctl curl; do
  command -v "$cmd" >/dev/null || { echo "[RUN12] Missing $cmd"; exit 1; }
done
if [[ "$MODE" != "--verify-only" && "$EUID" -ne 0 ]]; then
  echo "[RUN12] Run via sudo bash" >&2
  exit 1
fi
if [[ "$MODE" == "--verify-only" ]]; then
  STAGE="$(mktemp -d)"
else
  install -d -m 0700 "$BACKUPS"
  STAGE="$(mktemp -d "$BACKUPS/sgnet-run12-stage-XXXXXXXX")"
fi
trap 'rm -rf "$STAGE"' EXIT
LINE="$(awk -v marker="$MARKER" '$0==marker {print NR+1;exit}' "$SELF")"
[[ "$LINE" =~ ^[0-9]+$ ]] || { echo "[RUN12] Missing embedded payload"; exit 1; }
tail -n "+$LINE" "$SELF" > "$STAGE/payload.tar.gz"
echo "$EXPECTED  $STAGE/payload.tar.gz" | sha256sum -c -
mkdir -p "$STAGE/contents"
tar -xzf "$STAGE/payload.tar.gz" -C "$STAGE/contents"
if [[ "$MODE" == "--verify-only" ]]; then
  for v in 3.12 3.14; do
    for rel in $FILES; do
      case "$rel" in
        *.pyc) test -f "$STAGE/contents/python$v/$rel";;
        *) test -f "$STAGE/contents/assets/$rel";;
      esac
    done
  done
  echo "[RUN12] OK: verified both Python packages and UI"
  exit 0
fi
[[ "$(cat "$ROOT/VERSION" 2>/dev/null)" == "0.1.0-023.05" ]] || {
  echo "[RUN12] Requires installed 23.05 RUN08 + panel RUN10"; exit 1;
}
grep -q "data-sgnet-panel" "$ROOT/app/web/templates/_sgnet_panel.html" || {
  echo "[RUN12] SG-Net panel RUN10 missing"; exit 1;
}
for service in sg-gateway.service sg-hostd.service; do
  systemctl is-active --quiet "$service" || { echo "[RUN12] $service inactive"; exit 1; }
done
PYVER="$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
[[ "$PYVER" == 3.12 || "$PYVER" == 3.14 ]] || { echo "[RUN12] Unsupported Python $PYVER"; exit 1; }
BACKUP="$(mktemp -d "$BACKUPS/sgnet-before-run12-XXXXXXXX")"
: > "$BACKUP/existing.txt"
: > "$BACKUP/new.txt"
for rel in $FILES; do
  case "$rel" in *.pyc) src="$STAGE/contents/python$PYVER/$rel";; *) src="$STAGE/contents/assets/$rel";; esac
  [[ -f "$src" ]] || { echo "[RUN12] Missing asset: $rel"; exit 1; }
  if [[ -f "$ROOT/$rel" ]]; then
    echo "$rel" >> "$BACKUP/existing.txt"
  else
    echo "$rel" >> "$BACKUP/new.txt"
  fi
done
tar -C "$ROOT" -cpf "$BACKUP/before.tar" -T "$BACKUP/existing.txt"
MUTATED=0
rollback() {
  local rc=$?
  trap - ERR
  if [[ "$MUTATED" == 1 ]]; then
    echo "[RUN12] Failure: restoring original panel/hostd modules" >&2
    tar -C "$ROOT" -xpf "$BACKUP/before.tar" || true
    while IFS= read -r rel; do rm -f "$ROOT/$rel"; done < "$BACKUP/new.txt"
    systemctl restart sg-hostd.service || true
    systemctl restart sg-gateway.service || true
  fi
  exit "$rc"
}
trap rollback ERR
MUTATED=1
for rel in $FILES; do
  case "$rel" in *.pyc) src="$STAGE/contents/python$PYVER/$rel";; *) src="$STAGE/contents/assets/$rel";; esac
  install -D -m 0644 -o root -g root "$src" "$ROOT/$rel"
done
systemctl restart sg-hostd.service
systemctl restart sg-gateway.service
check_http_json() {
  local url="$1" expected="$2"
  curl -fsS --max-time 3 "$url" 2>/dev/null | python3 -c 'import json,sys; data=sys.stdin.read(); j=json.loads(data) if data else {}; sys.exit(0 if j.get("service")==sys.argv[1] and j.get("status")=="ok" else 1)' "$expected" 2>/dev/null
}
healthy=0
for attempt in $(seq 1 20); do
  if systemctl is-active --quiet sg-hostd.service &&
     systemctl is-active --quiet sg-gateway.service &&
     check_http_json http://127.0.0.1:8090/health sg-hostd &&
     check_http_json http://127.0.0.1:18080/health sg-gateway-panel; then
    healthy=1; break
  fi
  sleep 1
done
[[ "$healthy" == 1 ]] || { echo "[RUN12] Panel/hostd health failed"; false; }
MUTATED=0
trap - ERR
echo "[RUN12] OK: SG-Net recovery button, readiness gate and Runtime restart button."
echo "[RUN12] SG-Net process, Nginx, other cores and network configuration not touched."
echo "[RUN12] Previous files: $BACKUP/before.tar"
echo "[RUN12] Open Connections; repair SG-Net before restarting its runtime."
exit 0  # Do not execute the appended self-extracting payload marker.
