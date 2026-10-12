#!/usr/bin/env bash
# SG-Gateway 23.05 RUN11: compact card sizing, CSS-only update.
set -Eeuo pipefail
SELF="$(readlink -f "$0")"
PAYLOAD_SHA="@PAYLOAD_SHA256@"
MARKER="__SG_GATEWAY_RUN11_CARDS_CSS_PAYLOAD_V1__"
TARGET=/opt/sg-gateway/app/web/static/sg-ui-connections-v22-08.css
BACKUP_ROOT=/root/sg-gateway-panel-backups
MODE=install
if [[ "$#" -gt 0 ]]; then MODE="$1"; fi
for bin in awk tail sha256sum gzip mktemp install mv cp; do
  command -v "$bin" >/dev/null || { echo "[RUN11] Missing: $bin" >&2; exit 1; }
done
if [[ "$MODE" != "--verify-only" && "$EUID" -ne 0 ]]; then
  echo "[RUN11] Please run with sudo." >&2
  exit 1
fi
if [[ "$MODE" == "--verify-only" ]]; then
  STAGE="$(mktemp -d)"
else
  install -d -m 0700 "$BACKUP_ROOT"
  STAGE="$(mktemp -d "$BACKUP_ROOT/sgnet-cards-stage-XXXXXXXX")"
fi
trap 'rm -rf "$STAGE"' EXIT
LINE="$(awk -v marker="$MARKER" '$0==marker {print NR+1;exit}' "$SELF")"
[[ "$LINE" =~ ^[0-9]+$ ]] || { echo "[RUN11] No payload marker" >&2; exit 1; }
tail -n "+$LINE" "$SELF" > "$STAGE/cards.css.gz"
echo "$PAYLOAD_SHA  $STAGE/cards.css.gz" | sha256sum -c -
gzip -dc "$STAGE/cards.css.gz" > "$STAGE/cards.css"
grep -q "SG-Gateway 23.05 RUN11" "$STAGE/cards.css"
grep -q 'grid-template-columns: repeat(3, minmax(0, 1fr))' "$STAGE/cards.css"
if [[ "$MODE" == "--verify-only" ]]; then
  echo "[RUN11] OK: stylesheet verified, three-column layout preserved"
  exit 0
fi
[[ -f "$TARGET" ]] || { echo "[RUN11] Connections CSS missing; nothing changed" >&2; exit 1; }
[[ "$(cat /opt/sg-gateway/VERSION 2>/dev/null)" == "0.1.0-023.05" ]] || {
  echo "[RUN11] Requires SG-Gateway 23.05" >&2
  exit 1
}
grep -q 'AWG31 + NaiveProxy + SG-Net' "$TARGET" || {
  echo "[RUN11] RUN10 three-card layout missing; not replacing stylesheet" >&2
  exit 1
}
if cmp -s "$STAGE/cards.css" "$TARGET"; then
  echo "[RUN11] Already installed; no changes."
  exit 0
fi
install -d -m 0700 "$BACKUP_ROOT"
BACKUP="$(mktemp "$BACKUP_ROOT/sgnet-cards-before-RUN11-XXXXXXXX.css")"
cp -a "$TARGET" "$BACKUP"
rollback() {
  local rc=$?
  trap - ERR
  cp -a "$BACKUP" "$TARGET" || true
  echo "[RUN11] Failed; previous CSS restored from $BACKUP" >&2
  exit "$rc"
}
trap rollback ERR
install -m 0644 -o root -g root "$STAGE/cards.css" "$TARGET.new"
mv -f "$TARGET.new" "$TARGET"
cmp -s "$STAGE/cards.css" "$TARGET"
trap - ERR
echo "[RUN11] OK: cards evenly aligned with compact spacing and controls."
echo "[RUN11] CSS only; no service restart, no engine or Nginx changes."
echo "[RUN11] Backup: $BACKUP"
echo "[RUN11] Reload Connections with Ctrl+F5 to bypass cached CSS."
exit 0
