"""Regressions for field failures reported on 23.07.071226."""
import json
import re
import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from app.cascade import runtime, channel_test
from sg_hostd import data_backup_runtime

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = ["reality_tcp", "xhttp_reality", "awg31", "mieru"]


def test_ipv6_from_active_channel_not_import_flag_or_reserve(tmp_path, monkeypatch):
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))
    initial = {
        "format": "sg-cascade-state-v2", "role": "client", "enabled": True,
        "mode": "priority", "priority": CHANNELS, "selected_channels": CHANNELS,
        "active_channel": CHANNELS[0],
        "requested_families": {"ipv4": True, "ipv6": False},
        "families": {"ipv4": True, "ipv6": False},
        "channels": {key: {"id": key, "ready": True, "payload": "test"} for key in CHANNELS},
    }
    state.write_text(json.dumps(initial))
    service, xray, ingress = Mock(), Mock(), Mock()
    monkeypatch.setattr(runtime, "_service_action", service)
    monkeypatch.setattr(runtime, "_refresh_xray_runtime", xray)
    monkeypatch.setattr(runtime, "_refresh_ingress_runtime", ingress)
    monkeypatch.setattr(channel_test, "test_channel", lambda item, timeout: {
        "ipv4": {"ok": True}, "ipv6": {"ok": item["id"] == CHANNELS[1]},
    })
    result = runtime.test_all_channels()
    assert result["ipv4_ready"] and not result["ipv6_ready"]
    assert result["ipv6_requested"]
    service.assert_not_called()
    result = runtime.set_mode("manual", manual_channel=CHANNELS[1])
    assert result["ipv4_ready"] and result["ipv6_ready"]
    assert runtime.family_capabilities() == {"ipv4": True, "ipv6": True}
    result = runtime.set_mode("manual", manual_channel=CHANNELS[0])
    assert not result["ipv6_ready"]
    assert runtime.family_capabilities() == {"ipv4": True, "ipv6": False}
    assert xray.call_count == 2


@pytest.mark.parametrize("enabled,present,listening,success", [
    (False, False, False, True),
    (False, True, True, False),
    (True, False, False, False),
    (True, True, False, False),
    (True, True, True, True),
    (None, True, True, True),
])
def test_installer_reality_listener_matches_saved_protocol(tmp_path, enabled, present, listening, success):
    installer = (ROOT / "install.sh").read_text()
    helper = re.search(r"^verify_reality_tcp_listener\(\) \{.*?^\}", installer, re.M | re.S).group()
    db = tmp_path / "db.sqlite"
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE connection_settings (engine TEXT, config_json TEXT)")
        connection.execute("INSERT INTO connection_settings VALUES (?, ?)", ("xray", json.dumps({"reality_tcp_enabled": enabled})))
    config = tmp_path / "xray.json"
    config.write_text(json.dumps({"inbounds": [{"tag": "sg-vless-reality-tcp", "listen": "127.0.0.1", "port": 10443}] if present else []}))
    mapping = tmp_path / "map"
    mapping.write_text("test.example 127.0.0.1:10443;" if present else "")
    sockets = "LISTEN 0 128 127.0.0.1:10443 0.0.0.0:* users:((xray,pid=1))" if listening else ""
    result = subprocess.run(["bash", "-c", helper + '\nverify_reality_tcp_listener "$@"', "test", str(config), str(db), "10443", sockets, str(mapping), "test.example"], capture_output=True, text=True)
    assert (result.returncode == 0) == success, result.stdout + result.stderr


def test_backup_name_contains_panel_server_name(tmp_path, monkeypatch):
    (tmp_path / "sg-gateway.env").write_text("SG_GATEWAY_SERVER_NAME=sg-gateway-fr\n")
    name = data_backup_runtime._source_server_name(tmp_path)
    assert name == "sg-gateway-fr"
    filename = data_backup_runtime._archive_name(server_name=name)
    assert filename.startswith("SG-Gateway-CLIENTS-")
    assert filename.endswith("-sg-gateway-fr.sgbackup")
    (tmp_path / "sg-gateway.env").write_text("SG_GATEWAY_SERVER_NAME=../France / server\n")
    name = data_backup_runtime._source_server_name(tmp_path)
    assert name and "/" not in name and ".." not in name
