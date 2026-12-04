"""SG-Gateway 23.07: Cascade management tokens must never cross plaintext HTTP."""
from types import SimpleNamespace
import urllib.error
import urllib.request

import pytest

from app.cascade import peer_state


def test_http_peer_push_rejected_before_credentials_are_used(monkeypatch):
    monkeypatch.setattr(peer_state, "_peer_open", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("network request forbidden")))
    state = {"peer_control": {"url": "http://example.test/cascade/peer-state", "token": "secret"}}
    outcome = peer_state.push_peer_state(state)
    assert not outcome["ok"]
    assert "HTTPS" in outcome["message"]


def test_https_failure_never_retries_plain_http(monkeypatch):
    monkeypatch.setattr(peer_state, "load_config", lambda: SimpleNamespace(server_name="inside", public_address="198.51.100.1"))
    requested = []
    def fail(request, *, timeout):
        requested.append(request.full_url)
        raise OSError("down")
    monkeypatch.setattr(peer_state, "_peer_open", fail)
    state = {
        "peer_control": {"url": "https://example.test/cascade/peer-state", "token": "secret"},
        "selected_channels": ["awg31", "reality_tcp", "xhttp_reality", "mieru"],
        "channels": [],
        "priority": ["awg31", "reality_tcp", "xhttp_reality", "mieru"],
        "active_channel": "awg31",
    }
    assert not peer_state.push_peer_state(state)["ok"]
    assert requested == ["https://example.test/cascade/peer-state"]


def test_bundle_fetch_plaintext_rejected(monkeypatch):
    monkeypatch.setattr(peer_state, "_peer_open", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("network request forbidden")))
    with pytest.raises(ValueError, match="HTTPS"):
        peer_state.fetch_peer_bundle({"url": "http://example.test/cascade/peer-state", "token": "secret"})


def test_bundle_fetch_https_failure_does_not_downgrade(monkeypatch):
    urls = []
    def fail(request, *, timeout):
        urls.append(request.full_url)
        raise OSError("down")
    monkeypatch.setattr(peer_state, "_peer_open", fail)
    with pytest.raises(ValueError, match="channel refresh failed"):
        peer_state.fetch_peer_bundle({"url": "https://example.test/cascade/peer-state", "token": "secret"})
    assert urls == ["https://example.test/cascade/peer-bundle"]


def test_peer_redirect_is_blocked():
    request = urllib.request.Request("https://example.test/cascade/peer-state")
    handler = peer_state._NoPeerRedirect()
    with pytest.raises(urllib.error.HTTPError):
        handler.redirect_request(request, None, 302, "redirect", {}, "http://example.test/steal")


def test_unready_https_descriptor_does_not_advertise_token(monkeypatch):
    from app.security import tls
    monkeypatch.setattr(peer_state, "load_config", lambda: SimpleNamespace(public_address="198.51.100.1", host="", public_port=443))
    monkeypatch.setattr(tls, "overview", lambda: {"https_ready": False})
    monkeypatch.setattr(peer_state, "ensure_peer_token", lambda: (_ for _ in ()).throw(AssertionError("no credential creation")))
    assert peer_state.peer_control_descriptor() == {"url": "", "token": ""}


def test_https_descriptor_uses_cert_hostname(monkeypatch):
    from app.security import tls
    monkeypatch.setattr(peer_state, "load_config", lambda: SimpleNamespace(public_address="198.51.100.1", host="", public_port=443))
    monkeypatch.setattr(tls, "overview", lambda: {"https_ready": True, "domain": "gateway.example.test"})
    monkeypatch.setattr(peer_state, "ensure_peer_token", lambda: "secret")
    assert peer_state.peer_control_descriptor() == {
        "url": "https://gateway.example.test/cascade/peer-state",
        "token": "secret",
    }
