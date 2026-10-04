from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_gateway_a_owns_four_channel_selection_and_gateway_b_only_mirrors_it():
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    client_part, exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)

    assert "КАНАЛЫ CASCADE · 10 ПРОФИЛЕЙ" in client_part
    assert "Перетаскивайте профили между 12 позициями." in client_part\n    assert "data-cascade-grid-form" in client_part
    assert ">Сохранить</button>" in client_part
    assert "ВЫБОР GATEWAY A" in exit_part
    assert "Gateway B ничего не выбирает" in exit_part
    assert ">Сохранить</button>" not in exit_part


def test_bundle_carries_all_available_credentials_and_peer_control():
    source = (ROOT / "app/cascade/bundle.py").read_text(encoding="utf-8")

    assert "Gateway A" in source
    assert '"peer_control"' in source
    assert "_active_channel_specs()" in source
    assert "HTTPS_CHANNEL_SPECS if _https_ready() else ()" in source
    assert '"channels": [by_id[key] for key in supported_order if key in by_id]' in source


def test_peer_state_endpoint_is_public_but_bearer_authenticated():
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    auth = (ROOT / "app/security/auth.py").read_text(encoding="utf-8")
    peer = (ROOT / "app/cascade/peer_state.py").read_text(encoding="utf-8")

    assert '@app.post("/cascade/peer-state")' in main
    assert '"cascade_peer_state"' in auth
    assert "hmac.compare_digest" in peer
    assert '"selected_channels": selected' in peer
    assert '"active_channel": active' in peer
    assert '"received_at": _utc_now()' in peer


def test_gateway_a_pushes_state_after_selection_mode_test_and_enable_disable():
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")

    assert "set_cascade_selected_channels" in main
    assert main.count("push_cascade_peer_state(") >= 6
