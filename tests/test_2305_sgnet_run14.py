"""SG-Net RUN14: client apply readiness and permanent Nginx 443 ALPN route."""
from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

from sg_hostd import sgnet_recovery, sgnet_runtime

ROOT = Path(__file__).resolve().parents[1]


def test_client_apply_waits_for_actual_tls_alpn(monkeypatch):
    calls = []
    monkeypatch.setattr(sgnet_runtime.subprocess, "run", lambda *a, **k:
                        calls.append((a, k)) or SimpleNamespace(returncode=0))
    checks = iter([False, False, True])
    monkeypatch.setattr(sgnet_recovery, "_tls_ready", lambda: next(checks))
    monkeypatch.setattr(sgnet_runtime.time, "sleep", lambda _: None)
    assert sgnet_runtime._run_service() is True
    assert len(calls) == 1
    assert calls[0][0][0] == ["systemctl", "restart", "sg-gateway-sgnet.service"]
    assert not any("is-active" in str(args) for args, _ in calls)


def test_client_apply_restart_failure_does_not_attempt_tls(monkeypatch):
    monkeypatch.setattr(sgnet_runtime.subprocess, "run", lambda *a, **k:
                        SimpleNamespace(returncode=1))
    monkeypatch.setattr(sgnet_recovery, "_tls_ready", lambda:
                        (_ for _ in ()).throw(AssertionError("must not probe TLS")))
    assert sgnet_runtime._run_service() is False


def test_client_apply_tls_timeout_does_not_spin_forever(monkeypatch):
    monkeypatch.setattr(sgnet_runtime.subprocess, "run", lambda *a, **k:
                        SimpleNamespace(returncode=0))
    monkeypatch.setattr(sgnet_recovery, "_tls_ready", lambda: False)
    clock = [0]
    monkeypatch.setattr(sgnet_runtime.time, "monotonic",
                        lambda: (clock.__setitem__(0, clock[0] + 10) or clock[0]))
    monkeypatch.setattr(sgnet_runtime.time, "sleep", lambda _: None)
    assert sgnet_runtime._run_service() is False


def test_canonical_nginx_renderer_persists_sgnet_and_anytls(tmp_path):
    # Extract the actual renderer rather than trusting a textual comment.
    source = (ROOT / "deploy/configure-panel-access.sh").read_text()
    assert source.count("write_stream_config(){") == 1
    body = source.split("write_stream_config(){", 1)[1].split("write_https_site(){", 1)[0]
    output = tmp_path / "443.conf"
    invoke = "\n".join((
        "set -Eeuo pipefail",
        "STREAM_CONF="+str(output),
        "REALITY_SNI=www.bing.com",
        "XHTTP_REALITY_SNI=www.cloudflare.com",
        "XRAY_INTERNAL_PORT=10443",
        "XHTTP_REALITY_INTERNAL_PORT=10444",
        "TLS_EDGE_INTERNAL_PORT=10447",
        "MIERU_TCP_INTERNAL_PORT=10448",
        "ANYTLS_TCP_INTERNAL_PORT=10449",
        "ANYTLS_ALPN=sg-anytls",
        "SGNET_TCP_INTERNAL_PORT=18443",
        "SGNET_ALPN=sg-net/1",
        "write_stream_config(){" + body,
        "write_stream_config 127.0.0.1:7444 example.com",
    ))
    result = subprocess.run(["bash", "-c", invoke], text=True, capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    conf = output.read_text()
    assert "~\\bsg-net/1\\b 127.0.0.1:18443;" in conf
    assert "~\\bsg-anytls\\b 127.0.0.1:10449;" in conf
    assert "default $sg_gateway_protocol_backend;" in conf
    assert "www.bing.com 127.0.0.1:10443;" in conf
    assert "www.cloudflare.com 127.0.0.1:10444;" in conf
    assert "example.com 127.0.0.1:10447;" in conf
    assert conf.count("sg-net/1") == 1


def test_run14_installer_never_restarts_sgnet_or_nginx():
    installer = (ROOT / "deploy/sgnet-client-apply-run14.sh").read_text()
    assert "systemctl restart sg-hostd.service" in installer
    assert "systemctl restart sg-gateway-sgnet.service" not in installer
    assert "systemctl reload nginx" not in installer
    assert "systemctl restart nginx" not in installer
    assert "sgnet-before-run14" in installer
    assert "exit 0" in installer


def test_full_installer_rebuilds_sgnet_route_and_run14_requires_run13():
    install = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert r"~\bsg-net/1\b 127.0.0.1:18443;" in install
    updater = (ROOT / "deploy/update-from-github-core.sh").read_text(encoding="utf-8")
    assert "configure-panel-access.sh" in updater
    assert "--mode stream-refresh" in updater
    run = (ROOT / "deploy/sgnet-client-apply-run14.sh").read_text(encoding="utf-8")
    assert 'from sg_hostd.sgnet_recovery import _tls_ready' in run
