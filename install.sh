#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PREFIX=/opt/sg-gateway
CONFIG_DIR=/etc/sg-gateway
DATA_DIR=/var/lib/sg-gateway
LOG_DIR=/var/log/sg-gateway
USER_NAME=sg-gateway
GROUP_NAME=sg-gateway

[[ $EUID -eq 0 ]] || { echo "Запустите через sudo"; exit 1; }

apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv openssl curl

getent group "$GROUP_NAME" >/dev/null || groupadd --system "$GROUP_NAME"
id "$USER_NAME" >/dev/null 2>&1 || useradd --system --gid "$GROUP_NAME" --home-dir "$DATA_DIR" --shell /usr/sbin/nologin "$USER_NAME"

install -d -m 0755 "$PREFIX"
install -d -m 0750 -o "$USER_NAME" -g "$GROUP_NAME" "$DATA_DIR" "$LOG_DIR"
install -d -m 0750 -o root -g "$GROUP_NAME" "$CONFIG_DIR"

rm -rf "$PREFIX/app" "$PREFIX/.venv"
cp -a "$ROOT/app" "$PREFIX/app"
cp "$ROOT/requirements.txt" "$PREFIX/requirements.txt"

python3 -m venv "$PREFIX/.venv"
"$PREFIX/.venv/bin/pip" install -q --disable-pip-version-check -r "$PREFIX/requirements.txt"

if [[ ! -f "$CONFIG_DIR/sg-gateway.env" ]]; then
  read -rsp "Пароль администратора (не менее 8 символов): " PASSWORD
  echo
  [[ ${#PASSWORD} -ge 8 ]] || { echo "Слишком короткий пароль"; exit 1; }
  SECRET="$(openssl rand -hex 32)"
  HASH="$("$PREFIX/.venv/bin/python" -c 'from werkzeug.security import generate_password_hash; import sys; print(generate_password_hash(sys.argv[1]))' "$PASSWORD")"
  cat > "$CONFIG_DIR/sg-gateway.env" <<EOF
SG_GATEWAY_SECRET_KEY=$SECRET
SG_GATEWAY_ADMIN_PASSWORD_HASH=$HASH
SG_GATEWAY_PORT=63443
EOF
  chmod 0640 "$CONFIG_DIR/sg-gateway.env"
  chown root:"$GROUP_NAME" "$CONFIG_DIR/sg-gateway.env"
fi

install -m 0644 "$ROOT/deploy/sg-gateway.service" /etc/systemd/system/sg-gateway.service
chown -R root:root "$PREFIX"
chmod -R a+rX "$PREFIX"

systemctl daemon-reload
systemctl enable --now sg-gateway.service

for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:63443/health >/dev/null; then
    echo "[SG-Gateway] 24.01 installed"
    exit 0
  fi
  sleep 1
done
echo "SG-Gateway не ответил на health-check" >&2
exit 1
