#!/usr/bin/env bash
# SG-Gateway 23.06-dev / offline SG-InfoSec payload installer.
# Intended to run AFTER verification of RUN08 and a packaged binary payload.
# No downloads from private GitHub repositories; does not touch UFW/AWG/Cascade.
set -Eeuo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PAYLOAD="${1:-}"
[[ $EUID -eq 0 ]] || { echo "Root required" >&2; exit 1; }
[[ -n "$PAYLOAD" && -d "$PAYLOAD" ]] || { echo "usage: $0 /path/to/verified/infosec-payload" >&2; exit 2; }
for binary in sg-infosecd sg-infosec-enforcerd sg-infosecctl; do
  [[ -f "$PAYLOAD/bin/$binary" && -x "$PAYLOAD/bin/$binary" ]] || { echo "Missing binary: $binary" >&2; exit 3; }
done
[[ -f "$PAYLOAD/packaging/install.sh" ]] || { echo "Missing official SG-InfoSec package installer" >&2; exit 3; }
[[ -f "$PAYLOAD/PAYLOAD-SHA256SUMS" ]] || { echo "Missing locked payload SHA256 inventory" >&2; exit 3; }
(cd "$PAYLOAD" && sha256sum -c PAYLOAD-SHA256SUMS)
"$HERE/preflight-2306.sh"
# Explicit opt-in: do not activate automatic SSH bans on an unvalidated host.
[[ "${SG_INFOSEC_ENABLE_ENFORCEMENT:-0}" == 1 ]] || {
  echo "Payload verified. Enforcement is gated until SSH port and emergency access validation." 
  exit 0
}
[[ -n "${SG_INFOSEC_SSH_VALIDATED:-}" ]] || {
  echo "Missing SG_INFOSEC_SSH_VALIDATED; refusing enforcement" >&2
  exit 4
}
# Launch official installer only after verified source and explicit operator approval.
SG_INFOSEC_DAEMON_SOURCE="$PAYLOAD/bin/sg-infosecd" \
SG_INFOSEC_ENFORCER_SOURCE="$PAYLOAD/bin/sg-infosec-enforcerd" \
SG_INFOSEC_CTL_SOURCE="$PAYLOAD/bin/sg-infosecctl" \
  bash "$PAYLOAD/packaging/install.sh"
echo "SG InfoSec installed; verify operational health before enabling UI controls."
