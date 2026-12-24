#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# SG-Gateway 23.07: isolated laboratory stage for Xray 26.12.22.
# NEVER replaces /usr/local/bin/xray, changes live config or restarts services.
VERSION='26.12.22'
SHA256='70d9c5eaee8950b117c1a00ee118ae1e65d3bfd4217c7447a4b37b0cb9d7d34e'
URL='https://github.com/XTLS/Xray-core/releases/download/v26.12.22/Xray-linux-64.zip'
MODE="\${1:---verify}"

say() { printf '[SG-Gateway Xray 26.12.22 LAB] %s\n' "$*"; }
fail() { say "ERROR: $*" >&2; exit 1; }

require_host() {
  [[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || fail 'Only Linux amd64 is supported'
  command -v curl >/dev/null || fail 'curl missing'
  command -v unzip >/dev/null || fail 'unzip missing'
  command -v sha256sum >/dev/null || fail 'sha256sum missing'
  [[ -x /usr/local/bin/xray ]] || fail 'No installed /usr/local/bin/xray'
  [[ "$(/usr/local/bin/xray version | head -1)" == Xray\ * ]] || fail 'Installed Xray version unavailable'
}
resolve_config() {
  local candidate
  for candidate in "\${SG_XRAY_CONFIG_PATH:-}" /usr/local/etc/xray/config.json /etc/xray/config.json; do
    if [[ -n "$candidate" && -f "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  fail 'Cannot locate active Xray JSON; set SG_XRAY_CONFIG_PATH to your actual config'
}
verify() {
  require_host
  say "Installed: $(/usr/local/bin/xray version | head -1)"
  local cfg
  cfg="$(resolve_config)"
  say "Candidate config path: $cfg (not modified)"
  say 'Version pinned to v26.12.22 and upstream SHA-256'
  say 'TURN is OFF. No production changes.'
}
stage() {
  verify
  local cfg dir zip candidate
  cfg="$(resolve_config)"
  dir="$(mktemp -d "\${TMPDIR:-/tmp}/sg-gateway-xray-261222.XXXXXXXX")"
  zip="$dir/Xray-linux-64.zip"
  candidate="$dir/xray"
  say 'Downloading exact upstream release...'
  curl --fail --location --retry 3 --connect-timeout 20 --max-time 240 \
    --output "$zip" "$URL" || fail 'Download failed; no production change'
  ( cd "$dir" && printf '%s  %s\n' "$SHA256" Xray-linux-64.zip | sha256sum --check --status ) \
    || fail 'Official release digest mismatch; no production change'
  unzip -tqq "$zip" || fail 'Invalid ZIP'
  unzip -p "$zip" xray > "$candidate" || fail 'Xray binary missing'
  chmod 700 "$candidate"
  local version
  version="$("$candidate" version | head -1)"
  [[ "$version" == "Xray $VERSION "* ]] || fail "Unexpected version: $version"
  say "Candidate: $version"
  # Candidate config test, no live changes; log remains private.
  if ! XRAY_LOCATION_ASSET="\${XRAY_LOCATION_ASSET:-/usr/local/share/xray}" \
      "$candidate" run -test -config "$cfg" >"$dir/config-test.log" 2>&1; then
    fail "Candidate rejected config; details in $dir/config-test.log (mode 0600). No production change"
  fi
  say 'Configuration compatibility: PASS'
  say "Staged candidate: $candidate"
  say "Private diagnostics: $dir/config-test.log"
  say 'Installed Xray, systemd, panel, Cascade, certs and clients UNCHANGED.'
  say 'No install mode exists in this LAB gate.'
}
case "$MODE" in
  --verify) verify ;;
  --stage) stage ;;
  *) printf 'Usage: %s --verify|--stage\n' "$0" >&2; exit 2 ;;
esac
