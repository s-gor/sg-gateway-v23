#!/usr/bin/env bash
# Local SG-Gateway 23.06 builder. Run as an ordinary Ubuntu 24.04/26.04 WSL2 user.
# Runner token is entered locally, hidden, and never persisted by this script.
set -Eeuo pipefail
die() { echo "[SG-Gateway Builder] ERROR: $*" >&2; exit 1; }
[[ "$EUID" -ne 0 ]] || die "Run as a normal user, not root"
[[ "$(uname -m)" == "x86_64" ]] || die "Requires Linux x86_64"
. /etc/os-release
[[ "$ID" == "ubuntu" && ( "$VERSION_ID" == "24.04" || "$VERSION_ID" == "26.04" ) ]] || die "Use Ubuntu 24.04 or 26.04 in Windows WSL2"
if ! grep -qi microsoft /proc/version && ! grep -qi microsoft /proc/sys/kernel/osrelease; then
  echo "[SG-Gateway Builder] NOTE: Running on native Ubuntu rather than WSL2; continuing."
fi
echo "[SG-Gateway Builder] Detected Ubuntu $VERSION_ID on $(uname -m)"
command -v sudo >/dev/null || die "sudo is required for installing dependencies"
sudo -v || die "No sudo access"
echo "[SG-Gateway Builder] Installing build dependencies..."
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  ca-certificates curl git jq wget zip unzip tar xz-utils zstd file \
  gcc g++ make build-essential python3 python3-venv python3-pip \
  libicu-dev libssl-dev libunwind8 libkrb5-3
VENV="$HOME/.sg-gateway-builder-venv"
if [[ ! -x "$VENV/bin/python" ]]; then python3 -m venv "$VENV"; fi
"$VENV/bin/python" -m pip -q install --upgrade pip playwright
# Install Chromium system dependencies before non-root GitHub Actions begins.
# Playwright may use its Ubuntu 24.04 dependency fallback on new Ubuntu 26.04.
sudo "$VENV/bin/python" -m playwright install-deps chromium || \
  die "Playwright dependencies could not be installed. Paste the error output (without tokens) for a targeted fix."

space="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
[[ "$space" -ge 8388608 ]] || die "Need at least 8 GiB available disk space"
RUNNER_DIR="$HOME/sg-gateway-actions-runner"
mkdir -p "$RUNNER_DIR"
cd "$RUNNER_DIR"
if [[ ! -x ./config.sh ]]; then
  META="$(mktemp)"
  trap 'rm -f "$META"' EXIT
  curl -fsSL --retry 3 \
    -H "Accept: application/vnd.github+json" \
    https://api.github.com/repos/actions/runner/releases/latest -o "$META"
  mapfile -t INFO < <(python3 - "$META" <<'PY'
import json,re,sys
j=json.load(open(sys.argv[1],encoding="utf-8"))
a=[x for x in j.get("assets",[]) if re.fullmatch(r"actions-runner-linux-x64-[0-9.]+\.tar\.gz",str(x.get("name","")))]
if len(a)!=1: raise SystemExit("Cannot locate official runner for Linux x64")
print(a[0]["browser_download_url"])
print(a[0].get("digest") or "")
PY
  )
  [[ "${#INFO[@]}" -eq 2 ]] || die "Unable to parse official GitHub runner release metadata"
  [[ "${INFO[0]}" == https://github.com/actions/runner/releases/download/* ]] || die "Invalid runner download URL"
  curl -fL --retry 3 "${INFO[0]}" -o runner.tgz
  if [[ "${INFO[1]}" =~ ^sha256:([0-9a-f]{64})$ ]]; then
    printf '%s  runner.tgz\n' "${BASH_REMATCH[1]}" | sha256sum -c - || die "Runner SHA256 mismatch"
  else
    echo "WARNING: GitHub API did not provide runner digest; verify from the GitHub Runners page."
  fi
  tar -xzf runner.tgz
  rm -f runner.tgz
fi

if [[ ! -f .runner ]]; then
  echo
  echo "Open: https://github.com/s-gor/sg-gateway-v23/settings/actions/runners/new"
  echo "Select Linux -> x64. Copy the TOKEN from the ./config.sh --token line."
  echo "Do not send that token to ChatGPT."
  read -r -s -p "Paste registration token here (hidden): " RUNNER_TOKEN
  echo
  [[ -n "$RUNNER_TOKEN" ]] || die "Token is required"
  ./config.sh --unattended \
    --url https://github.com/s-gor/sg-gateway-v23 \
    --token "$RUNNER_TOKEN" \
    --name "sg-gateway-build-$(hostname | tr -cd '[:alnum:]-')" \
    --labels sg-gateway-builder \
    --work _work \
    --replace
  unset RUNNER_TOKEN
fi
echo
echo "[SG-Gateway Builder] Runner registered. Waiting for the queued full RUN build..."
echo "Leave the Ubuntu terminal open. Working SG-Gateway servers are not affected."
exec ./run.sh
