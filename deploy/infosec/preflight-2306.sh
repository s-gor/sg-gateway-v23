#!/usr/bin/env bash
# SG-Gateway 23.06-dev / SG-InfoSec: read-only installation preflight
# Does not change UFW, nftables, SSH or any running service.
set -Eeuo pipefail
errors=0
warn() { printf '[WARN] %s\n' "$*"; }
fail() { printf '[FAIL] %s\n' "$*"; errors=$((errors+1)); }
ok() { printf '[OK] %s\n' "$*"; }
command -v systemctl >/dev/null || fail "systemd is required"
command -v nft >/dev/null || warn "nft CLI missing (kernel inspection unavailable)"
command -v ss >/dev/null || fail "ss command required for SSH discovery"
for service in sg-gateway sg-hostd nginx; do
  if systemctl is-active --quiet "$service"; then ok "$service active"; else fail "$service not active"; fi
done
ssh_ports="$(ss -H -lntp 2>/dev/null | awk '/sshd/ {print $4}' | sed -nE 's/.*:([0-9]+)$/\1/p' | sort -nu | paste -sd, -)"
if [[ -z "$ssh_ports" ]]; then
  warn "Unable to discover sshd listening ports; installer must not activate nftables SSH enforcement"
else
  ok "SSH listener ports: $ssh_ports"
fi
if [[ -n "${SSH_CONNECTION:-}" ]]; then
  ok "Current SSH session detected"
else
  warn "No SSH_CONNECTION; verify remote recovery access before activation"
fi
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -qi '^Status: active'; then
  warn "UFW active: never change policy implicitly"
fi
if command -v nft >/dev/null; then
  if nft list table inet sg_infosec >/dev/null 2>&1; then
    warn "Existing inet sg_infosec detected: preserve and validate schema before modifications"
  else
    ok "No existing inet sg_infosec table"
  fi
fi
if (( errors )); then
  printf '[FAIL] %d preflight checks failed; installation must stop.\n' "$errors"
  exit 1
fi
printf '[OK] Read-only preflight complete. This is NOT authorization to enable SSH bans.\n'
