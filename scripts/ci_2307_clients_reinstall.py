"""Destructive restore acceptance: strictly for disposable GitHub runner."""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import sqlite3
import sys
from pathlib import Path

assert os.geteuid() == 0
assert Path("/root/sg2307-restore-proof").is_dir()
root = Path("/root/sg2307-restore-proof")
db = Path("/var/lib/sg-gateway/sg-gateway.sqlite")
sys.path[:0] = ["/opt/sg-gateway", "/opt/sg-gateway/hostd"]
os.chdir("/opt/sg-gateway")
for filename in ("sg-gateway.env", "runtime.env", "engine-secrets.env"):
    path = Path("/etc/sg-gateway") / filename
    if not path.is_file():
        continue
    for line in path.read_text().splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip().startswith("SG_GATEWAY_"):
            parts = shlex.split(value)
            os.environ[key.strip()] = parts[0] if parts else ""

from app.clients.repository import create_client, create_device, get_primary_device
from app.clients.sg_subscription_store import ensure_client_subscription_token
from app.clients.router_subscription_store import ensure_router_subscription_token
from sg_hostd import data_backup_runtime as data, full_backup_runtime as full
from sg_hostd.client_runtime import apply_all_clients

# Hash secret material rather than logging it. Server-specific endpoints,
# Reality server keys and AWG server keys may intentionally be rebound.
secret_names = {
    "uuid", "id", "password", "username", "private_key", "preshared_key",
    "psk", "hysteria_auth", "token", "auth", "secret", "auth_str",
}
def secrets_in(value, path=""):
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            p = path + "/" + k
            if k.lower() in secret_names and isinstance(v, (str, int)) and v:
                out[p] = hashlib.sha256(str(v).encode()).hexdigest()
            elif isinstance(v, (dict, list)):
                out.update(secrets_in(v, p))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out.update(secrets_in(v, path + "/" + str(i)))
    return out

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def snapshot():
    with sqlite3.connect(db) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        clients = c.execute("SELECT id,name,enabled,expires_at FROM clients ORDER BY id").fetchall()
        devices = c.execute("SELECT id,client_id,name,enabled,expires_at,is_primary FROM devices ORDER BY id").fetchall()
        rows = c.execute("SELECT id,device_id,engine,engine_object_id,config_json FROM device_credentials ORDER BY id").fetchall()
        credentials = {}
        for cid, did, engine, object_id, raw in rows:
            payload = json.loads(raw or "{}")
            values = secrets_in(payload)
            # AWG and Xray must have actual cryptographic identity, not merely rows.
            if engine == "amneziawg31":
                assert payload.get("private_key") and payload.get("public_key"), "missing AWG31 keys"
                values["/public_key"] = digest(payload["public_key"])
            if engine == "xray":
                assert payload.get("uuid") or object_id, "missing Xray identity"
            credentials[str(cid)] = [did,engine,digest(object_id),values]
        tokens = {}
        for table in ("sg_subscription_tokens","router_subscription_tokens"):
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                tokens[table] = digest(c.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall())
        settings = digest(c.execute("SELECT engine,enabled,host,port,config_json FROM connection_settings ORDER BY engine").fetchall())
    return {"clients":clients,"devices":devices,"credentials":credentials,"tokens":tokens,"settings":settings}

def assert_identity(before, after):
    for k in ("clients","devices","credentials","tokens"):
        assert digest(before[k]) == digest(after[k]), f"restored {k} differ"
    print("Exact client IDs, device IDs, enabled flags, expiry, credential IDs, client key hashes and subscription tokens: PASS")

phase = sys.argv[1]
if phase == "backup":
    access = "amneziawg31,xray_reality_tcp,xray_xhttp_reality,mihomo,sgclient"
    first = create_client("CI Restore Alice", access, expires_at="2099-12-31")
    second = create_client("CI Restore Bob", access)
    assert first and second
    for name in ("Laptop", "Phone", "Tablet"):
        assert create_device(first, name, access)
    assert ensure_client_subscription_token(first)
    assert ensure_client_subscription_token(second)
    device = get_primary_device(first)
    assert device and ensure_router_subscription_token(first, device.id)
    r = apply_all_clients()
    assert r.get("ok"), "initial client runtime apply failed"
    before = snapshot()
    assert len(before["clients"]) >= 2 and len(before["devices"]) >= 5
    assert {v[1] for v in before["credentials"].values()} >= {"amneziawg31","xray","mihomo","sgclient"}
    (root/"before.json").write_text(json.dumps(before))
    archive = data.create_data_backup_archive()
    shutil.copyfile(archive["path"], root/"clients.sgbackup")
    os.chmod(root/"clients.sgbackup", 0o600)
    (root/"archive.sha").write_text(hashlib.sha256((root/"clients.sgbackup").read_bytes()).hexdigest())
    print("Portable archive created outside all uninstall paths; multiple devices and four credential engines: PASS")
elif phase == "fresh":
    before = json.loads((root/"before.json").read_text())
    current = snapshot()
    assert not any(row[1] in {"CI Restore Alice","CI Restore Bob"} for row in current["clients"])
    assert digest(current["credentials"]) != digest(before["credentials"]), "fresh installation unexpectedly retained credentials"
    (root/"fresh.json").write_text(json.dumps(current))
    print("New database and independently generated credentials: PASS")
elif phase == "restore":
    archive = root/"clients.sgbackup"
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == (root/"archive.sha").read_text()
    dest = data._data_backup_dir()
    shutil.copyfile(archive, dest/data.VERIFY_UPLOAD_NAME)
    result = data.verify_uploaded_data_backup()
    assert result.get("verified"), "archive verification failed"
    shutil.copyfile(dest/data.VERIFIED_UPLOAD_NAME, dest/data.RESTORE_UPLOAD_NAME)
    promoted = data.promote_uploaded_data_backup()
    assert promoted.get("promoted"), "archive promotion failed"
    result = full.restore_uploaded_full_backup()
    assert result.get("restore_profile") == "clients-and-keys"
    assert result.get("panel_post_restart_health_validated")
    assert result.get("destination_protocol_enablement_preserved")
    assert_identity(json.loads((root/"before.json").read_text()), snapshot())
    assert result.get("client_runtime_applied") and not result.get("client_runtime_deferred"), "client runtime deferred after restore"
    print("Actual portable restore and panel post-restart health: PASS")
elif phase == "verify":
    assert_identity(json.loads((root/"before.json").read_text()), snapshot())
    config = json.loads(Path("/usr/local/etc/xray/config.json").read_text())
    live_users = {u.get("id") for i in config["inbounds"] for u in i.get("settings",{}).get("clients",[])}
    with sqlite3.connect(db) as c:
        rows = c.execute("SELECT config_json FROM device_credentials WHERE engine='xray'").fetchall()
    for (raw,) in rows:
        uuid = json.loads(raw).get("uuid")
        if uuid:
            assert uuid in live_users, "restored Xray UUID missing in runtime"
    print("Restored UUIDs in live Xray config: PASS")
    import subprocess
    peers = subprocess.check_output(
        ["/opt/sg-gateway/awg31/bin/awg", "show", "awg31", "peers"], text=True
    ).split()
    with sqlite3.connect(db) as c:
        rows = c.execute("SELECT config_json FROM device_credentials WHERE engine='amneziawg31'").fetchall()
    for (raw,) in rows:
        key = json.loads(raw).get("public_key")
        assert key and key in peers, "restored AWG31 public key missing in live peers"
    print("Restored AWG31 public keys installed in live interface: PASS")
else:
    raise SystemExit("unknown phase")
