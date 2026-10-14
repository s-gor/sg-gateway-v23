#!/usr/bin/env bash
# SG-Net 1.1 transactional upgrade on an EXISTING working SG-Gateway.
# Only the sg-gateway-sgnet.service binary is replaced. No credentials or
# routing are changed. On any failure after the switch the previous binary
# is atomically restored and the service is restarted.
set -Eeuo pipefail
[[ $# == 3 ]] || { echo "Usage: $0 candidate-server candidate-client probe.py" >&2; exit 2; }
[[ $EUID -eq 0 && $(uname -m) == x86_64 ]] || { echo "Root linux/amd64 required" >&2; exit 2; }
SERVER="$(realpath "$1")"
CLIENT="$(realpath "$2")"
PROBE="$(realpath "$3")"
TARGET=/usr/local/lib/sg-gateway/sgnet-server
CONFIG=/etc/sg-gateway/sgnet/server.json
SERVICE=sg-gateway-sgnet.service
BACKUPS=/var/backups/sg-gateway/sgnet
for cmd in file sha256sum python3 systemctl install mktemp cmp realpath timeout; do
  command -v "$cmd" >/dev/null || { echo "Missing prerequisite $cmd" >&2; exit 2; }
done
for f in "$SERVER" "$CLIENT" "$PROBE" "$TARGET" "$CONFIG"; do
  [[ -f "$f" && ! -L "$f" ]] || { echo "Invalid/missing file: $f" >&2; exit 2; }
done
[[ -x "$TARGET" && -x "$SERVER" && -x "$CLIENT" ]] || { echo "SG-Net executables must be runnable" >&2; exit 2; }
[[ ! -L "$(dirname "$TARGET")" ]] || { echo "Symlinked binary directory denied" >&2; exit 2; }
file -b "$SERVER" | grep -qE 'ELF 64-bit.*x86-64' || { echo "Invalid server architecture" >&2; exit 2; }
file -b "$CLIENT" | grep -qE 'ELF 64-bit.*x86-64' || { echo "Invalid client architecture" >&2; exit 2; }
if cmp -s "$TARGET" "$SERVER"; then
  echo "SG-Net 1.1 already installed; no restart"
  exit 0
fi
systemctl is-active --quiet "$SERVICE" || { echo "Baseline SG-Net inactive; refusing replacement" >&2; exit 2; }
timeout 5 "$SERVER" -help >/dev/null 2>&1 || { echo "Candidate server self-check failed" >&2; exit 2; }
timeout 5 "$CLIENT" -help >/dev/null 2>&1 || { echo "Candidate client self-check failed" >&2; exit 2; }

echo "[SG-Net 1.1] Preflight: isolated test server and authenticated loopback relay"
python3 "$PROBE" --config "$CONFIG" --client "$CLIENT" --candidate "$SERVER"

umask 077
install -d -m 0700 "$BACKUPS"
BACKUP="$BACKUPS/sgnet-10-$(date -u +%Y%m%dT%H%M%SZ)-$$"
install -m 0755 "$TARGET" "$BACKUP"
sha256sum "$BACKUP" > "$BACKUP.sha256"
CONFIG_SHA="$(sha256sum "$CONFIG" | awk '{print $1}')"
new_file="$(mktemp "$(dirname "$TARGET")/.sgnet11-new.XXXXXXXX")"
swapped=0
committed=0
rollback() {
  local rc=$?
  trap - EXIT
  if (( swapped == 1 && committed == 0 )); then
    echo "[SG-Net 1.1] Failed health check. Automatic rollback begins." >&2
    local restore_file
    restore_file="$(mktemp "$(dirname "$TARGET")/.sgnet11-recovery.XXXXXXXX")" || exit 90
    if ! install -m 0755 "$BACKUP" "$restore_file" ||
       ! mv -f "$restore_file" "$TARGET" ||
       ! systemctl restart "$SERVICE" ||
       ! systemctl is-active --quiet "$SERVICE"; then
      echo "CRITICAL: automatic rollback failed; backup: $BACKUP" >&2
      exit 90
    fi
    if ! python3 "$PROBE" --config "$CONFIG" --client "$CLIENT"; then
      echo "CRITICAL: rollback service started but authenticated probe failed; backup: $BACKUP" >&2
      exit 91
    fi
    echo "[SG-Net 1.1] Old binary RESTORED; backup: $BACKUP" >&2
  fi
  [[ ! -e "$new_file" ]] || rm -f "$new_file"
  exit "$rc"
}
trap rollback EXIT

install -m 0755 "$SERVER" "$new_file"
mv -f "$new_file" "$TARGET"
swapped=1
systemctl restart "$SERVICE"
systemctl is-active --quiet "$SERVICE"
echo "[SG-Net 1.1] Verifying live transport and authenticated TCP relay"
python3 "$PROBE" --config "$CONFIG" --client "$CLIENT"
[[ "$(sha256sum "$CONFIG" | awk '{print $1}')" == "$CONFIG_SHA" ]] || {
  echo "SG-Net device configuration unexpectedly changed" >&2; exit 1;
}
systemctl is-active --quiet "$SERVICE"
committed=1
echo "[SG-Net 1.1] COMMITTED; previous core backup: $BACKUP"
sha256sum "$TARGET"
