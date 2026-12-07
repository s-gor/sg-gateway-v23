"""Run installed SG-Gateway functions inside the disposable two-VM CI lab.

No synthetic readiness, no production hosts, and no credentials in stdout.
"""
import json
import os
from pathlib import Path
import sys
import time

assert Path("/etc/sg2307-ci-disposable").is_file(), "not a disposable CI VM"
for row in Path("/etc/sg-gateway/sg-gateway.env").read_text().splitlines():
    if row and not row.startswith("#") and "=" in row:
        key, value = row.split("=", 1)
        os.environ[key] = value.strip().strip('"')
os.environ["PYTHONPATH"] = "/opt/sg-gateway:/opt/sg-gateway/hostd"
sys.path[:0] = ["/opt/sg-gateway", "/opt/sg-gateway/hostd"]
os.chdir("/opt/sg-gateway")

from app.cascade import runtime as cascade
from app.cascade.bundle import ensure_service_bundle, set_service_channels
from app.cascade.adapters import xray_outbound
from app.clients.repository import create_client, get_client, get_primary_device
from app.clients.runtime import apply_clients_runtime
from app.clients.exports import build_protocol_export
from app.routing import runtime as routing

channels = ["reality_tcp", "xhttp_reality", "awg31", "mieru"]
base = Path("/home/ubuntu")
command = sys.argv[1]
def write(name, data):
    p = base / name
    p.write_text(json.dumps(data))
    p.chmod(0o600)
    import pwd
    user = pwd.getpwnam("ubuntu")
    os.chown(p, user.pw_uid, user.pw_gid)

def check(state, *, enabled=True, active=None):
    assert bool(state["enabled"]) == enabled
    if enabled:
        assert state["ipv4_ready"]
    if active:
        assert state["active_channel"] == active
    print(json.dumps({k: state[k] for k in ("enabled", "active_channel", "ipv4_ready", "ready_count", "required_count")}))

if command == "exit":
    cascade.set_role("exit")
    set_service_channels(channels)
    bundle = ensure_service_bundle()
    assert bundle["complete"], [(c["id"], c["ready"]) for c in bundle["channels"]]
    write("bundle.json", bundle)
    print("Gateway B: four service channels exported")
elif command == "client":
    cid = create_client("CI client", "xray_reality_tcp")
    assert cid
    apply_clients_runtime(stabilize=True)
    client = get_client(cid)
    device = get_primary_device(cid)
    uri = build_protocol_export(client, "xray-reality-tcp", device).body
    assert uri.startswith("vless://")
    out = xray_outbound({"id": "reality_tcp", "payload": uri})
    assert out["settings"]["vnext"][0]["address"] == "10.77.31.11"
    write("client-config.json", {"log":{"loglevel":"warning"},
        "inbounds":[{"listen":"127.0.0.1","port":19090,"protocol":"socks","settings":{"auth":"noauth"}}],
        "outbounds":[out]})
    print("Gateway A: real client exported")
elif command == "import":
    cascade.set_role("client")
    bundle = json.loads((base/"bundle.json").read_text())
    assert bundle["exit_address"] == "10.77.31.12"
    state = cascade.import_bundle(bundle)
    assert not state["enabled"]
    state = cascade.test_all_channels(timeout=30)
    # Log only non-secret probe metadata; never dump bundle payloads/keys.
    for row in state["channels"]:
        last = row.get("last_test") or {}
        print("probe", row["id"], row["status"],
              {f: {"ok": bool(last.get(f, {}).get("ok")),
                   "attempts": last.get(f, {}).get("attempts", 0)}
               for f in ("ipv4", "ipv6")})
    assert state["ready_count"] == 4, [(c["id"], c["status"]) for c in state["channels"]]
    assert state["ipv4_ready"]
    print("Four real Cascade channel probes: PASS")
    cascade.set_mode("manual", manual_channel="reality_tcp")
    check(cascade.enable(), active="reality_tcp")
    fragment = {"routing":{"domainStrategy":"IPIfNonMatch","rules":[
        {"type":"field","network":"tcp,udp","outboundTag":"cascade4"}]}}
    routing.atomic_write_json(routing.managed_routing_path(), fragment, 0o600)
    routing.apply_full_config(routing.build_full_config())
    print("Gateway A: persisted cascade4 Routing applied")
