import base64
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from flask import Flask

from app.clients import sg_subscription as sg
from app.clients import sg_subscription_http_v4 as http
from app.clients.subscription_endpoint import naive_ipv6_uri, with_endpoint

HOST6 = "2a01:cb15:569:700::1234"
HOST4 = "1.2.3.4"
URIS = {
    "xray_reality_tcp": "vless://uuid@vpn.example:443?security=reality&sni=example.org&pbk=key#name",
    "xray_xhttp_reality": "vless://uuid@vpn.example:443?type=xhttp&sni=example.org&extra=%7B%7D&path=%2Fa#name",
    "xray_xhttp_tls": "vless://uuid@vpn.example:443?type=xhttp&security=tls&sni=vpn.example&host=vpn.example#name",
    "xray_hysteria2": "hysteria2://secret@vpn.example:443/?sni=vpn.example&insecure=0#name",
    "mieru": "mierus://user:p%40ss@vpn.example?port=443&protocol=TCP#name",
    "anytls": "anytls://secret@vpn.example:443/?sni=vpn.example&security=tls#name",
    "tuic": "tuic://uuid:secret@vpn.example:443/?sni=vpn.example&alpn=h3#name",
    "naiveproxy": "naive+https://user:secret@vpn.example:443#name",
}
AWG = "[Interface]\nAddress = 10.1.1.2/32\nPrivateKey = secret\n[Peer]\nPublicKey = key\nEndpoint = vpn.example:443\nAllowedIPs = 0.0.0.0/0, ::/0\n"


def document():
    profiles = [
        {"id": key, "name": key, "format": "uri", "ready": True, "uri": uri}
        for key, uri in URIS.items()
    ]
    profiles.append({"id": "amneziawg31", "name": "AWG31", "format": "config", "ready": True, "config": AWG})
    return {
        "client": {"id": 61, "name": "test"},
        "summary": {"devices": 1, "profiles_assigned": 9, "profiles_ready": 9},
        "devices": [{"id": 12, "primary": True, "enabled": True, "profiles": profiles}],
    }


@pytest.mark.parametrize("family,host", [("ipv4", HOST4), ("ipv6", HOST6)])
def test_explicit_address_changes_only_dial_endpoint(family, host):
    original = document()
    changed = with_endpoint(original, family, host)
    assert original == document()
    assert changed["summary"]["profiles_ready"] == (9 if family == "ipv6" else 8)
    assert changed["endpoint"]["omitted"] == (0 if family == "ipv6" else 1)
    profiles = {p["id"]: p for p in changed["devices"][0]["profiles"]}
    for key, uri in URIS.items():
        profile = profiles[key]
        if key == "naiveproxy":
            if family == "ipv4":
                assert not profile["ready"] and "uri" not in profile
            else:
                assert profile["ready"]
                old, new = urlsplit(uri), urlsplit(profile["uri"])
                assert new.hostname == HOST6
                assert (new.scheme, new.username, new.password, new.port, new.path, new.fragment) == (
                    old.scheme, old.username, old.password, old.port, old.path, old.fragment
                )
                assert parse_qs(new.query) == {"sni": ["vpn.example"]}
            continue
        old, new = urlsplit(uri), urlsplit(profile["uri"])
        assert new.hostname == host
        assert (new.scheme, new.username, new.password, new.port, new.path, new.query, new.fragment) == (
            old.scheme, old.username, old.password, old.port, old.path, old.query, old.fragment
        )
    target = f"[{host}]:443" if family == "ipv6" else f"{host}:443"
    assert profiles["amneziawg31"]["config"] == AWG.replace("vpn.example:443", target)


def test_wrong_family_rejected():
    with pytest.raises(ValueError):
        with_endpoint(document(), "ipv6", HOST4)


@pytest.fixture
def app(monkeypatch):
    client = SimpleNamespace(id=61, enabled=True, name="test")
    device = SimpleNamespace(id=12, client_id=61, enabled=True)
    monkeypatch.setattr(http, "get_client", lambda ident: client)
    monkeypatch.setattr(http, "get_device", lambda ident: device)
    monkeypatch.setattr(http, "get_client_by_subscription_token", lambda token: client if token == "sg1_test" else None)
    monkeypatch.setattr(http, "build_sg_subscription_url", lambda c: "https://vpn.example/sg/sub/v1/sg1_test")
    monkeypatch.setattr(http, "build_sg_device_subscription_url", lambda c, d: "https://vpn.example/sg/sub/v1/sg1_test/device/12")
    monkeypatch.setattr(http, "build_sg_subscription_document", lambda c: document())
    monkeypatch.setattr(http, "build_sg_device_subscription_document", lambda c, d: document())
    monkeypatch.setattr(sg, "build_sg_subscription_document", lambda c: document())
    monkeypatch.setattr(sg, "build_sg_device_subscription_document", lambda c, d: document())
    monkeypatch.setattr(http, "endpoint_addresses", lambda: {"ipv4": HOST4, "ipv6": HOST6})
    monkeypatch.setattr(http, "build_qr_svg", lambda url: url)
    instance = Flask(__name__)
    http.register_sg_subscription(instance)
    return instance


