from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path

import pytest

from app.cascade import peer_state
from app.xray.salamander import (
    MANAGED_VARIANT_MARKER,
    SalamanderError,
    ensure_base_has_no_salamander,
)


ROOT = Path(__file__).resolve().parents[1]


def test_run17_reclaims_stale_sg_managed_finalmask_layer():
    base = {
        MANAGED_VARIANT_MARKER: True,
        "quicParams": {"maxIdleTimeout": 45},
        "udp": [
            {"type": "padding", "settings": {"size": 5}},
            {
                "type": "salamander",
                "settings": {"password": "P" * 32, "packetSize": "512-1200"},
            },
        ],
    }
    cleaned = ensure_base_has_no_salamander(base)
    assert cleaned[MANAGED_VARIANT_MARKER] is True
    assert cleaned["quicParams"] == {"maxIdleTimeout": 45}
    assert cleaned["udp"] == [{"type": "padding", "settings": {"size": 5}}]


def test_run17_reclaims_legacy_managed_layer_with_db_ownership_flag():
    base = {
        "udp": [
            {
                "type": "salamander",
                "settings": {"password": "P" * 32},
            }
        ]
    }
    cleaned = ensure_base_has_no_salamander(base, managed=True)
    assert "udp" not in cleaned
    assert cleaned[MANAGED_VARIANT_MARKER] is True


def test_run17_still_refuses_unmanaged_salamander_layer():
    with pytest.raises(SalamanderError):
        ensure_base_has_no_salamander(
            {"udp": [{"type": "salamander", "settings": {"password": "foreign"}}]}
        )


def test_run17_peer_bundle_http_error_is_not_hidden_by_scheme_fallback(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout=5.0):
        calls.append(request.full_url)
        body = io.BytesIO(json.dumps({"ok": False, "error": "real Gateway B failure"}).encode())
        raise urllib.error.HTTPError(
            request.full_url,
            409,
            "Conflict",
            hdrs=None,
            fp=body,
        )

    monkeypatch.setattr(peer_state.urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(ValueError) as exc:
        peer_state.fetch_peer_bundle(
            {
                "url": "https://b.example:63443/cascade/peer-state",
                "token": "token",
            }
        )

    assert calls == ["https://b.example:63443/cascade/peer-bundle"]
    assert "HTTP 409" in str(exc.value)
    assert "real Gateway B failure" in str(exc.value)
    assert "400" not in str(exc.value)


def test_run17_peer_bundle_route_is_read_only():
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    start = main.index('@app.get("/cascade/peer-bundle")')
    end = main.index('@app.post("/cascade/peer-state")', start)
    section = main[start:end]
    assert "ensure_cascade_service_bundle(refresh_runtime=False)" in section


def test_run17_bundle_builder_keeps_explicit_non_mutating_mode():
    source = (ROOT / "app/cascade/bundle.py").read_text(encoding="utf-8")
    assert "def ensure_service_bundle(*, refresh_runtime: bool = True)" in source
    assert "if refresh_runtime:" in source
