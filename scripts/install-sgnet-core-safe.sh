#!/usr/bin/env bash
set -Eeuo pipefail
# SG-Net core-only upgrade; requires prebuilt tested Linux amd64 binary.
SERVICE=sg-gateway-sgnet.service
TARGET=/usr/local/lib/sg-gateway/sgnet-server
CONFIG=/etc/sg-gateway/sgnet/server.json
CANDIDATE=${1:-}
[[ $EUID -eq 0 ]] || { echo 'Run as root' >&2; exit 2; }
[[ -n "$CANDIDATE" && -f "$CANDIDATE" && ! -L "$CANDIDATE" ]] || { echo 'Usage: sudo bash install-sgnet-core.sh /path/to/sgnet-server' >&2; exit 2; }
[[ -f "$TARGET" && -f "$CONFIG" ]] || { echo 'SG-Net baseline missing' >&2; exit 2; }
command -v file >/dev/null
command -v openssl >/dev/null
[[ $(uname -m) == x86_64 ]] || { echo 'Expected linux/amd64' >&2; exit 2; }
file -b "$CANDIDATE" | grep -Eq 'ELF 64-bit.*x86-64' || { echo 'Invalid candidate architecture' >&2; exit 2; }
systemctl is-active --quiet "$SERVICE" || { echo 'Baseline service inactive' >&2; exit 2; }
backup_dir=/var/backups/sg-gateway/sgnet
mkdir -p "$backup_dir"; chmod 700 "$backup_dir"
backup="$backup_dir/sgnet-server-$(date -u +%Y%m%dT%H%M%SZ)-$$.bak"
install -m 0755 "$TARGET" "$backup"
sha256sum "$backup" > "$backup.sha256"
tmp=$(mktemp "$(dirname "$TARGET")/.sgnet-new.XXXXXXXX")
installed=0
rollback() {
  status=$?
  trap - ERR INT TERM
  if (( installed == 0 )); then
    if [[ -f "$backup" ]]; then
      cp -f "$backup" "$tmp" || true
      chmod 0755 "$tmp" || true
      mv -f "$tmp" "$TARGET" || true
      systemctl restart "$SERVICE" || true
      echo "Rollback attempted: $backup" >&2
    fi
  fi
  exit "$status"
}
trap rollback ERR INT TERM
install -m 0755 "$CANDIDATE" "$tmp"
timeout 4 "$tmp" -h >/dev/null 2>&1
mv -f "$tmp" "$TARGET"
systemctl restart "$SERVICE"
for i in $(seq 1 30); do
  if systemctl is-active --quiet "$SERVICE" && 
    timeout 3 openssl s_client -connect 127.0.0.1:18443 -servername localhost -alpn sg-net/1 -tls1_3 </dev/null 2>/dev/null | grep -Fq 'ALPN protocol: sg-net/1'; then
    installed=1; trap - ERR INT TERM
    echo "PASS SG-Net TLS/ALPN. Backup: $backup"
    sha256sum "$TARGET"
    exit 0
  fi
  sleep 1
done
echo 'SG-Net did not become TLS-ready; rolling back' >&2
false
