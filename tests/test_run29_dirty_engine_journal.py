from app.clients.repository import (
    create_client,
    create_device,
    delete_device,
    set_device_enabled,
    update_device,
)
from app.db import connect


def _dirty() -> set[str]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT engine FROM runtime_dirty_engines ORDER BY engine"
        ).fetchall()
    return {str(row["engine"]) for row in rows}


def _clear_dirty() -> None:
    with connect() as connection:
        connection.execute("DELETE FROM runtime_dirty_engines")


def test_create_disable_enable_and_delete_keep_dirty_engine_identity(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client_id = create_client("AAA-USA", "xray")
    assert client_id is not None
    assert _dirty() == {"xray"}

    _clear_dirty()
    device_id = create_device(client_id, "MOB", "xray")
    assert device_id is not None
    assert _dirty() == {"xray"}

    _clear_dirty()
    assert set_device_enabled(device_id, False)
    assert _dirty() == {"xray"}

    _clear_dirty()
    assert set_device_enabled(device_id, True)
    assert _dirty() == {"xray"}

    _clear_dirty()
    assert delete_device(device_id)
    assert _dirty() == {"xray"}


def test_edit_journal_keeps_removed_engine_so_live_runtime_can_drop_it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client_id = create_client("AAA-USA", "recommended")
    assert client_id is not None
    _clear_dirty()

    device_id = create_device(client_id, "TV", "recommended")
    assert device_id is not None
    _clear_dirty()

    assert update_device(client_id, device_id, "TV", None, "xray")
    # sgclient was physically deleted from device_credentials, but it must
    # remain in the journal so its shared runtime/export is rebuilt.
    assert _dirty() == {"sgclient", "xray"}


def test_device_limit_four_is_enforced_by_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client_id = create_client("AAA-USA", "xray")
    assert client_id is not None

    # Primary access already consumes slot 1.
    assert create_device(client_id, "MOB", "xray") is not None
    assert create_device(client_id, "TV", "xray") is not None
    assert create_device(client_id, "HOME", "xray") is not None
    assert create_device(client_id, "FIFTH", "xray") is None
