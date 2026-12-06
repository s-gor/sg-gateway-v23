from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.cascade import peer_state, peer_notify

CHANNELS = ["reality_tcp", "xhttp_reality", "awg31", "mieru"]


def doc(**changes):
    return {"gateway_a": "A", "gateway_a_address": "8.8.8.8",
            "selected_channels": CHANNELS, "priority": CHANNELS,
            "active_channel": CHANNELS[0], "ready_channels": CHANNELS,
            "enabled": True, "sync_mode": "event",
            "status_url": "https://a.example/cascade/peer-status", **changes}


@pytest.fixture
def store(tmp_path, monkeypatch):
    state = tmp_path / "peer.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_PEER_STATE_PATH", str(state))
    monkeypatch.setenv("SG_GATEWAY_CASCADE_PEER_TOKEN_PATH", str(tmp_path / "token"))
    token = peer_state.ensure_peer_token()
    return state, token


def test_event_snapshot_keeps_last_status_without_heartbeat(store):
    path, token = store
    peer_state.accept_peer_state(doc(), token, remote_address="8.8.8.8")
    stored = json.loads(path.read_text())
    stored["received_at"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    path.write_text(json.dumps(stored))
    view = peer_state.peer_state_overview()
    assert view["connected"] and not view["verified"]
    assert view["status_label"] == "включён · последний статус"
    assert view["active_channel"] == CHANNELS[0]
    assert view["age_seconds"] > 86400
    assert "status_url" not in view and "status_ip" not in view


def test_visible_page_checks_fresh_state_without_disk_writes(store, monkeypatch):
    path, token = store
    peer_state.accept_peer_state(doc(), token, remote_address="8.8.8.8")
    old = path.read_bytes()
    fetch = Mock(return_value=doc(active_channel=CHANNELS[1]))
    monkeypatch.setattr(peer_state, "_fetch_status_at_peer", fetch)
    view = peer_state.refresh_peer_view()
    fetch.assert_called_once_with("https://a.example/cascade/peer-status", "8.8.8.8", token)
    assert view["verified"] and view["active_channel"] == CHANNELS[1]
    assert path.read_bytes() == old
    assert view["status_label"] == "включён · проверен"
    fetch.reset_mock()
    peer_state.peer_state_overview()
    fetch.assert_not_called()


def test_unreachable_a_keeps_last_state_but_marks_unverified(store, monkeypatch):
    path, token = store
    peer_state.accept_peer_state(doc(), token, remote_address="8.8.8.8")
    monkeypatch.setattr(peer_state, "_fetch_status_at_peer", Mock(side_effect=OSError("down")))
    view = peer_state.refresh_peer_view()
    assert not view["verified"] and view["status_label"] == "статус не подтверждён"
    assert view["active_channel"] == CHANNELS[0]


@pytest.mark.parametrize("address,url", [
    ("127.0.0.1", "https://a.example/cascade/peer-status"),
    ("10.0.0.1", "https://a.example/cascade/peer-status"),
    ("", "https://a.example/cascade/peer-status"),
    ("8.8.8.8", "http://a.example/cascade/peer-status"),
    ("8.8.8.8", "https://a.example/other"),
    ("8.8.8.8", "https://a.example/cascade/peer-status?extra=1"),
])
def test_callback_rejects_untrusted_ip_or_url(store, monkeypatch, address, url):
    _, token = store
    peer_state.accept_peer_state(doc(status_url=url), token, remote_address=address)
    fetch = Mock(side_effect=AssertionError("network not allowed"))
    monkeypatch.setattr(peer_state, "_fetch_status_at_peer", fetch)
    assert not peer_state.refresh_peer_view()["verified"]
    fetch.assert_not_called()


def test_a_status_authentication_and_service_truth(monkeypatch):
    state = {"role": "client", "peer_control": {"token": "shared"},
             "enabled": True, "selected_channels": CHANNELS, "active_channel": CHANNELS[0],
             "channels": [{"id": k, "ready": True} for k in CHANNELS]}
    monkeypatch.setattr(peer_state, "load_config", lambda: SimpleNamespace(server_name="A", public_address="8.8.8.8"))
    import subprocess
    check = Mock(return_value=SimpleNamespace(returncode=3))
    monkeypatch.setattr(subprocess, "run", check)
    with pytest.raises(PermissionError):
        peer_state.authorized_local_status(state, "wrong")
    check.assert_not_called()
    document = peer_state.authorized_local_status(state, "shared")
    assert not document["enabled"] and not document["active_channel"]
    assert "peer_control" not in document and "token" not in document
    check.return_value = SimpleNamespace(returncode=0)
    assert peer_state.authorized_local_status(state, "shared")["enabled"]


def test_startup_notifier_exits_after_one_event(monkeypatch):
    state = {"role": "client", "enabled": True}
    monkeypatch.setattr(peer_notify, "overview", lambda: state)
    push = Mock(return_value={"ok": True})
    monkeypatch.setattr(peer_notify, "push_peer_state", push)
    assert peer_notify.main() == 0
    push.assert_called_once_with(state, timeout=3.0)
    state["enabled"] = False
    push.reset_mock()
    assert peer_notify.main() == 0
    push.assert_not_called()


def test_pinned_https_uses_verified_hostname_and_observed_address(monkeypatch):
    connections = []
    calls = []
    class Fake:
        def __init__(self, host, port, **kwargs):
            assert host == "a.example" and port == 443
            assert kwargs["context"].check_hostname
            connections.append(self)
        def request(self, method, path, headers):
            assert method == "GET" and path == "/cascade/peer-status"
            self._create_connection(("a.example", 443), 3)
        def getresponse(self):
            return SimpleNamespace(status=200, read=lambda n: json.dumps(doc()).encode())
        def close(self):
            pass
    monkeypatch.setattr(peer_state.http.client, "HTTPSConnection", Fake)
    monkeypatch.setattr(peer_state.socket, "create_connection", lambda address, *a, **k: calls.append(address))
    assert peer_state._fetch_status_at_peer("https://a.example/cascade/peer-status", "8.8.8.8", "shared")["enabled"]
    assert calls == [("8.8.8.8", 443)]
