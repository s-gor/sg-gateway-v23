#!/usr/bin/env bash
# SG-Gateway 23.06: isolated SG-Net TCP/18443, never a new public listener.
set -Eeuo pipefail
mode="${1:---prepare}"
[[ "$mode" == "--prepare" || "$mode" == "--activate" ]] || exit 2
[[ "$EUID" == 0 && "$(uname -m)" == x86_64 ]] || { echo "Root and linux/amd64 required" >&2; exit 2; }
target=/usr/local/lib/sg-gateway/sgnet-server
dir=/etc/sg-gateway/sgnet
tls=$dir/tls
config=$dir/server.json
unit=/etc/systemd/system/sg-gateway-sgnet.service
state=/var/lib/sg-gateway/security/tls-state.json
service=sg-gateway-sgnet.service
if [[ "$mode" == "--prepare" ]]; then
  src="${SGNET_SERVER_BINARY:-}"
  [[ -f "$src" && ! -L "$src" && -s "$src" ]] || { echo "Bundled SG-Net core missing" >&2; exit 2; }
  if [[ ! -e "$target" ]]; then
    install -d -m 0755 "$(dirname "$target")"
    install -m 0755 "$src" "$target"
  else
    echo "Existing SG-Net binary preserved; runtime upgrades use a separate procedure"
  fi
fi
[[ -x "$target" ]] || exit 2
if ! id -u sgnet >/dev/null 2>&1; then
  getent group sgnet >/dev/null || groupadd --system sgnet
  useradd --system --gid sgnet --home-dir /nonexistent --shell /usr/sbin/nologin sgnet
fi
install -d -m 0750 -o root -g sgnet "$dir" "$tls"
[[ ! -L "$unit" && ! -L "$config" ]] || { echo "Symlink unit/config denied" >&2; exit 2; }
if [[ ! -e "$unit" ]]; then
  cat > "$unit" <<'EOF'
[Unit]
Description=SG-Net private TLS 1.3 / ALPN sg-net/1
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
User=sgnet
Group=sgnet
ExecStart=/usr/local/lib/sg-gateway/sgnet-server -config /etc/sg-gateway/sgnet/server.json
Restart=on-failure
RestartSec=3
LimitNOFILE=8192
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
[Install]
WantedBy=multi-user.target
EOF
  chmod 0644 "$unit"
  systemctl daemon-reload
fi
domain="$(python3 - "$state" <<'PY'
import json,sys
from pathlib import Path
try:
 d=json.loads(Path(sys.argv[1]).read_text())
 print(str(d.get("domain") or "") if d.get("https_ready") else "")
except (OSError,ValueError,TypeError): print("")
PY
)"
if [[ -z "$domain" ]]; then
  echo "[23.06 SG-Net] PENDING: configure Security > HTTPS first; no extra ports opened"
  exit 0
fi
[[ "$domain" =~ ^[a-zA-Z0-9.-]+$ ]] || { echo "Invalid domain" >&2; exit 2; }
cert="/etc/letsencrypt/live/$domain/fullchain.pem"
key="/etc/letsencrypt/live/$domain/privkey.pem"
[[ -s "$cert" && -s "$key" ]] || { echo "[23.06 SG-Net] HTTPS files missing; pending"; exit 0; }
openssl x509 -in "$cert" -noout -checkhost "$domain" | grep -Fq 'does match certificate'
grep -Fq 'sg-net/1' /etc/nginx/stream-conf.d/sg-gateway-443.conf || { echo "ALPN route missing" >&2; exit 2; }
changed=0
for f in fullchain.pem privkey.pem; do
  source="$cert"; mode=0644
  [[ "$f" != privkey.pem ]] || { source="$key"; mode=0640; }
  if ! cmp -s "$source" "$tls/$f"; then
    tmp="$(mktemp "$tls/.tmp.XXXXXXXX")"
    install -m "$mode" -o root -g sgnet "$source" "$tmp"
    mv -f "$tmp" "$tls/$f"
    changed=1
  fi
done
if [[ ! -e "$config" ]]; then
  tmp="$(mktemp "$dir/.json.XXXXXXXX")"
  python3 - "$tmp" "$tls" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);d=Path(sys.argv[2])
p.write_text(json.dumps(dict(listen="127.0.0.1:18443",cert_file=str(d/"fullchain.pem"),key_file=str(d/"privkey.pem"),devices={}),indent=2)+"\n")
PY
  chown root:sgnet "$tmp";chmod 0640 "$tmp";mv -f "$tmp" "$config"
  changed=1
fi
if [[ "$changed" == 1 ]] || ! systemctl is-active --quiet "$service"; then
  systemctl enable "$service"
  systemctl restart "$service"
fi
for i in $(seq 1 25); do
  if systemctl is-active --quiet "$service" &&
    timeout 3 openssl s_client -connect 127.0.0.1:18443 -servername "$domain" -alpn sg-net/1 -tls1_3 </dev/null 2>/dev/null | grep -Fq 'ALPN protocol: sg-net/1'; then
    echo "[23.06 SG-Net] PASS: 127.0.0.1:18443 via 443 TCP, TLS1.3 ALPN sg-net/1"
    exit 0
  fi
  sleep 1
done
echo "[23.06 SG-Net] ERROR: service did not become TLS-ready" >&2
exit 1
