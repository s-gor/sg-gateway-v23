import importlib
import os

import pytest
from werkzeug.security import generate_password_hash


@pytest.fixture()
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("SG_GATEWAY_SECRET_KEY", "test-secret")
    monkeypatch.setenv("SG_GATEWAY_ADMIN_PASSWORD_HASH", generate_password_hash("12345678"))
    monkeypatch.setenv("SG_GATEWAY_DATA_DIR", str(tmp_path))
    module = importlib.import_module("app.panel.app")
    return module.create_app()


def login(client):
    return client.post("/login", data={"password": "12345678"})


def test_health_without_auth(app):
    response = app.test_client().get("/health")
    assert response.status_code == 200
    assert response.get_json()["version"] == "24.01"


def test_all_pages_render_after_login(app):
    client = app.test_client()
    assert login(client).status_code in (302, 303)
    for path in (
        "/system",
        "/connections",
        "/clients",
        "/outbounds",
        "/routing",
        "/cascade",
        "/security",
        "/maintenance",
        "/help",
    ):
        response = client.get(path)
        assert response.status_code == 200, path


def test_client_and_device_flow(app):
    client = app.test_client()
    login(client)
    assert client.post("/clients/create", data={"name": "Alice"}).status_code in (302, 303)
    page = client.get("/clients").get_data(as_text=True)
    assert "Alice" in page
    assert client.post("/clients/1/devices", data={"name": "Phone"}).status_code in (302, 303)
    page = client.get("/clients").get_data(as_text=True)
    assert "Phone" in page


def test_routing_flow(app):
    client = app.test_client()
    login(client)
    assert client.post(
        "/routing/add",
        data={
            "name": "RU direct",
            "destination": "geosite:ru",
            "outbound": "direct4",
            "family": "both",
        },
    ).status_code in (302, 303)
    page = client.get("/routing").get_data(as_text=True)
    assert "RU direct" in page
    assert "geosite:ru" in page


def test_cascade_requires_four_channels(app):
    client = app.test_client()
    login(client)
    client.post("/cascade/role", data={"role": "a"})
    client.post("/cascade/channels", data={"channels": ["awg31", "mieru", "anytls"]})
    page = client.get("/cascade").get_data(as_text=True)
    assert "0/4" in page
    client.post(
        "/cascade/channels",
        data={"channels": ["awg31", "mieru", "anytls", "tuic"]},
    )
    page = client.get("/cascade").get_data(as_text=True)
    assert "SELECTED" in page
