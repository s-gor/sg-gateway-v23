#!/usr/bin/env bash
# SG-GeoFiles 01 native panel integration only. No GeoFiles are activated.
set -Eeuo pipefail
export LC_ALL=C LANG=C
ROOT=/opt/sg-gateway
EXPECTED="@PAYLOAD_SHA256@"
MARKER="__SG_GEOFILES_01_PAYLOAD__"
MODE="${1:---install}"
if [[ $# -gt 1 || ( "$MODE" != "--verify-only" && "$MODE" != "--install" ) ]]; then
  echo "Usage: bash $0 [--verify-only|--install]" >&2; exit 2
fi
SELF="$(readlink -f "$0")"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
LINE="$(awk -v marker="$MARKER" '$0==marker{print NR+1;exit}' "$SELF")"
[[ "$LINE" =~ ^[0-9]+$ ]]
tail -n "+$LINE" "$SELF" > "$STAGE/payload.tar.gz"
echo "$EXPECTED  $STAGE/payload.tar.gz" | sha256sum -c --quiet -
tar -xzf "$STAGE/payload.tar.gz" -C "$STAGE"
for ver in 3.12 3.14; do
  test -s "$STAGE/python$ver/app/routing/geofiles.pyc"
done
test -s "$STAGE/assets/app/web/templates/_geofiles_panel.html"
test -s "$STAGE/build_sg_geofiles.py"
if [[ "$MODE" == "--verify-only" ]]; then
  echo "[SG-GeoFiles] Payload and both Python versions: PASS"; exit 0
fi
[[ "$EUID" -eq 0 ]] || { echo "[SG-GeoFiles] Use sudo bash $SELF" >&2; exit 1; }
[[ "$(cat "$ROOT/VERSION")" == "0.1.0-023.07" && "$(cat "$ROOT/BUILD-ID")" == "SOURCE-2307-261208-CANDIDATE18-FIX1" ]] || {
  echo "[SG-GeoFiles] Requires exact installed SG-Gateway 23.07.081226. Nothing changed." >&2; exit 1; }
"$ROOT/.venv/bin/python" - "$ROOT/2307-BUILD-PROVENANCE.json" <<'PY'
import json,sys
assert json.load(open(sys.argv[1]))["build_recipe_commit"] == "f8869eb75458d09c864624003fb991b885ef19a6"
PY
PYVER="$("$ROOT/.venv/bin/python" -c 'import sys; print("%s.%s"%sys.version_info[:2])')"
[[ "$PYVER" == "3.12" || "$PYVER" == "3.14" ]]
[[ ! -e "$ROOT/app/routing/geofiles.py" ]]
exec 9>/run/lock/sg-geofiles-panel-update.lock
flock -n 9 || { echo "[SG-GeoFiles] Another update in progress" >&2; exit 1; }
PORT="$(sed -nE 's/^SG_GATEWAY_PORT="?([0-9]+)"?$/\1/p' /etc/sg-gateway/sg-gateway.env | tail -1)"
[[ "$PORT" =~ ^[0-9]+$ && "$PORT" -gt 0 && "$PORT" -le 65535 ]]
for svc in sg-hostd.service sg-gateway.service xray.service; do
  systemctl is-active --quiet "$svc"
done
health() {
  systemctl is-active --quiet sg-hostd.service &&
  systemctl is-active --quiet sg-gateway.service &&
  systemctl is-active --quiet xray.service &&
  curl -fsS --max-time 3 "http://127.0.0.1:$PORT/health" |
  "$ROOT/.venv/bin/python" -c 'import json,sys; x=json.load(sys.stdin); assert x.get("service")=="sg-gateway-panel" and x.get("status")=="ok"'
}
health
FILES=(app/routing/geofiles.pyc app/web/templates/_geofiles_panel.html)
for rel in "${FILES[@]}"; do
  [[ -f "$ROOT/$rel" && ! -L "$ROOT/$rel" ]] || exit 1
done
mkdir -p -m 0700 /root/sg-geofiles-panel-backups
BACKUP="$(mktemp -d /root/sg-geofiles-panel-backups/before-XXXXXXXX)"
tar -C "$ROOT" -cpf "$BACKUP/previous-files.tar" "${FILES[@]}"
MUTATED=0
rollback() {
  rc="$1"
  trap - ERR INT TERM
  if [[ "$MUTATED" == 1 ]]; then
    echo "[SG-GeoFiles] Update failed; restoring previous panel files." >&2
    systemctl stop sg-gateway.service sg-hostd.service || true
    tar -C "$ROOT" -xpf "$BACKUP/previous-files.tar" || true
    systemctl start sg-hostd.service sg-gateway.service || true
    echo "[SG-GeoFiles] Backup: $BACKUP/previous-files.tar" >&2
  fi
  exit "$rc"
}
trap 'rollback $?' ERR
trap 'rollback 130' INT
trap 'rollback 143' TERM
MUTATED=1
systemctl stop sg-gateway.service sg-hostd.service
for rel in "${FILES[@]}"; do
  case "$rel" in
    *.pyc) SRC="$STAGE/python$PYVER/$rel";;
    *) SRC="$STAGE/assets/$rel";;
  esac
  TARGET="$ROOT/$rel"
  TEMP="$(mktemp "$TARGET.sggeo.XXXXXXXX")"
  install -m "$(stat -c '%a' "$TARGET")" -o "$(stat -c '%u' "$TARGET")" -g "$(stat -c '%g' "$TARGET")" "$SRC" "$TEMP"
  mv -fT "$TEMP" "$TARGET"
done
systemctl start sg-hostd.service sg-gateway.service
HEALTHY=0
for attempt in $(seq 1 20); do
  if health 2>/dev/null; then HEALTHY=1; break; fi
  sleep 1
done
(( HEALTHY == 1 ))
(cd "$ROOT"; PYTHONPATH="$ROOT:$ROOT/hostd" "$ROOT/.venv/bin/python" -c 'from app.routing.geofiles import _source; assert _source("sg_geofiles")["label"]=="SG-GeoFiles Hybrid"')
MUTATED=0
trap - ERR INT TERM
echo "[SG-GeoFiles] Panel integration installed. Active GeoFiles and Routing not modified."
echo "[SG-GeoFiles] Backup: $BACKUP/previous-files.tar"
echo "[SG-GeoFiles] Build the two DAT files on a development machine; upload through Routing -> GeoFiles -> SG-GeoFiles Hybrid."
exit 0
