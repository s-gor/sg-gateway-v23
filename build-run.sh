#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
BUILD_ID="$(tr -d '\r\n' < "$ROOT/BUILD-ID")"
OUT="${1:-$ROOT/SG-Gateway-$VERSION-$BUILD_ID.run}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
PAYLOAD="$TMP/payload.tar.gz"

tar -C "$ROOT" -czf "$PAYLOAD" VERSION BUILD-ID requirements.txt install.sh app deploy
PAYLOAD_SHA="$(sha256sum "$PAYLOAD" | awk '{print $1}')"

cat > "$OUT" <<EOF
#!/usr/bin/env bash
set -Eeuo pipefail
SELF="\$(readlink -f "\${BASH_SOURCE[0]}")"
LINE="\$(awk '/^__SG_GATEWAY_PAYLOAD__\$/ {print NR+1; exit}' "\$SELF")"
mkdir -p /opt/sg-gateway-bootstrap-tmp
TMP="\$(mktemp -d /opt/sg-gateway-bootstrap-tmp/sg2401.XXXXXX)"
trap 'rm -rf "\$TMP"' EXIT
tail -n +"\$LINE" "\$SELF" > "\$TMP/payload.tar.gz"
echo "$PAYLOAD_SHA  \$TMP/payload.tar.gz" | sha256sum -c -
tar -xzf "\$TMP/payload.tar.gz" -C "\$TMP"
exec bash "\$TMP/install.sh"
__SG_GATEWAY_PAYLOAD__
EOF

cat "$PAYLOAD" >> "$OUT"
chmod +x "$OUT"
sha256sum "$OUT"
