#!/usr/bin/env bash
set -Eeuo pipefail

OUT="03-SG-Gateway-0.1.0-024.01-WEB24-CLIENTS.run"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/payload/app/panel" "$TMP/payload/app/web24"
cp app/panel/app.py "$TMP/payload/app/panel/app.py"
cp -a app/web24/. "$TMP/payload/app/web24/"

tar -C "$TMP/payload" -czf "$TMP/payload.tar.gz" app/panel/app.py app/web24

cat > "$OUT" <<'SH'
#!/usr/bin/env bash
set -Eeuo pipefail
[[ "${EUID:-$(id -u)}" -eq 0 ]] || { echo "[SG-Gateway] Запустите через sudo."; exit 1; }

ROOT="/opt/sg-gateway"
[[ -d "$ROOT/app/panel" ]] || { echo "[SG-Gateway] 24.01 не найден в /opt/sg-gateway"; exit 1; }

TS="$(date +%Y%m%d-%H%M%S)"
SELF="$(readlink -f "$0")"
LINE="$(awk '/^__SG_PAYLOAD_BELOW__$/ {print NR + 1; exit}' "$SELF")"
[[ -n "$LINE" ]] || { echo "[SG-Gateway] payload marker not found"; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

tail -n +"$LINE" "$SELF" > "$WORK/payload.tar.gz"
tar -xzf "$WORK/payload.tar.gz" -C "$WORK"

echo "[SG-Gateway] 03 WEB24 Clients update"

cp -a "$ROOT/app/panel/app.py" "$ROOT/app/panel/app.py.bak-$TS"
if [[ -d "$ROOT/app/web24" ]]; then
  cp -a "$ROOT/app/web24" "$ROOT/app/web24.bak-$TS"
fi

install -d -m 0755 "$ROOT/app/web24"
cp "$WORK/app/panel/app.py" "$ROOT/app/panel/app.py"
rm -rf "$ROOT/app/web24"
cp -a "$WORK/app/web24" "$ROOT/app/web24"

chown -R root:root "$ROOT/app/panel/app.py" "$ROOT/app/web24"
chmod -R a+rX "$ROOT/app/web24"
chmod a+r "$ROOT/app/panel/app.py"

systemctl restart sg-gateway.service

for i in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:63443/health >"$WORK/health" 2>/dev/null; then
    cat "$WORK/health"
    echo
    echo "[SG-Gateway] 03 WEB24 installed"
    exit 0
  fi
  sleep 1
done

echo "[SG-Gateway] Health check failed"
systemctl --no-pager --full status sg-gateway.service || true
exit 1
__SG_PAYLOAD_BELOW__
SH

cat "$TMP/payload.tar.gz" >> "$OUT"
chmod +x "$OUT"
sha256sum "$OUT" > "$OUT.sha256"
echo "$OUT"
sha256sum "$OUT"
