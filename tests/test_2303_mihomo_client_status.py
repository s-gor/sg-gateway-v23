from pathlib import Path

from app.mihomo.service import _protocol_runtime_view


ROOT = Path(__file__).resolve().parents[1]


def _pending_mieru(*, has_clients: bool) -> dict:
    return _protocol_runtime_view(
        "mieru",
        "Mieru",
        "TCP",
        {"mieru_enabled": True},
        {"mieru_enabled": False},
        active_protocols=set(),
        has_clients=has_clients,
    )


def test_mieru_pending_with_existing_client_is_not_labelled_connect_client() -> None:
    state = _pending_mieru(has_clients=True)

    assert state["state"] == "pending"
    assert state["has_clients"] is True
    assert state["state_label"] == "Готово к применению"
    assert "клиентский доступ уже создан" in state["state_note"]


def test_mieru_pending_without_credentials_still_requests_client() -> None:
    state = _pending_mieru(has_clients=False)

    assert state["state"] == "pending"
    assert state["has_clients"] is False
    assert state["state_label"] == "Подключите клиента"
    assert "создайте клиентский доступ" in state["state_note"]


def test_mihomo_settings_panel_no_longer_owns_runtime_switch_copy() -> None:
    panel = (ROOT / "app/web/templates/_mihomo_panel.html").read_text(encoding="utf-8")
    connections = (ROOT / "app/web/templates/connections.html").read_text(encoding="utf-8")

    assert "data-runtime-has-clients" not in panel
    assert "data-runtime-switch" not in panel
    assert "Подключите клиента" not in panel
    for protocol in ("Mieru", "AnyTLS", "TUIC v5"):
        assert f"<strong>{protocol}</strong>" in connections
    for key in ("mieru", "anytls", "tuic"):
        assert f'data-protocol-settings="{key}"' in connections
