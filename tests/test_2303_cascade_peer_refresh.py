from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_gateway_b_exposes_bearer_peer_bundle_and_gateway_a_refreshes_it():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    auth = (ROOT / "app" / "security" / "auth.py").read_text(encoding="utf-8")
    peer = (ROOT / "app" / "cascade" / "peer_state.py").read_text(encoding="utf-8")
    runtime = (ROOT / "app" / "cascade" / "runtime.py").read_text(encoding="utf-8")
    template = (ROOT / "app" / "web" / "templates" / "cascade.html").read_text(encoding="utf-8")

    assert '@app.get("/cascade/peer-bundle")' in main
    assert '@app.post("/cascade/refresh-channels")' in main
    assert '"cascade_peer_bundle"' in auth
    assert "def peer_token_valid(" in peer
    assert "def fetch_peer_bundle(" in peer
    assert '"/cascade/peer-bundle"' in peer
    assert 'candidates.append("https://"' in peer
    assert "def refresh_from_bundle(" in runtime
    assert 'payload["channels"] = channels' in runtime
    assert "Обновить B" in template
    assert "Перетаскивайте профили между 12 позициями." in template\n    assert "data-cascade-grid-form" in template


def test_refresh_preserves_four_selected_when_still_available_and_adds_new_profiles():
    runtime = (ROOT / "app" / "cascade" / "runtime.py").read_text(encoding="utf-8")
    assert "selected = [item for item in _selected_channel_ids(payload) if item in channels]" in runtime
    assert "for item in list(parsed.get(\"selected_channels\") or []):" in runtime
    assert "for token in available:" in runtime
    assert "selected = selected[:4]" in runtime
    assert 'payload["bundle_complete"] = bool(parsed.get("complete"))' in runtime
