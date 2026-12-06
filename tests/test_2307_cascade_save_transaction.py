from __future__ import annotations

import json
import threading
from unittest.mock import Mock

import pytest
from app.cascade import runtime, sidecar

BASE = ["reality_tcp", "xhttp_reality", "awg31", "mieru"]
NEW = ["hysteria2", "tuic", "xhttp_tls", "anytls"]


@pytest.fixture
def setup_state(tmp_path, monkeypatch):
    path = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(path))
    state = {
        "role": "client", "enabled": True, "mode": "priority",
        "manual_channel": "", "active_channel": BASE[0],
        "selected_channels": BASE, "priority": BASE,
        "families": {"ipv4": True, "ipv6": False},
        "channels": {key: {"id": key, "ready": True, "payload": "test"}
                     for key in BASE + NEW},
    }
    path.write_text(json.dumps(state))
    service, xray, ingress = Mock(), Mock(), Mock()
    monkeypatch.setattr(runtime, "_service_action", service)
    monkeypatch.setattr(runtime, "_refresh_xray_runtime", xray)
    monkeypatch.setattr(runtime, "_refresh_ingress_runtime", ingress)
    return path, state, service, xray, ingress


def test_combined_selection_mode_switch_restarts_only_once(setup_state):
    path, state, service, xray, ingress = setup_state
    result = runtime.set_mode("priority", channel_ids=NEW, priority=NEW)
    assert result["selected_channels"] == NEW
    assert result["active_channel"] == NEW[0]
    service.assert_called_once_with("restart", required=True)
    xray.assert_called_once()
    ingress.assert_called_once()
    assert sidecar._active_channel(json.loads(path.read_text()))["id"] == NEW[0]


def test_repeated_save_and_priority_change_keep_active_runtime(setup_state):
    path, state, service, xray, ingress = setup_state
    runtime.set_mode("priority", channel_ids=BASE, priority=BASE)
    assert json.loads(path.read_text()) == state
    runtime.set_mode("priority", channel_ids=BASE, priority=[BASE[0], BASE[2], BASE[1], BASE[3]])
    for mock in (service, xray, ingress):
        mock.assert_not_called()


def test_selection_without_ready_channels_stops_not_fifth_channel(setup_state):
    path, state, service, xray, ingress = setup_state
    for key in NEW:
        state["channels"][key]["ready"] = False
    path.write_text(json.dumps(state))
    result = runtime.set_mode("priority", channel_ids=NEW, priority=NEW)
    assert result["selected_channels"] == NEW
    assert not result["enabled"] and not result["active_channel"]
    service.assert_called_once_with("stop", required=True)
    xray.assert_called_once()
    ingress.assert_called_once()


def test_failed_switch_restores_previous_selection(setup_state):
    path, state, service, xray, ingress = setup_state
    xray.side_effect = [runtime.CascadeError("test failure"), None]
    with pytest.raises(runtime.CascadeError):
        runtime.set_mode("priority", channel_ids=NEW, priority=NEW)
    assert json.loads(path.read_text()) == state


def test_concurrent_save_rejected_without_state_change(setup_state):
    path, state, service, xray, ingress = setup_state
    errors = []
    def attempt():
        try:
            runtime.set_mode("priority", channel_ids=NEW, priority=NEW)
        except runtime.CascadeError as exc:
            errors.append(str(exc))
    with runtime._mutation_lock:
        thread = threading.Thread(target=attempt)
        thread.start()
        thread.join(2)
        assert not thread.is_alive()
    assert len(errors) == 1
    assert json.loads(path.read_text()) == state
    service.assert_not_called()


def test_invalid_active_and_manual_channel_rejected(setup_state):
    path, state, *_ = setup_state
    state["active_channel"] = NEW[0]
    state["mode"] = "manual"
    state["manual_channel"] = NEW[0]
    assert runtime._choose_active_channel(state) == ""
    with pytest.raises(sidecar.SidecarError):
        sidecar._active_channel(state)
