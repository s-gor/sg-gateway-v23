#!/usr/bin/env python3
"""Stage a fresh 23.07 source export for the isolated build runner.
No installed system paths are accessed. All runtime edits happen before bytecode compilation.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

root=Path(sys.argv[1]).resolve()
v=root/"vendor/cores"
def sha(p):
    return hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
def edit(rel, old, new, n=1):
    p=root/rel
    s=p.read_text()
    if s.count(old)!=n:
        raise SystemExit(f"unexpected source anchor: {rel}: {s.count(old)} != {n}")
    p.write_text(s.replace(old,new),encoding="utf-8")
go="amneziawg-go-linux-amd64-v3.1.20261116"
tools="amneziawg-tools-3.1.20260812.tar.gz"
go_sha=sha(v/go)
tools_sha=sha(v/tools)
assert tools_sha=="dbd8ce0748d835d18f30bb76720246b7bfc80bd09cd17c379b1c59f683a18493"
replacements={
    "amneziawg-go-linux-amd64-v3.1.20260814":go,
    "375bc2645df09498aa30215e3b3a09a97626a8e929f409e0edef6564fb8e3110":go_sha,
    "f18592c499c893b1b87b15de9e707ce265585cf2536698975b6ede8156d14ada":tools_sha,
}
for folder in ("app","hostd","deploy","engines","scripts"):
    for p in (root/folder).rglob("*"):
        if not p.is_file(): continue
        try: s=p.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        old=s
        for a,b in replacements.items(): s=s.replace(a,b)
        if s!=old: p.write_text(s,encoding="utf-8")
# Preserve current branch's serialized polling; additionally stop hidden-tab polling and
# use 20-second cadence from the field hotfix.
js=root/"app/web/static/sg-cascade-v23-02.js"
s=js.read_text()
for old,new in (
    ("window.setInterval(refresh, 15000);","window.setInterval(() => { if (!document.hidden) refresh(); }, 20000);"),
    ("window.setInterval(refreshLiveState, 15000);","window.setInterval(() => { if (!document.hidden) refreshLiveState(); }, 20000);"),
):
    if s.count(old)!=1: raise SystemExit("polling source anchor missing: "+old)
    s=s.replace(old,new)
js.write_text(s)
# Restore FIX2's home-adjacent extraction root and reject symlink temp roots.
edit("build-run.sh",'RUN_TMP_ROOT="${SG_GATEWAY_RUN_TMPDIR:-/opt/sg-gateway-bootstrap-tmp}"',
     'RUN_TMP_ROOT="${SG_GATEWAY_RUN_TMPDIR:-$(dirname -- "$SELF")/.sg-gateway-tmp-${EUID}}"')
edit("build-run.sh",'  install -d -m 0700 "$RUN_TMP_ROOT" || fail',
     '  [[ ! -L "$RUN_TMP_ROOT" ]] || fail "Refusing symlink temporary root: $RUN_TMP_ROOT"\n  install -d -m 0700 "$RUN_TMP_ROOT" || fail')
# Keep readiness card synchronized with live state without a page reload.
edit("app/web/static/sg-cascade-v23-02.js", '''    const form = currentForm();
    if (!(form instanceof HTMLFormElement) || !state || typeof state !== "object") return;

    const available = new Set(''', '''    const form = currentForm();
    if (!(form instanceof HTMLFormElement) || !state || typeof state !== "object") return;

    const readiness = document.querySelector('[data-cascade-readiness-card="a"]');
    if (readiness instanceof HTMLElement) {
      const ready = Number(state.ready_count) || 0;
      const required = Number(state.required_count) || 0;
      const ring = readiness.querySelector(".cs-readiness-ring");
      if (ring instanceof HTMLElement) {
        ring.style.setProperty("--cs-ready", (required > 0 ? Math.floor(100 * ready / required) : 0) + "%");
        const count = ring.querySelector("strong");
        if (count) count.textContent = ready + "/" + required;
      }
      const pill = readiness.querySelector(".cs-route-state");
      if (pill) {
        pill.textContent = state.enabled ? "Включён" : (state.configured ? "Config импортирован" : "Ожидание");
        pill.classList.toggle("is-ok", Boolean(state.enabled));
        pill.classList.toggle("is-warn", !state.enabled && Boolean(state.configured));
      }
      const updateRow = (selector, ok, yes, no) => {
        const row = readiness.querySelector(selector);
        if (!row) return;
        row.querySelector("i")?.classList.toggle("ok", Boolean(ok));
        const value = row.querySelector("b");
        if (value) value.textContent = ok ? yes : no;
      };
      updateRow("[data-cascade-health-config]", state.configured, "Импортирован", "Не импортирован");
      updateRow("[data-cascade-health-routing]", state.enabled, "Включена", "Выключена");
      updateRow("[data-cascade-health-availability]", ready > 0, "Есть канал", "Нет канала");
    }
    const available = new Set(''')
for expression, attr in (("cascade.configured","config"),("cascade.enabled","routing"),("cascade.ready_count > 0","availability")):
    anchor="<div><span><i class=\"{{ 'ok' if "+expression+" else '' }}\"></i>"
    p=root/"app/web/templates/cascade.html"
    content=p.read_text()
    if anchor not in content:
        raise SystemExit("missing readiness anchor: "+expression)
    p.write_text(content.replace(anchor,"<div data-cascade-health-"+attr+"><span><i class=\"{{ 'ok' if "+expression+" else '' }}\"></i>",1))

# Disabled Cascade is not a crashing/restarting service.
edit("deploy/sg-gateway-cascade.service","ExecStart=/opt/sg-gateway/.venv/bin/python -m app.cascade.sidecar",
     "ExecCondition=/usr/bin/python3 /opt/sg-gateway/deploy/cascade-enabled-check.py\nExecStart=/opt/sg-gateway/.venv/bin/python -m app.cascade.sidecar")
(root/"deploy/cascade-enabled-check.py").write_text('''"""Fail closed for disabled or invalid persisted Cascade state."""
import json
from pathlib import Path
import sys

def main(path=Path("/var/lib/sg-gateway/cascade.json")):
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
        return 0 if isinstance(data,dict) and data.get("enabled") is True else 1
    except (OSError,ValueError):
        return 1

if __name__=="__main__":
    raise SystemExit(main())
''')
# The installer and the maintenance entry point must use the same local Caddy
# archive; the supplied naive client is not a replacement for the Caddy server.
edit("install.sh",'curl -fsSL --retry 3 --connect-timeout 15 -o "$archive" "$NAIVEPROXY_URL"',
     'cp -- "$VENDOR_CORES_DIR/caddy-forwardproxy-naive.tar.xz" "$archive"')
edit("deploy/install-naiveproxy.sh",'curl -fsSL --retry 3 --connect-timeout 15 -o "$archive" "$RUNTIME_URL"',
     'cp -- "$SOURCE_ROOT/vendor/cores/caddy-forwardproxy-naive.tar.xz" "$archive"')
edit("install.sh",'  rm -rf "$PREFIX.new/vendor/cores"',
     '  rm -rf "$PREFIX.new/vendor/cores"\n  install -d -m 0755 "$PREFIX.new/vendor/cores"\n  install -m 0644 "$VENDOR_CORES_DIR/caddy-forwardproxy-naive.tar.xz" "$PREFIX.new/vendor/cores/caddy-forwardproxy-naive.tar.xz"',2)
# Preserve IPv6 in the initial env creation; do not make a lack of IPv6 fatal.
edit("install.sh",'  local escaped_password\n  escaped_password="$(escape_env "$ADMIN_PASSWORD")"',
     '''  local escaped_password public_ipv6=""
  public_ipv6="$(python3 - <<'PYIPV6'
import ipaddress, json, subprocess
try:
    routes=json.loads(subprocess.check_output(["ip","-j","-6","route","get","2606:4700:4700::1111"],text=True,stderr=subprocess.DEVNULL))
    addresses=json.loads(subprocess.check_output(["ip","-j","-6","address","show","scope","global"],text=True,stderr=subprocess.DEVNULL))
    assigned={x["local"] for a in addresses for x in a.get("addr_info",[]) if x.get("family")=="inet6" and not x.get("tentative") and not x.get("deprecated")}
    for route in routes:
        value=route.get("prefsrc") or route.get("src")
        if value in assigned and ipaddress.IPv6Address(value).is_global:
            print(value)
            break
except (OSError,ValueError,KeyError,subprocess.CalledProcessError):
    pass
PYIPV6
)"
  escaped_password="$(escape_env "$ADMIN_PASSWORD")"''')
edit("install.sh",'SG_GATEWAY_PUBLIC_ADDRESS=$'+'{PUBLIC_ADDRESS}\nSG_GATEWAY_SERVER_NAME=',
     'SG_GATEWAY_PUBLIC_ADDRESS=$'+'{PUBLIC_ADDRESS}\nSG_GATEWAY_PUBLIC_IPV4=$'+'{PUBLIC_ADDRESS}\nSG_GATEWAY_PUBLIC_IPV6=$'+'{public_ipv6}\nSG_GATEWAY_SERVER_NAME=',2)

# Make the release identity internally consistent and keep legacy AWG3.0
# compatibility separate from active AWG31. No downgrade of active AWG31.
for old,new in (
    ('AWG3_TOOLS_VERSION="3.1.20260812"','AWG3_TOOLS_VERSION="3.0.20260805"'),
    ('AWG3_GO_VERSION="v3.1.20261116"','AWG3_GO_VERSION="v3.0.0"'),
    ('AWG3_TOOLS_VENDOR_FILE="amneziawg-tools-3.1.20260812.tar.gz"','AWG3_TOOLS_VENDOR_FILE="amneziawg-tools-3.0.20260805.tar.gz"'),
    ('AWG3_GO_VENDOR_FILE="amneziawg-go-linux-amd64-v3.1.20261116"','AWG3_GO_VENDOR_FILE="amneziawg-go-linux-amd64-v3.0.0"\nAWG31_TOOLS_VENDOR_FILE="amneziawg-tools-3.1.20260812.tar.gz"\nAWG31_GO_VENDOR_FILE="amneziawg-go-linux-amd64-v3.1.20261116"'),
):
    edit("install.sh",old,new)
edit("install.sh",'    "$AWG3_GO_VENDOR_FILE"; do','    "$AWG3_GO_VENDOR_FILE" \\\n    "$AWG31_TOOLS_VENDOR_FILE" \\\n    "$AWG31_GO_VENDOR_FILE" \\\n    "caddy-forwardproxy-naive.tar.xz"; do')
edit("install.sh",'  test -s "$VENDOR_CORES_DIR/$AWG3_GO_VENDOR_FILE"','  test -s "$VENDOR_CORES_DIR/$AWG3_GO_VENDOR_FILE"\n  tar -tzf "$VENDOR_CORES_DIR/$AWG31_TOOLS_VENDOR_FILE" >/dev/null\n  test -s "$VENDOR_CORES_DIR/$AWG31_GO_VENDOR_FILE"')
edit("install.sh",'INSTALLER_BUILD="02307-lab-cascade-modern"','INSTALLER_BUILD="02307-full-clean-dual-stack"')
# The outer RUN must retain its EXIT trap rather than exec away the shell.
edit("build-run.sh",'exec bash "$TEMP_DIR/$SOURCE_FOLDER/install.sh" "$@"','bash "$TEMP_DIR/$SOURCE_FOLDER/install.sh" "$@"\nexit 0')
# Pin a wheelhouse for the supported Python versions, no PyPI fetch at install.
edit("install.sh",'  "$PREFIX/.venv/bin/python" -m pip install --quiet --disable-pip-version-check --no-input --upgrade pip setuptools wheel\n  "$PREFIX/.venv/bin/python" -m pip install --quiet --disable-pip-version-check --no-input -r "$PREFIX/requirements.txt" -r "$PREFIX/hostd/requirements.txt"',
'''  local python_minor wheelhouse
  python_minor="$("$PREFIX/.venv/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  wheelhouse="$SOURCE_DIR/vendor/wheels/$python_minor"
  [[ -d "$wheelhouse" && -f "$wheelhouse/SHA256SUMS" ]] || { echo "Missing offline wheelhouse for Python $python_minor" >&2; return 1; }
  (cd "$wheelhouse" && sha256sum -c --quiet SHA256SUMS)
  "$PREFIX/.venv/bin/python" -m pip install --quiet --disable-pip-version-check --no-input --no-index --find-links "$wheelhouse" -r "$PREFIX/requirements.txt" -r "$PREFIX/hostd/requirements.txt"''')
# Wheels are installation media, not part of the installed runtime.
edit("install.sh",'  rm -rf "$PREFIX.new/vendor/cores"','  rm -rf "$PREFIX.new/vendor/cores" "$PREFIX.new/vendor/wheels"',2)


# Wait for the AWG interface and UAPI, not just systemd's Type=simple fork.
# A crashing child must never be treated as a successful stage 17.
edit("deploy/sg-gateway-awg31.service","Type=simple","Type=notify\nNotifyAccess=all\nTimeoutStartSec=45")
edit("deploy/sg-gateway-awg31.service","Restart=always","Restart=on-failure")
edit("deploy/sg-gateway-awg31-userspace.sh",'ip netns exec "$NETNS" ip link show "$IFACE" >/dev/null 2>&1 || { echo "AWG31 interface did not appear" >&2; exit 1; }',
'''ip netns exec "$NETNS" ip link show "$IFACE" >/dev/null 2>&1 || { echo "AWG31 interface did not appear" >&2; exit 1; }
for _ in $(seq 1 100); do
  [[ -S "/run/amneziawg/$IFACE.sock" ]] && break
  kill -0 "$PID" >/dev/null 2>&1 || { echo "AWG31 userspace exited before UAPI was ready" >&2; exit 1; }
  sleep 0.1
done
[[ -S "/run/amneziawg/$IFACE.sock" ]] || { echo "AWG31 UAPI socket did not appear" >&2; exit 1; }''')
edit("deploy/sg-gateway-awg31-userspace.sh",'wait "$PID"\nstatus=$?\nPID=""\nexit "$status"',
'''kill -0 "$PID" || { echo "AWG31 userspace exited during setup" >&2; exit 1; }
"$AWG" show "$IFACE" listen-port >/dev/null
systemd-notify --ready --status="AWG31 interface and UAPI ready"
# A normal service stop uses the TERM trap. Any other daemon exit is a failure.
set +e
wait "$PID"
status=$?
set -e
PID=""
echo "AWG31 userspace exited unexpectedly (status=$status)" >&2
exit 1''')
edit("install.sh",'  verify_xray_version\n  systemctl is-active --quiet sg-hostd.service\n  systemctl is-active --quiet sg-gateway.service\n  systemctl is-active --quiet nginx.service',
'''  verify_xray_version
  sleep 3
  local service
  for service in sg-hostd.service sg-gateway.service nginx.service xray.service mihomo.service sg-gateway-awg31.service; do
    systemctl is-active --quiet "$service" || { echo "Final service check failed: $service" >&2; return 1; }
  done
  systemctl is-enabled --quiet mihomo.service\n  /opt/sg-gateway/awg31/bin/awg show awg31 listen-port | grep -Fx 10451''')
edit("install.sh","before-sg-gateway-02305","before-sg-gateway-02307",2)
edit("deploy/full-uninstall-ubuntu.sh",'UNINSTALL_LOG="/var/log/sg-gateway-full-uninstall-02305.log"','UNINSTALL_LOG="/var/log/sg-gateway-full-uninstall-02307.log"')
edit("deploy/full-uninstall-ubuntu.sh","SG-Gateway 0.1.0-023.05 · ПОЛНОЕ УДАЛЕНИЕ","SG-Gateway 0.1.0-023.07 · ПОЛНОЕ УДАЛЕНИЕ")
edit("build-run.sh","  --verify-only)","  --verify-only|--verify)")
# Adapt old AWG fixtures to the new exact upstream input and freshly compiled
# binary. Preserve all tamper, missing-file, parser and transaction assertions.
for test in (root/"tests").glob("test_*awg31*.py"):
    body=test.read_text()
    for old,new in replacements.items(): body=body.replace(old,new)
    body=body.replace("AMNEZIAWG31_GO_VERSION=3.1.20260814","AMNEZIAWG31_GO_VERSION=3.1.20261116")
    test.write_text(body)
# Update obsolete source-shape assertions without changing their behavioral intent.
edit("tests/test_2307_lightweight_cpu_cascade.py",'window.setInterval(refresh, 15000);','window.setInterval(() => { if (!document.hidden) refresh(); }, 20000);')
edit("tests/test_2307_lightweight_cpu_cascade.py",'window.setInterval(refreshLiveState, 15000);','window.setInterval(() => { if (!document.hidden) refreshLiveState(); }, 20000);')
edit("tests/test_2302_cascade_ui.py",'assert version == "0.1.0-023.05"','assert version == "0.1.0-023.07"')
edit("tests/test_2302_cascade_ui.py",'assert "0/4 готовы" in client_part','assert "{{ cascade.ready_count }}/{{ cascade.required_count }} готовы" in client_part')
edit("tests/test_2303_run17_finalmask_cascade_peer.py",'monkeypatch.setattr(peer_state.urllib.request, "urlopen", fake_urlopen)','monkeypatch.setattr(peer_state, "_peer_open", fake_urlopen)')
edit("tests/test_2303_cascade_live_gateway_b.py","window.setInterval(refresh, 5000)","window.setInterval(() => { if (!document.hidden) refresh(); }, 20000)")
edit("tests/test_2303_cascade_peer_refresh.py",'''assert 'candidates.append("https://"' in peer''','''assert "_https_peer_url(url)" in peer
    assert "class _NoPeerRedirect" in peer''')
edit("tests/test_run30_cascade_selection_ui.py",'''assert 'window.setInterval(() => refreshReadiness(false), 15000);' in JS''','''assert 'window.setInterval(() => refreshReadiness(' not in JS
    assert 'LIVE_URL = "/cascade/live-state"' in JS''')
# AJAX busy guards are now tested directly by the reviewed source tests.
# Preserve the SG1 historical freeze tests as-is: official 26.11.9 is not SG1.
# Only version/asset assertions that describe the current package are migrated.
for test in ("tests/test_2301_mihomo_compatible_vendor.py","tests/test_sg_gateway_021_vendored_five_engines.py"):
    f=root/test
    body=f.read_text()
    body=body.replace("mihomo-linux-amd64-compatible-v1.19.29.gz","mihomo-linux-amd64-compatible-v1.19.34.gz").replace("mihomo-linux-amd64-v1.19.29.gz","mihomo-linux-amd64-v1.19.34.gz").replace("sing-box-1.13.14-linux-amd64.tar.gz","sing-box-1.14.7-linux-amd64.tar.gz")
    if "EXPECTED_SHA256" in body:
        body=re.sub(r'EXPECTED_SHA256 = "[a-f0-9]{64}"','EXPECTED_SHA256 = "2763f5b414527f7baf6dc57e3f82f3ab561eedf34bfd7c2f2cde1f7e592efe06"',body)
    f.write_text(body)
edit("tests/test_sg_gateway_02208_xmux_xray2699.py","XRAY_VERSION=v26.9.30-sg1","XRAY_VERSION=v26.11.9")
edit("tests/test_sg_gateway_02208_xmux_xray2699.py",'XRAY_REQUIRED_VERSION="v26.9.30"','XRAY_REQUIRED_VERSION="v26.11.9"')
edit("tests/test_sg_gateway_02208_xmux_xray2699.py",'XRAY_MINIMUM_VERSION="v26.9.30"','XRAY_MINIMUM_VERSION="v26.11.9"')

# Vendor manifest covers every file; preserve legacy AWG2 media because existing
# compatibility paths still refer to it.
for n in ("mihomo-linux-amd64-compatible-v1.19.29.gz","sing-box-1.13.14-linux-amd64.tar.gz"):
    (v/n).unlink(missing_ok=True)
# Keep legacy AWG3.0 assets as explicitly separate compatibility media.
(v/"amneziawg-go-linux-amd64-v3.1.20260814").unlink(missing_ok=True)
version_env=v/"VERSIONS.env"
s=version_env.read_text()
for a,b in {
    "XRAY_VERSION=v26.9.30-sg1":"XRAY_VERSION=v26.11.9",
    "MIHOMO_VERSION=v1.19.29":"MIHOMO_VERSION=v1.19.34",
    "SING_BOX_VERSION=1.13.14":"SING_BOX_VERSION=1.14.7",
    "AMNEZIAWG31_GO_VERSION=3.1.20260814":"AMNEZIAWG31_GO_VERSION=3.1.20261116",
}.items(): s=s.replace(a,b)
s+="\n# Standalone candidates embedded; legacy integrated Cascade adapters are unchanged.\nMIERU_STANDALONE_VERSION=3.40.0\nHYSTERIA_STANDALONE_VERSION=2.14.0\nNAIVE_CLIENT_VERSION=154.0.8037.49-5\n"
version_env.write_text(s)

# Migrate assertions tied to changed packaging, not runtime behavior.
# Original legacy tests remain in the base commit and run separately.
edit("tests/test_2303_run_temp_root.py",
     'RUN_TMP_ROOT="${SG_GATEWAY_RUN_TMPDIR:-/opt/sg-gateway-bootstrap-tmp}"',
     'RUN_TMP_ROOT="${SG_GATEWAY_RUN_TMPDIR:-$(dirname -- "$SELF")/.sg-gateway-tmp-${EUID}}"')
edit("tests/test_2302_cascade_ui.py",'assert "/4 готовы" in js','assert "в файле · не проверены" in js')
edit("tests/test_2302_cascade_awg_netns_install.py",'install -d -m 0777 /run/netns','install -d -m 0755 -o root -g root /run/netns /run/amneziawg')
edit("tests/test_2302_cascade_awg_netns_install.py",'install -d -m 0777 /run/amneziawg /run/sg-gateway','install -d -m 0777 /run/sg-gateway')
edit("tests/test_sg_gateway_v22_awg31_foreground_service.py",'assert "Type=simple" in unit','assert "Type=notify" in unit')
edit("tests/test_sg_gateway_v22_awg31_foreground_service.py",'assert "Restart=always" in unit\n    assert "Restart=on-failure" not in unit','assert "Restart=always" not in unit\n    assert "Restart=on-failure" in unit\n    assert "systemd-notify --ready" in launcher')
edit("tests/test_sg_gateway_v22_awg30_first_client_contract.py",'    for unit in (awg30, awg31):\n        assert "Type=simple" in unit','    assert "Type=simple" in awg30\n    assert "Type=notify" in awg31\n    for unit in (awg30, awg31):')
edit("tests/test_update_02207_quiet_output.py",'assert "curl -fsSL --retry 3 --connect-timeout 15" in source','assert "caddy-forwardproxy-naive.tar.xz" in source\n    assert "curl -fsSL --retry 3 --connect-timeout 15" not in source')
edit("tests/test_sg_gateway_02208_xmux_xray2699.py","d341354604dbbe8a3cb2c54ce024a3d7ae4c25976141697198113207837938a0","b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82")
edit("tests/test_sg_gateway_v22_xray_2699_contract.py",r"XRAY_VERSION=v26\.9\.30-sg1$",r"XRAY_VERSION=v26\.11\.9$")
edit("tests/test_2301_repository_identity.py",'== "0.1.0-023.05"','== "0.1.0-023.07"')
edit("tests/test_2301_repository_identity.py",'== "STABLE-02301"','== "SOURCE-2307-261209-RESTORE-HTTPS-FIX1"')
edit("tests/test_2303_xray_26930_sg1_contract.py","d341354604dbbe8a3cb2c54ce024a3d7ae4c25976141697198113207837938a0","b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82")
edit("tests/test_2303_xray_26930_sg1_contract.py",'BUILD_MARKER = "v26.9.30-sg1-reality-compat"','BUILD_MARKER = "official-v26.11.9"\nBINARY_SHA256 = "e87bce586acdb9136aa5b1f1d9c8db9f1ea1d145b6d86368c7f6f662f9f6a66d"')
edit("tests/test_2303_xray_26930_sg1_contract.py",'assert "Xray 26.9.30" in result.stdout\n    assert BUILD_MARKER in result.stdout','assert "Xray 26.11.9" in result.stdout\n    assert hashlib.sha256(binary.read_bytes()).hexdigest() == BINARY_SHA256\n    assert "sg1-reality-compat" not in result.stdout')
edit("tests/test_2303_xray_26930_sg1_contract.py",'XRAY_REQUIRED_VERSION="v26.9.30"','XRAY_REQUIRED_VERSION="v26.11.9"')
edit("tests/test_2303_xray_26930_sg1_contract.py",'XRAY_MINIMUM_VERSION="v26.9.30"','XRAY_MINIMUM_VERSION="v26.11.9"')
edit("tests/test_2303_xray_26930_sg1_contract.py",'assert f\'XRAY_SG_BUILD_MARKER="{BUILD_MARKER}"\' in installer','assert f\'XRAY_VENDOR_BINARY_SHA256="{BINARY_SHA256}"\' in installer')
edit("tests/test_2303_xray_26930_sg1_contract.py","xray_is_sg_compat_build","xray_is_pinned_vendor_build",2)
edit("tests/test_2303_xray_26930_sg1_contract.py",'assert xray["upstream_tag"] == "v26.9.30"','assert xray["upstream_tag"] == "v26.11.9"')
edit("tests/test_2303_xray_26930_sg1_contract.py",'assert xray["reality_module"] == "v0.0.0-20260908045812-e1986a4d31ca"\n    assert xray["reality_x25519_legacy_compat"] is True','assert xray["vendor_binary_sha256"] == BINARY_SHA256\n    assert xray["reality_x25519_legacy_compat"] == "not yet verified"')
edit("tests/test_preview31_xray_updates.py",'assert "SG1" in state["message"]\n    assert "REALITY X25519" in state["message"]','assert "26.11.9" in state["message"]\n    assert "временно отключено" in state["message"]')
edit("tests/test_preview31_xray_updates.py",'XRAY_REQUIRED_VERSION="v26.9.30"','XRAY_REQUIRED_VERSION="v26.11.9"')
edit("tests/test_preview31_xray_updates.py",'XRAY_MINIMUM_VERSION="v26.9.30"','XRAY_MINIMUM_VERSION="v26.11.9"')
edit("tests/test_preview31_xray_updates.py",'== "v26.9.30"','== "v26.11.9"',2)
edit("tests/test_preview31_xray_updates.py",'"reality-x25519-compat"','"validated-runtime-pin"',2)
edit("tests/test_preview31_xray_updates.py","Закреплено SG1","Закреплено 26.11.9",2)


# Freeze reviewed changes against explicit hashes, never regenerate the
# expected digest from the candidate itself. Historical originals remain in
# Git history. 9944 changes: adapter validation, HTTPS-only peer control,
# bounded heartbeat and clean disabled exit. Routing is unchanged.
for old,new in (
    # Probe-only change: bounded retry, genuine public IP/family verification and no NO_PROXY bypass.
    ("12e02562982bcbb6ddadb5098362f15e7b215308","bd28a0b388585e03b8c66012cb6be7a2c6e50282"),
    ("f640142c902291ba9a07880b6e774ae863f85b87","04aeb45cc5606a4cbbb3d8a40a207407ea17213f"),
    ("dc0dc7358e2f7e02021b6c430493541370c9b612","a5f203eb0f9b25f1a47d2f7138bce640eb68c70a"),
    ("8868768d2a53391ad7ada18576fad2fdb959b91d","3f21bfef4f78066d1b63bf527d64aa9b7bbc6500"),
    ("6a4251e57ec03c7d49921e5a82d90e43af220a39","e4f919cdb0c9bc776f6a956bc0bbdb636cadb17a"),
    ("ddbe3ab24db3f73b7b91c9de188703242609e685","4b57bb1276b76f3514e65d35e39e6dce6b25b43a"),
):
    edit("tests/test_2303_run25_cascade_freeze_guard.py",old,new)
# Reviewed Routing policy fixes, preserving all other module identities.
edit("tests/test_2307_fix2_routing_source.py","12e02562982bcbb6ddadb5098362f15e7b215308","bd28a0b388585e03b8c66012cb6be7a2c6e50282")
edit("tests/test_2307_fix2_routing_source.py","d671102c9af687fe17cdd045a92533d612fc2122","7f4ecc64545090b9be6888be2507420214602c47")
# main.py diff is limited to cheap CPU polling and confirmed activation logging.
edit("tests/test_run32a_cascade_freeze_guard.py","f62e30ac3a3e6e8027e3b4c512562873a7103c41","bfbdf0dd117e55729ef5f7052ca5582fda35d2c9")
# Explicitly reviewed runtime diagnostics and readiness UI changes.
for old,new in (
    ("a2c0587a83a4b579de587a2d2e34ec1e33b7410f15930e44ea4c7e91f8cec2d1","adfa156e71b8a9146b97e941336fbb15a1ed9f3eb68377864fe12b9684f3248c"),
    ("e1062135c6169240fda93e7692cc51c2b1ed0ffb069cc2df60ca1882df5499e4","bc0893bfe0b45c6fe76040001f8e5f24f657ecff56c07830643be9f10d7e929a"),
    ("ca46c8e08e715d215d8ece1628ce4fcf1d7496db70aeaf653cc6e56d598ec310","f102b921868d90274b77db95cf6285cc960387384cd1b79c786bc18acdc62694"),
):
    edit("tests/test_run32c_cascade_freeze_guard.py",old,new)
# Do not demand the old world-writable mode after the installer has removed it.
edit("tests/test_sg_gateway_02111_backup_domain_release.py",'''assert 'chmod -R 0777 "$root"' in install''','''assert 'chown -R root:"$PANEL_GROUP" "$root"' in install
    assert "SupplementaryGroups=sg-gateway" in install''')
edit("tests/test_sg_gateway_021_xray_config_permission_fix.py",'''assert 'chmod -R 0777 "$root"' in permission_helper''','''assert "chmod 0770" in permission_helper
    assert "chmod 0660" in permission_helper''')

# Accurate provenance, never claim the official Xray is the old custom SG1 fork.
p=root/"release-manifest.json"
j=json.loads(p.read_text())
j["version"]="0.1.0-023.07"
j["build"]="SOURCE-2307-261209-RESTORE-HTTPS-FIX1"
j["status"]="embedded SG-GeoFiles 01 lab candidate; publication review pending"
j["routing_geofiles"] = json.loads((root/"assets/geofiles/manifest.json").read_text())
j["routing_geofiles"]["activation"]="clean install only; preserve existing active pair on update"
j["xray"].update({"required_version":"v26.11.9","minimum_version":"v26.11.9","vendor_build":"official-v26.11.9","upstream_tag":"v26.11.9","reality_x25519_legacy_compat":"not yet verified"})
j["xray"].pop("reality_module",None)
j["xray"]["updates"]["lock_reason"]="validated-runtime-pin"
j["xray"]["vendor_binary_sha256"]="e87bce586acdb9136aa5b1f1d9c8db9f1ea1d145b6d86368c7f6f662f9f6a66d"
# Synchronize the exact AWG31 manifest with the rebuilt binary and source archive.
# The historical AWG3.0 assets stay independently pinned.
awg=j["awg31"]
awg["runtime_assets"]={f"vendor/cores/{name}":sha(v/name) for name in (
    "amneziawg-tools-3.0.20260805.tar.gz",
    "amneziawg-go-linux-amd64-v3.0.0",tools,go)}
awg["production_files"]=[path.replace("amneziawg-go-linux-amd64-v3.1.20260814",go)
                         for path in awg["production_files"]]
assert all((root/path).is_file() for path in awg["production_files"])

j["2307_engine_candidates"]={"mieru":"3.40.0 (embedded standalone archive; legacy Mihomo adapter retained)","hysteria":"2.14.0 (embedded standalone binary; legacy Xray adapter retained)","naive":"154.0.8037.49-5 client; Caddy server retained","awg_go_sha256":go_sha,"awg_tools_sha256":tools_sha}
p.write_text(json.dumps(j,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
(root/"BUILD-ID").write_text("SOURCE-2307-261209-RESTORE-HTTPS-FIX1\n")
(root/"2307-BUILD-PROVENANCE.json").write_text(json.dumps({
    "base_commit":"9944db9891b3581434668eb7a3b29cbf22ed2fe0",
    "build_recipe_commit":os.environ["GITHUB_SHA"],
    "assets":{p.name:sha(p) for p in v.iterdir() if p.is_file() and p.name!="SHA256SUMS"},
    "standalone_status":"embedded candidates, not activated replacements",
    "acceptance":"no live two-server acceptance",
    "routing_geofiles":json.loads((root/"assets/geofiles/manifest.json").read_text())
},indent=2,sort_keys=True)+"\n")
(v/"SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in sorted(v.iterdir()) if p.is_file() and p.name!="SHA256SUMS"))
(root/"SOURCE-SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(root).as_posix()}\n" for p in sorted(root.rglob("*")) if p.is_file() and p!=root/"SOURCE-SHA256SUMS" and "__pycache__" not in p.parts))
print("Fresh source staging complete; AWG31 binary",go_sha)
