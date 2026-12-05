import subprocess
from unittest.mock import Mock
from app.cascade import channel_test

def test_probe_cannot_bypass_socks_and_retries_transient_error(monkeypatch):
    monkeypatch.setattr(channel_test.shutil, "which", lambda _: "/usr/bin/curl")
    monkeypatch.setattr(channel_test.time, "sleep", lambda _: None)
    run = Mock(side_effect=[
        subprocess.CompletedProcess([], 97, "", "SOCKS handshake failed"),
        subprocess.CompletedProcess([], 0, "8.8.8.8\n", ""),
    ])
    monkeypatch.setattr(channel_test.subprocess, "run", run)
    result = channel_test._curl_through_socks(19091, "ipv4", 25)
    assert result == {"ok": True, "ip": "8.8.8.8", "message": "OK", "attempts": 2}
    for call in run.call_args_list:
        command = call.args[0]
        assert command[command.index("--noproxy") + 1] == ""
        assert command[command.index("--socks5-hostname") + 1] == "127.0.0.1:19091"
        assert call.kwargs["timeout"] <= 12

def test_probe_rejects_non_ip_private_and_wrong_family(monkeypatch):
    monkeypatch.setattr(channel_test.shutil, "which", lambda _: "/usr/bin/curl")
    for value in ("<html>ok</html>", "127.0.0.1", "2001:4860:4860::8888"):
        monkeypatch.setattr(channel_test.subprocess, "run", Mock(return_value=
            subprocess.CompletedProcess([], 0, value, "")))
        result = channel_test._curl_through_socks(19091, "ipv4", 25)
        assert not result["ok"] and not result["ip"]

def test_probe_does_not_report_success_for_failed_transport(monkeypatch):
    monkeypatch.setattr(channel_test.shutil, "which", lambda _: "/usr/bin/curl")
    monkeypatch.setattr(channel_test.time, "sleep", lambda _: None)
    monkeypatch.setattr(channel_test.subprocess, "run", Mock(return_value=
        subprocess.CompletedProcess([], 7, "", "")))
    result = channel_test._curl_through_socks(19091, "ipv4", 25)
    assert not result["ok"] and result["attempts"] == 2

def test_probe_accepts_real_ipv6_address(monkeypatch):
    monkeypatch.setattr(channel_test.shutil, "which", lambda _: "/usr/bin/curl")
    monkeypatch.setattr(channel_test.subprocess, "run", Mock(return_value=
        subprocess.CompletedProcess([], 0, "2001:4860:4860::8888", "")))
    assert channel_test._curl_through_socks(19091, "ipv6", 25)["ok"]