elif command == "split-routing":
    import ipaddress
    from app.routing import templates
    domain = sys.argv[2]
    assert domain == "example.com", "unexpected split test domain"
    networks = [str(ipaddress.IPv4Network(item + "/32")) for item in sys.argv[3:]]
    assert networks and all(ipaddress.IPv4Network(item).is_global for item in networks)
    candidate = templates.stage_smart_routing({
        "preset": "custom",
        "russia_scope": "none",
        "local_action": "cascade4",
        "blocked_action": "cascade4",
        "ads_action": "cascade4",
        "default_action": "cascade4",
        "custom_direct4_domains": "full:" + domain,
        "custom_direct4_ips": "\n".join(networks),
    })
    assert candidate["ready"], candidate["message"]
    rules = candidate["managed_fragment"]["routing"]["rules"]
    assert any(r.get("domain") == ["full:" + domain] and "ip" not in r and r["outboundTag"] == "direct4" for r in rules), rules
    assert any(set(r.get("ip") or []) == set(networks) and "domain" not in r and r["outboundTag"] == "direct4" for r in rules), rules
    templates.root_apply_candidate()
    live = json.loads(routing.xray_config_path().read_text())["routing"]
    assert live["domainStrategy"] == "IPOnDemand"
    assert live["rules"][0]["outboundTag"] == "direct4", live
    print("Real smart policy checked and applied: PASS")
elif command == "restore-cascade-policy":
    fragment = {"routing":{"domainStrategy":"IPIfNonMatch","rules":[
        {"type":"field","network":"tcp,udp","outboundTag":"cascade4"}]}}
    routing.atomic_write_json(routing.managed_routing_path(), fragment, 0o600)
    routing.apply_full_config(routing.build_full_config())
elif command == "mode":
    selected = sys.argv[2]
    check(cascade.set_mode("manual", manual_channel=selected), active=selected)
elif command == "save-transaction":
    import subprocess
    def pid(unit):
        value = subprocess.check_output(["systemctl", "show", unit, "-p", "MainPID", "--value"], text=True).strip()
        assert int(value) > 0, unit
        return value
    units = ["sg-gateway-cascade.service", "xray.service", "mihomo.service"]
    before = {unit: pid(unit) for unit in units}
    for _ in range(5):
        check(cascade.set_mode("priority", channel_ids=channels, priority=channels), active="reality_tcp")
    reordered = [channels[0], channels[2], channels[1], channels[3]]
    check(cascade.set_mode("priority", channel_ids=reordered, priority=reordered), active="reality_tcp")
    assert {unit: pid(unit) for unit in units} == before, "unchanged active route restarted service"
    print("Repeated save and reserve reordering: zero service restarts PASS")
    switched = [channels[1], channels[0], channels[2], channels[3]]
    check(cascade.set_mode("priority", channel_ids=switched, priority=switched), active="xhttp_reality")
    new_pid = pid("sg-gateway-cascade.service")
    assert new_pid != before["sg-gateway-cascade.service"]
    for _ in range(3):
        check(cascade.set_mode("priority", channel_ids=switched, priority=switched), active="xhttp_reality")
    assert pid("sg-gateway-cascade.service") == new_pid
    print("Combined selection/priority switch and repeated saves: PASS")
elif command == "check":
    check(cascade.overview(), active=sys.argv[2])
    assert any(r.get("outboundTag") == "cascade4" for r in routing.load_managed_fragment()["routing"]["rules"])
elif command == "disable":
    check(cascade.disable(), enabled=False)
    assert any(r.get("outboundTag") == "block" for r in routing.load_managed_fragment()["routing"]["rules"])
    print("Persisted Cascade route fail-closed when disabled")
elif command == "enable":
    check(cascade.enable())
    assert any(r.get("outboundTag") == "cascade4" for r in routing.load_managed_fragment()["routing"]["rules"])
elif command == "no-heartbeat":
    import subprocess
    # Real installed cgroup: one transport, no persistent peer Python process.
    assert subprocess.run(["systemctl", "is-active", "--quiet", "sg-gateway-cascade.service"]).returncode == 0
    def resident_sync_processes():
        matches = []
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                cmd = (proc / "cmdline").read_bytes().split(b"\0")
            except OSError:
                continue
            if b"app.cascade.peer_heartbeat" in cmd or b"app.cascade.peer_notify" in cmd:
                matches.append(proc.name)
        return matches
    for _ in range(4):
        assert not resident_sync_processes(), "persistent Cascade sync process"
        time.sleep(5)
    print("No persistent Cascade heartbeat/notify process during active data plane: PASS")
elif command == "cpu":
    def cpu():
        return list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:]))
    start=cpu()
    time.sleep(30)
    end=cpu()
    delta=[b-a for a,b in zip(start,end)]
    total=sum(delta[:8])
    idle=delta[3]+delta[4]
    print(f"CPU busy over 30 s: {100*(total-idle)/total:.2f}%")
else:
    raise SystemExit("unknown lab command")
