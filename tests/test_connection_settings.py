from types import SimpleNamespace

from app.clients import exports
from app.clients.exports import build_awg_config, build_xray_link
from app.clients.repository import create_client, get_client
from app.connections.service import list_connections
from app.connections.settings import get_connection_settings, update_connection_settings
from app.db import init_db
from app.main import create_app
from app.maintenance.operations import list_operations


def test_update_connection_settings_changes_new_exports(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from app.engines import provisioning

    monkeypatch.setattr(
        provisioning,
        "_awg_keypair",
        lambda: ("CLIENT_PRIVATE_KEY_TEST", "CLIENT_PUBLIC_KEY_TEST"),
    )
    init_db()

    awg = get_connection_settings("amneziawg")
    awg_config = dict(awg.config)
    awg_config["server_public_key"] = "SERVER_PUBLIC_KEY_TEST"
    updated = update_connection_settings("amneziawg", "vpn.test", 60000, awg_config)
    assert updated is True

    xray = get_connection_settings("xray")
    xray_config = dict(xray.config)
    xray_config["xhttp_tls_enabled"] = True
    xray_config["vless_encryption"] = "mlkem768x25519plus.native/xorpub/random.5min.0rtt"
    updated = update_connection_settings("xray", "xray.test", 443, xray_config)
    assert updated is True

    monkeypatch.setattr(
        exports,
        "_xray_profile",
        lambda profile_id, xray_state=None: (
            {"host": "xray.test", "tls_domain": ""},
            SimpleNamespace(
                id=profile_id,
                title="VLESS XHTTP TLS",
                enabled=True,
                ready=True,
                port=443,
                path="/sg-xhttp-tls",
                mode="auto",
                xmux_enabled=False,
                xmux=None,
            ),
        ),
    )

    monkeypatch.setattr(exports, "_working_tls_domain", lambda: "vpn.example.com")
    client_id = create_client(
        "Irina",
        "amneziawg,xray_xhttp_tls",
    )
    client = get_client(client_id)

    assert "Endpoint = vpn.test:585" in build_awg_config(client).body
    assert "@xray.test:443" in build_xray_link(client).body
    assert "security=tls" in build_xray_link(client).body


def test_connection_summaries_are_russian_ready(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_db()

    connections = list_connections()

    assert connections[0].status == "Configured"
    assert connections[0].note.startswith("Адрес: ")
    assert connections[1].status == "Configured"
    assert connections[1].note.startswith("Адрес: ")


def test_invalid_connection_settings_are_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_db()

    original = get_connection_settings("xray")
    updated = update_connection_settings("xray", "xray.test", "not-a-port", original.config)

    current = get_connection_settings("xray")
    operations = list_operations()

    assert updated is False
    assert current.host == original.host
    assert current.port == original.port
    assert operations[0].status == "error"
    assert "Отклонены недопустимые параметры подключения" in operations[0].message


def test_retired_xray_identity_route_is_gone(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SG_GATEWAY_ADMIN_PASSWORD", "secret")
    app = create_app()
    client = app.test_client()
    client.post("/login", data={"password": "secret"})

    response = client.post(
        "/connections/xray",
        data={"public_key": "retired", "short_id": "retired"},
    )

    assert response.status_code == 404


def test_retired_xray_identity_route_stays_gone_with_redirects(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SG_GATEWAY_ADMIN_PASSWORD", "secret")
    app = create_app()
    client = app.test_client()
    client.post("/login", data={"password": "secret"})

    response = client.post(
        "/connections/xray",
        data={"public_key": "retired", "short_id": "retired"},
        follow_redirects=True,
    )

    assert response.status_code == 404
