"""Disposable Ubuntu guest only; no secrets are printed."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

assert Path("/etc/sg2307-ci-disposable").is_file()
root = Path("/root/sg-upgrade-proof")
assert root.is_dir()
db = Path("/var/lib/sg-gateway/sg-gateway.sqlite")
def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()
def secrets(obj, prefix=""):
    result = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = prefix + "/" + k
            if k.lower() in {"uuid","id","password","username","private_key","public_key","preshared_key","psk","token","auth","secret"} and isinstance(v,(str,int)) and v:
                result[p] = digest(v)
            elif isinstance(v,(dict,list)):
                result.update(secrets(v,p))
    elif isinstance(obj,list):
        for i,v in enumerate(obj):
            result.update(secrets(v,prefix+"/"+str(i)))
    return result
with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as c:
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not c.execute("PRAGMA foreign_key_check").fetchall()
    clients = c.execute("SELECT id,name,enabled,expires_at FROM clients ORDER BY id").fetchall()
    devices = c.execute("SELECT id,client_id,name,enabled,expires_at,is_primary FROM devices ORDER BY id").fetchall()
    rows = c.execute("SELECT id,device_id,engine,engine_object_id,config_json FROM device_credentials ORDER BY id").fetchall()
    assert clients and devices and rows, "old install must contain real seeded client and credentials"
    credentials = {str(cid): [did,engine,digest(oid),secrets(json.loads(raw or "{}"))] for cid,did,engine,oid,raw in rows}
    tokens = {}
    for table in ("sg_subscription_tokens","router_subscription_tokens"):
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            tokens[table] = c.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
    geo = {name:hashlib.sha256((Path("/usr/local/share/xray")/name).read_bytes()).hexdigest() for name in ("geoip.dat","geosite.dat")}
    state = {"clients":clients,"devices":devices,"credentials":credentials,"tokens":tokens,"geo":geo}
if sys.argv[1]=="before":
    (root/"before.json").write_text(json.dumps(state))
    print("23.06 pre-upgrade identity and GeoFiles snapshot: PASS")
elif sys.argv[1]=="after":
    before=json.loads((root/"before.json").read_text())
    for name in ("clients","devices","geo"):
        assert digest(before[name])==digest(state[name]), name+" changed"
    for cid, v in before["credentials"].items():
        assert cid in credentials, "old credential missing"
        actual=credentials[cid]
        assert actual[:3]==v[:3], "old credential identity changed"
        for key,value in v[3].items():
            assert actual[3].get(key)==value, "old credential secret changed"
    for table, rows in before["tokens"].items():
        assert table in tokens
        actual={digest(r) for r in tokens[table]}
        assert all(digest(r) in actual for r in rows), "old subscription token changed"
    print("Existing 23.06 clients, devices, credential keys, subscriptions and GeoFiles preserved: PASS")
else:
    raise SystemExit("unknown phase")