@pytest.mark.parametrize("suffix", ["", "/device/12"])
def test_all_feed_formats_and_legacy(app, suffix):
    client = app.test_client()
    path = "/sg/sub/v1/sg1_test" + suffix
    original = client.get(path + "?format=json").get_json()
    assert original == document()
    result = client.get(path + "?format=json&endpoint=ipv6")
    assert result.status_code == 200
    assert result.headers["X-SG-Subscription-Endpoint"] == "ipv6"
    assert result.get_json()["summary"]["profiles_ready"] == 9
    assert result.get_json()["endpoint"]["omitted"] == 0
    native = client.get(path + "?format=sg&endpoint=ipv6").get_data(as_text=True)
    assert f"@[{HOST6}]:443" in native
    naive = next(line for line in native.splitlines() if line.startswith("naive+https://"))
    assert urlsplit(naive).hostname == HOST6
    assert parse_qs(urlsplit(naive).query)["sni"] == ["vpn.example"]
    marker = next(line for line in native.splitlines() if line.startswith("# SG-CONFIG "))
    data = json.loads(marker.removeprefix("# SG-CONFIG "))["data"]
    assert f"Endpoint = [{HOST6}]:443" in base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode()
    compatible = base64.b64decode(client.get(path + "?endpoint=ipv6").data).decode()
    assert f"@[{HOST6}]:443" in compatible
    naive = next(line for line in compatible.splitlines() if line.startswith("naive+https://"))
    assert urlsplit(naive).hostname == HOST6
    assert parse_qs(urlsplit(naive).query)["sni"] == ["vpn.example"]
    assert "naive+https" in base64.b64decode(client.get(path).data).decode()
    assert client.get(path + "?endpoint=anything").status_code == 400
    assert client.get("/sg/sub/v1/unknown?endpoint=ipv6").status_code == 404


@pytest.mark.parametrize("scope,suffix", [("", ""), ("/devices/12", "/device/12")])
def test_qr_same_feed_as_copy(app, scope, suffix):
    client = app.test_client()
    path = "/clients/61" + scope + "/sg-subscription-v1/qr"
    base = "https://vpn.example/sg/sub/v1/sg1_test" + suffix
    assert client.get(path + "?endpoint=ipv6").get_data(as_text=True) == base + "?format=sg&endpoint=ipv6"
    assert client.get(path + "/universal?endpoint=ipv6").get_data(as_text=True) == base + "?endpoint=ipv6"
    assert client.get(path).get_data(as_text=True) == base + "?format=sg"


def test_unavailable_family_not_silently_downgraded(app, monkeypatch):
    monkeypatch.setattr(http, "endpoint_addresses", lambda: {"ipv4": HOST4, "ipv6": ""})
    assert app.test_client().get("/sg/sub/v1/sg1_test?endpoint=ipv6").status_code == 409


@pytest.mark.parametrize("ipv6", [HOST6, ""])
def test_endpoint_selector_has_only_standard_and_ipv6(ipv6):
    from pathlib import Path
    from jinja2 import Environment, FileSystemLoader

    root = Path(__file__).resolve().parents[1]
    env = Environment(loader=FileSystemLoader(root / "app/web/templates"))
    html = env.get_template("_sg_subscription_endpoint.html").render(
        sg_subscription_endpoint_addresses=lambda: {"ipv4": HOST4, "ipv6": ipv6},
    )
    assert html.count("<option ") == 2
    assert 'value="domain"' in html
    assert 'value="ipv4"' not in html
    assert ('value="ipv6" disabled' in html) == (not ipv6)


def test_existing_ipv4_subscription_links_remain_valid(app):
    response = app.test_client().get("/sg/sub/v1/sg1_test?format=json&endpoint=ipv4")
    assert response.status_code == 200
    assert response.headers["X-SG-Subscription-Endpoint"] == "ipv4"
    assert response.get_json()["summary"]["profiles_ready"] == 8

@pytest.mark.parametrize("scheme", ["naive+https", "naive+quic"])
def test_naive_ipv6_keeps_credentials_port_fragment_and_query(scheme):
    original = f"{scheme}://user:p%40ss@vpn.example:8447?extra-headers=X-Test%3Aone%20two#label%20A"
    changed = naive_ipv6_uri(original, HOST6)
    assert changed == (
        f"{scheme}://user:p%40ss@[{HOST6}]:8447?extra-headers=X-Test%3Aone%20two&sni=vpn.example#label%20A"
    )


def test_naive_ipv6_preserves_explicit_sni():
    original = "naive+https://u:p@vpn.example:443?sni=cert.example&padding=1#name"
    assert naive_ipv6_uri(original, HOST6) == (
        f"naive+https://u:p@[{HOST6}]:443?sni=cert.example&padding=1#name"
    )


@pytest.mark.parametrize("uri", [
    "naive+https://u:p@1.2.3.4:443",
    "naive+https://u:p@vpn.example:443?sni=1.2.3.4",
    "naive+https://u:p@vpn.example:443?sni=",
    "naive+https://u:p@vpn.example:443?sni=good.example&sni=bad.example",
    "naive+https://u:p@vpn.example:443?sni=bad%20name",
])
def test_naive_ipv6_invalid_tls_name_fails_closed(uri):
    with pytest.raises(ValueError):
        naive_ipv6_uri(uri, HOST6)


def test_invalid_naive_does_not_remove_other_ipv6_profiles():
    original = document()
    naive = next(p for p in original["devices"][0]["profiles"] if p["id"] == "naiveproxy")
    naive["uri"] = "naive+https://u:p@1.2.3.4:443"
    result = with_endpoint(original, "ipv6", HOST6)
    assert result["summary"]["profiles_ready"] == 8
    assert result["endpoint"]["omitted"] == 1
    omitted = next(p for p in result["devices"][0]["profiles"] if p["id"] == "naiveproxy")
    assert not omitted["ready"] and omitted["endpoint_unavailable"] and "uri" not in omitted
