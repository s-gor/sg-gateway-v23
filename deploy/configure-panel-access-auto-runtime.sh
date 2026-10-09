#!/bin/bash
set -euo pipefail

ORIGINAL="/opt/sg-gateway/deploy/configure-panel-access.sh"
"$ORIGINAL" "$@"

mode=""
args=("$@")
for ((i=0; i<${#args[@]}; i++)); do
  if [[ "${args[$i]}" == "--mode" && $((i+1)) -lt ${#args[@]} ]]; then
    mode="${args[$((i+1))]}"
    break
  fi
done

if [[ "$mode" == "https" || "$mode" == "renew" ]]; then
  PYTHONPATH=/opt/sg-gateway:/opt/sg-gateway/hostd \
  /opt/sg-gateway/.venv/bin/python - <<'PY'
import app.mihomo.auto_protocol_overlay  # noqa: F401
import sg_hostd.auto_protocol_runtime_overlay  # noqa: F401
from sg_hostd.client_runtime import apply_xray_runtime, apply_split_mihomo_singbox_runtime

xray = apply_xray_runtime(force_profiles=True)
if not xray.get("ok"):
    raise SystemExit(xray.get("message") or "Xray auto-apply failed")

split = apply_split_mihomo_singbox_runtime()
if not split.get("ok"):
    raise SystemExit(split.get("message") or "Protocol auto-apply failed")

print("HTTPS runtime auto-apply: OK")
PY
fi
