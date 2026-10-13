#!/usr/bin/env bash
# SG-Gateway host TCP defaults. Safe, optional and idempotent.
# Requires root. Applies to newly created TCP sockets; no service restarts.
set -u

if [[ "${SG_GATEWAY_ENABLE_BBR:-1}" == "0" ]]; then
  echo "[SG-Gateway] BBR: disabled by administrator (SG_GATEWAY_ENABLE_BBR=0)"
  exit 0
fi
if [[ "$(id -u)" != "0" ]]; then
  echo "[SG-Gateway] BBR: root is required" >&2
  exit 1
fi
if ! command -v sysctl >/dev/null 2>&1; then
  echo "[SG-Gateway] BBR: sysctl unavailable, keeping current algorithm" >&2
  exit 0
fi
if ! grep -qw bbr /proc/sys/net/ipv4/tcp_available_congestion_control 2>/dev/null; then
  if ! modprobe tcp_bbr 2>/dev/null; then
    echo "[SG-Gateway] BBR: kernel module unavailable; keeping current algorithm"
    exit 0
  fi
fi
if ! grep -qw bbr /proc/sys/net/ipv4/tcp_available_congestion_control; then
  echo "[SG-Gateway] BBR: not supported by this kernel; keeping current algorithm"
  exit 0
fi
config=/etc/sysctl.d/99-sg-gateway-bbr.conf
module_file=/etc/modules-load.d/sg-gateway-bbr.conf
mkdir -p /etc/sysctl.d /etc/modules-load.d
# Keep a user-selected queuing discipline: BBR works without forcing
# fq over an existing fq_codel setup.
printf '%s\n' 'net.ipv4.tcp_congestion_control = bbr' > "$config"
printf '%s\n' 'tcp_bbr' > "$module_file"
if sysctl -w net.ipv4.tcp_congestion_control=bbr >/dev/null; then
  echo "[SG-Gateway] BBR: active and persisted (qdisc left unchanged)"
else
  echo "[SG-Gateway] BBR: runtime apply failed; removing our policy" >&2
  rm -f "$config" "$module_file"
  exit 0
fi
