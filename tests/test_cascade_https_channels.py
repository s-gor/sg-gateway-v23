from types import SimpleNamespace

from app.cascade import bundle


def test_https_expands_gateway_b_service_from_four_to_nine_channels(monkeypatch):
    monkeypatch.setattr(bundle, "_https_ready", lambda: False)
    assert [item[0] for item in bundle._active_channel_specs()] == [
        "reality_tcp", "xhttp_reality", "awg31", "mieru"
    ]
    assert bundle._service_access().split(",") == [
        "amneziawg31", "xray_reality_tcp", "xray_xhttp_reality", "mihomo"
    ]

    monkeypatch.setattr(bundle, "_https_ready", lambda: True)
    assert [item[0] for item in bundle._active_channel_specs()] == [
        "reality_tcp",
        "xhttp_reality",
        "awg31",
        "mieru",
        "xhttp_tls",
        "hysteria2",
        "anytls",
        "tuic",
        "naiveproxy",
    ]
    assert bundle._service_access().split(",") == [
        "amneziawg31",
        "xray_reality_tcp",
        "xray_xhttp_reality",
        "mihomo",
        "xray_xhttp_tls",
        "xray_hysteria2",
        "anytls",
        "tuic",
        "naiveproxy",
    ]


def test_existing_cascade_service_access_is_upgraded_when_https_becomes_ready(monkeypatch):
    client = SimpleNamespace(id=77, name=bundle.SERVICE_CLIENT_NAME)
    calls = []

    monkeypatch.setattr(bundle, "_https_ready", lambda: True)
    monkeypatch.setattr(bundle, "list_clients", lambda: [client])
    monkeypatch.setattr(
        bundle,
        "update_client",
        lambda client_id, name, expires_at, access: calls.append(
            (client_id, name, expires_at, access)
        ) or True,
    )
    monkeypatch.setattr(bundle, "get_client", lambda client_id: client)

    result = bundle._service_client()

    assert result is client
    assert calls == [
        (
            77,
            bundle.SERVICE_CLIENT_NAME,
            None,
            ",".join(bundle.BASE_SERVICE_ACCESS + bundle.HTTPS_SERVICE_ACCESS),
        )
    ]


def test_existing_cascade_service_access_is_not_downgraded_without_https(monkeypatch):
    client = SimpleNamespace(id=77, name=bundle.SERVICE_CLIENT_NAME)
    calls = []

    monkeypatch.setattr(bundle, "_https_ready", lambda: False)
    monkeypatch.setattr(bundle, "list_clients", lambda: [client])
    monkeypatch.setattr(
        bundle,
        "update_client",
        lambda *args, **kwargs: calls.append((args, kwargs)) or True,
    )

    result = bundle._service_client()

    assert result is client
    assert calls == []
