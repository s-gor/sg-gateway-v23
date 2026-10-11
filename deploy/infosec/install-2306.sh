#!/usr/bin/env bash
# Installed from a checksum-verified SG-Gateway 23.06-dev RUN01 payload.
set -Eeuo pipefail
[[ $EUID -eq 0 ]] || { echo "[SG-Gateway] Run with sudo" >&2; exit 1; }
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INFO="$ROOT/infosec"
BASE="$ROOT/08-SG-Gateway-0.1.0-023.05.run"
[[ -f "$BASE" ]] || { echo "[SG-Gateway] RUN08 baseline missing" >&2; exit 2; }
[[ -f "$INFO/install-standalone-web-from-github.sh" ]] || { echo "[SG-Gateway] InfoSec web installer missing" >&2; exit 2; }
[[ -f "$ROOT/INFOSEC-SOURCE-SHA" ]] || { echo "[SG-Gateway] InfoSec identity missing" >&2; exit 2; }
SHA="$(cat "$ROOT/INFOSEC-SOURCE-SHA")"
[[ $SHA =~ ^[0-9a-f]{40}$ ]] || { echo "[SG-Gateway] Invalid source identity" >&2; exit 2; }

echo "[SG-Gateway] 23.06-dev / InfoSec · deployment"
if ! systemctl is-active --quiet sg-gateway || ! systemctl is-active --quiet sg-hostd; then
  echo "[SG-Gateway] Existing Gateway not active: installing preserved RUN08"
  bash "$BASE"
else
  echo "[SG-Gateway] Working Gateway detected: preserving existing deployment"
fi
systemctl is-active --quiet sg-gateway || { echo "[SG-Gateway] Gateway service is unavailable" >&2; exit 3; }
systemctl is-active --quiet sg-hostd || { echo "[SG-Gateway] Hostd service is unavailable" >&2; exit 3; }
[[ -f /opt/sg-gateway/app/web/templates/security.html ]] || {
  echo "[SG-Gateway] RUN08 Security template missing; refusing to modify a different release" >&2; exit 3;
}

echo "[SG-Gateway] InfoSec initial policy: autonomous bans disabled until administrator validates SSH access"
DROPIN="/etc/systemd/system/sg-infosec.service.d/23-06-bootstrap.conf"
if [[ ! -e "$DROPIN" ]]; then
  install -d -m 0755 "$(dirname "$DROPIN")"
  printf '[Service]\nEnvironment=SG_INFOSEC_AUTONOMOUS_DETECTION=0\n' > "$DROPIN"
  chmod 0644 "$DROPIN"
fi
systemctl daemon-reload

echo "[SG-Gateway] Installing SG-InfoSec core and standalone HTTPS panel from bundled source"
SG_INFOSEC_LOCAL_SOURCE="$INFO" \
SG_INFOSEC_WEB_PREBUILT_BINARY="$INFO/bin/sg-infosec-web" \
  bash "$INFO/install-standalone-web-from-github.sh" "$SHA"

echo "[SG-Gateway] Linking independent InfoSec console from Security"
python3 "$INFO/packaging/sg-gateway-2306-link.py"
systemctl restart sg-gateway.service
systemctl is-active --quiet sg-gateway.service || { echo "[SG-Gateway] Panel restart failed" >&2; exit 4; }
systemctl is-active --quiet sg-infosec.service || { echo "[SG-Gateway] InfoSec service failed" >&2; exit 4; }
systemctl is-active --quiet sg-infosec-enforcer.service || { echo "[SG-Gateway] InfoSec enforcer failed" >&2; exit 4; }
systemctl is-active --quiet sg-infosec-web.service || { echo "[SG-Gateway] InfoSec web failed" >&2; exit 4; }
curl -ksSf --max-time 10 https://127.0.0.1:64443/infosec/ | grep -Fqi 'SG InfoSec' || {
  echo "[SG-Gateway] InfoSec HTTPS readiness failed" >&2; exit 4;
}
echo "[SG-Gateway] RUN01 installed; Gateway + InfoSec services active."
echo "[SG-Gateway] Open Security, then SG-InfoSec. Port 64443/TCP must be reachable from your browser."
echo "[SG-Gateway] SSH auto-bans remain off for initial access validation; UFW and VPN rules unchanged."
