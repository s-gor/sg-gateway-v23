# SG-Gateway RUN35 — Runtime Control registration
# Only registers existing handlers. No service restarts here.

from sg_hostd import commands as c

handlers = {
    "runtime.restart.all": c._restart_active_protocol_runtimes,
    "runtime.restart.xray": c._runtime_restart_xray,
    "runtime.restart.mihomo": c._runtime_restart_mihomo,
    "runtime.restart.singbox": c._runtime_restart_singbox,
    "runtime.restart.naiveproxy": c._runtime_restart_naiveproxy,
    "runtime.restart.awg31": c._runtime_restart_awg31,
    "runtime.restart.cascade-ingress": c._runtime_restart_cascade_ingress,
}

for name, handler in handlers.items():
    c._COMMANDS.setdefault(name, handler)