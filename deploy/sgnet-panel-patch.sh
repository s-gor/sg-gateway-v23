#!/usr/bin/env bash
# Panel-only addon for SG-Gateway 23.05 RUN08; CI embeds tested bytecode/assets.
set -Eeuo pipefail
EXPECTED_SHA256="@PAYLOAD_SHA256@"
MARKER="__SG_GATEWAY_SGNET_PANEL_PAYLOAD_V1__"
ROOT=/opt/sg-gateway
TMP_ROOT=/root/sg-gateway-panel-backups
FILES="app/production.pyc app/sgnet_status.pyc app/clients/repository.pyc app/clients/exports.pyc app/clients/access.pyc app/clients/sg_subscription.pyc app/engines/provisioning.pyc hostd/sg_hostd/client_runtime.pyc hostd/sg_hostd/sgnet_runtime.pyc app/web/templates/connections.html app/web/templates/_sgnet_panel.html app/web/templates/_client_edit_dialogs.html app/web/templates/client_detail.html app/web/templates/clients.html app/web/static/sg-ui-connections-v22-08.css"
MODE="$*"
SELF="$(readlink -f "$0")"
for command in awk tail sha256sum tar python3 systemctl curl; do
  command -v "$command" >/dev/null || { echo "[SG-Net Panel] Missing command $command" >&2; exit 1; }
done
if [[ "$MODE" != "--verify-only" && "$EUID" -ne 0 ]]; then
  echo "[SG-Net Panel] Run with sudo bash $SELF" >&2
  exit 1
fi
if ! mkdir -p "$TMP_ROOT" 2>/dev/null; then
  [[ "$MODE" == "--verify-only" ]] || exit 1
  TMP_ROOT="$PWD"
fi
STAGE="$(mktemp -d "$TMP_ROOT/sgnet-panel-stage-XXXXXXXX")"
cleanup() { rm -rf "$STAGE"; }
trap cleanup EXIT
LINE="$(awk -v marker="$MARKER" '$0==marker{print NR+1;exit}' "$SELF")"
[[ "$LINE" =~ ^[0-9]+$ ]] || { echo "[SG-Net Panel] Payload marker missing" >&2; exit 1; }
tail -n "+$LINE" "$SELF" > "$STAGE/payload.tar.gz"
echo "$EXPECTED_SHA256  $STAGE/payload.tar.gz" | sha256sum -c -
tar -xzf "$STAGE/payload.tar.gz" -C "$STAGE"
PYVER="$(python3 -c 'import sys; print("%s.%s" % (sys.version_info.major, sys.version_info.minor))')"
if [[ "$MODE" == "--verify-only" ]]; then
  for version in 3.12 3.14; do
    for rel in $FILES; do
      case "$rel" in
        *.pyc) [[ -f "$STAGE/python$version/$rel" ]] || exit 1;;
        *) [[ -f "$STAGE/assets/$rel" ]] || exit 1;;
      esac
    done
  done
  echo "[SG-Net Panel] OK: authenticated payload and both Python bundles"
  exit 0
fi
[[ "$PYVER" == "3.12" || "$PYVER" == "3.14" ]] || { echo "[SG-Net Panel] Unsupported Python $PYVER" >&2; exit 1; }
[[ -d "$ROOT" && "$(cat "$ROOT/VERSION" 2>/dev/null)" == "0.1.0-023.05" && "$(cat "$ROOT/BUILD-ID" 2>/dev/null)" == "STABLE-02301" ]] || {
  echo "[SG-Net Panel] Requires installed SG-Gateway 23.05 RUN08; nothing changed" >&2
  exit 1
}
systemctl is-active --quiet sg-hostd.service
systemctl is-active --quiet sg-gateway.service
for rel in $FILES; do
  case "$rel" in
    *.pyc) SRC="$STAGE/python$PYVER/$rel";;
    *) SRC="$STAGE/assets/$rel";;
  esac
  [[ -f "$SRC" ]] || { echo "[SG-Net Panel] Missing $rel" >&2; exit 1; }
  case "$rel" in
    app/sgnet_status.pyc|hostd/sg_hostd/sgnet_runtime.pyc) ;;
    *.pyc) [[ -f "$ROOT/$rel" ]] || { echo "[SG-Net Panel] Existing bytecode missing: $rel" >&2; exit 1; };;
  esac
done
BACKUP="$(mktemp -d "$TMP_ROOT/sgnet-panel-before-XXXXXXXX")"
EXISTING="$BACKUP/existing.txt"
NEW="$BACKUP/new.txt"
: > "$EXISTING"
: > "$NEW"
for rel in $FILES; do
  if [[ -f "$ROOT/$rel" ]]; then
    echo "$rel" >> "$EXISTING"
  else
    echo "$rel" >> "$NEW"
  fi
done
tar -C "$ROOT" -cpf "$BACKUP/previous-files.tar" -T "$EXISTING"
MUTATED=0
rollback() {
  rc=$?
  trap - ERR
  if [[ "$MUTATED" == 1 ]]; then
    echo "[SG-Net Panel] Error: restoring $BACKUP/previous-files.tar" >&2
    tar -C "$ROOT" -xpf "$BACKUP/previous-files.tar" || true
    while IFS= read -r rel; do rm -f "$ROOT/$rel"; done < "$NEW"
    systemctl restart sg-hostd.service || true
    systemctl restart sg-gateway.service || true
  fi
  exit "$rc"
}
trap rollback ERR
MUTATED=1
for rel in $FILES; do
  case "$rel" in *.pyc) SRC="$STAGE/python$PYVER/$rel";; *) SRC="$STAGE/assets/$rel";; esac
  install -D -m 0644 -o root -g root "$SRC" "$ROOT/$rel"
done
systemctl restart sg-hostd.service
systemctl restart sg-gateway.service
healthy=0
for attempt in $(seq 1 15); do
  if systemctl is-active --quiet sg-hostd.service \
    && systemctl is-active --quiet sg-gateway.service \
    && curl -fsS --max-time 3 http://127.0.0.1:18080/health 2>/dev/null | python3 -c 'import json,sys; x=json.load(sys.stdin); sys.exit(0 if x.get("service")=="sg-gateway-panel" and x.get("status")=="ok" else 1)'; then
    healthy=1
    break
  fi
  sleep 1
done
(( healthy == 1 )) || { echo "[SG-Net Panel] Health check failed" >&2; false; }
MUTATED=0
trap - ERR
echo "[SG-Net Panel] OK: three protocol cards, SG-Net device controls and exports installed"
echo "[SG-Net Panel] Nginx, Cascade, AWG, Reality, all other cores and firewall unchanged"
echo "[SG-Net Panel] Backup: $BACKUP/previous-files.tar"
echo "[SG-Net Panel] Missing SG-Net addon leaves the new checkbox disabled"
exit 0
