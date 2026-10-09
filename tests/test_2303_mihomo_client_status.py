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


def test_mihomo_panel_uses_real_client_presence_for_pending_switch_copy() -> None:
    template = (ROOT / "app/web/templates/_mihomo_panel.html").read_text(
        encoding="utf-8"
    )

    assert "data-runtime-has-clients" in template
    assert "mihomo_state" not in template
    assert "mieru_state.has_clients" in template
    assert "anytls_state.has_clients" in template
    assert "tuic_state.has_clients" in template
    assert "const hasClients = control.dataset.runtimeHasClients === '1';" in template
    assert "hasClients ? 'Готово к применению' : 'Подключите клиента'" in template
