#!/usr/bin/env bash
# Read-only SG-Net server transport diagnostics. Does not display device credentials.
set -u
export LC_ALL=C
UNIT="${SGNET_SERVICE:-sg-gateway-sgnet.service}"
HOST="${SGNET_HOST:-127.0.0.1}"
PORT="${SGNET_PORT:-18443}"
SNI="${SGNET_SNI:-}"
ALPN="${SGNET_ALPN:-sg-net/1}"
fail=0
warn=0
ok() { printf 'PASS  %s\n' "$1"; }
bad() { printf 'FAIL  %s\n' "$1"; fail=$((fail+1)); }
note() { printf 'WARN  %s\n' "$1"; warn=$((warn+1)); }
has() { command -v "$1" >/dev/null 2>&1; }
echo 'SG-Net / SG-Gateway read-only transport diagnostics'
if has systemctl; then
  if systemctl is-active --quiet "$UNIT"; then ok "systemd service $UNIT active"; else bad "systemd service $UNIT inactive"; fi
else
  note 'systemctl unavailable'
fi
if has ss; then
  if ss -H -ltn "( sport = :$PORT )" 2>/dev/null | grep -q .; then
    ok "TCP listener present on port $PORT"
  else
    bad "TCP listener missing on port $PORT"
  fi
else
  note 'ss unavailable: skipped listener check'
fi
if has nginx; then
  if nginx -t >/dev/null 2>&1; then ok 'nginx -t'; else bad 'nginx -t failed'; fi
  if nginx -T 2>/dev/null | grep -Fq "$ALPN"; then
    ok "Nginx config mentions ALPN $ALPN"
  else
    note "Nginx configuration does not visibly mention ALPN $ALPN (may be managed elsewhere)"
  fi
else
  note 'nginx command unavailable'
fi
if [[ -n "$SNI" ]]; then
  if ! has openssl; then
    note 'openssl unavailable: skipped external TLS check'
  elif ! has timeout; then
    note 'timeout unavailable: skipped external TLS check'
  else
    # A hostname must be supplied deliberately: do not infer one from credentials/config dumps.
    output="$(timeout 9 openssl s_client -connect "$SNI:443" -servername "$SNI" -alpn "$ALPN" -tls1_3 </dev/null 2>&1 || true)"
    if grep -q 'Protocol *: TLSv1.3\|New, TLSv1.3' <<<"$output"; then
      ok "TLS 1.3 handshake on $SNI:443"
    else
      bad "TLS 1.3 handshake failed on $SNI:443"
    fi
    if grep -Fq "ALPN protocol: $ALPN" <<<"$output"; then
      ok "ALPN $ALPN negotiated on $SNI:443"
    else
      bad "ALPN $ALPN not negotiated on $SNI:443"
    fi
    # Explicitly do not print openssl output: it may include public cert data and diagnostics.
    note 'TLS probe checks negotiation only, not SG-Net authentication or relay'
  fi
else
  note 'external handshake skipped; set SGNET_SNI=your.domain for TLS 443 test'
fi
printf '\nResult: %d failure(s), %d warning(s)\n' "$fail" "$warn"
if (( fail > 0 )); then exit 1; fi
exit 0
