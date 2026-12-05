"""Use the installed WARP runtime in a fresh disposable runner.

No user account or server, no credential output, and no downloading a new core.
The only external action is real WARP registration and traffic verification.
"""
from pathlib import Path
import hashlib
import os
import sys
import stat

assert Path("/etc/sg2307-ci-disposable").is_file()
for row in Path("/etc/sg-gateway/sg-gateway.env").read_text().splitlines():
    if row and not row.startswith("#") and "=" in row:
        key, value = row.split("=", 1)
        os.environ[key] = value.strip().strip('"')
sys.path[:0] = ["/opt/sg-gateway", "/opt/sg-gateway/hostd"]
os.chdir("/opt/sg-gateway")
from app.routing import warp_helper as helper
from app.routing import warp

def no_download(*args, **kwargs):
    raise AssertionError("WARP attempted a runtime download despite vendored wgcf-cli")
helper._download = no_download
cores = (Path("/usr/local/bin/xray"), Path("/usr/local/bin/wgcf-cli"))
def hashes():
    return [hashlib.sha256(path.read_bytes()).hexdigest() for path in cores]
before = hashes()
try:
    result = helper.install()
    assert result.get("ok") and warp.profile_ready()
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in
               (warp.account_json_path(), warp.xray_json_path()))
    assert hashes() == before
    print("WARP registration and generation using already-installed binaries: PASS", flush=True)
    again = helper.install()
    assert again.get("ok") and hashes() == before
    print("WARP second install is idempotent: PASS", flush=True)
    tested = helper.test()
    assert tested["ok"] and tested["warp"] in {"on", "plus"}
    for family in ("ipv4", "ipv6"):
        row = tested.get(family) or {}
        if row.get("supported"):
            assert row["ok"] and row["warp"] in {"on", "plus"}
        print(f"WARP {family}: supported={bool(row.get('supported'))} ok={bool(row.get('ok'))}")
    assert hashes() == before
    helper.disable()
    assert not warp.overview().get("enabled")
    helper.enable()
    assert warp.overview().get("enabled")
    print("WARP disable / enable with preserved credentials: PASS")
except Exception as exc:
    # Do not publish account data, keys or raw third-party responses.
    print("WARP lifecycle failed:", type(exc).__name__, file=sys.stderr)
    raise SystemExit(1)
