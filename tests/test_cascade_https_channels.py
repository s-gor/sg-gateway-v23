from types import SimpleNamespace

from app.cascade import bundle


def test_https_does_not_expand_four_selected_gateway_b_channels(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "SG_GATEWAY_CASCADE_SERVICE_SELECTION_PATH",
        str(tmp_path / "cascade-service-channels.json"),
    )
    monkeypatch.setattr(bundle, "_https_ready", lambda: False)
    assert [item[0] for item in bundle._active_channel_specs()] == [
        "reality_tcp", "xhttp_reality", "awg31", "mieru"
    ]

    monkeypatch.setattr(bundle, "_https_ready", lambda: True)
    assert [item[0] for item in bundle._active_channel_specs()] == [
        "reality_tcp", "xhttp_reality", "awg31", "mieru"
    ]

    bundle.set_service_channels(["xhttp_tls", "hysteria2", "anytls", "tuic"])
    assert [item[0] for item in bundle._active_channel_specs()] == [
        "xhttp_tls", "hysteria2", "anytls", "tuic"
    ]
    assert bundle._service_access().split(",") == [
        "xray_xhttp_tls", "xray_hysteria2", "anytls", "tuic"
    ]


def test_existing_cascade_service_access_tracks_selected_four(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "SG_GATEWAY_CASCADE_SERVICE_SELECTION_PATH",
        str(tmp_path / "cascade-service-channels.json"),
    )
    bundle.set_service_channels(["anytls", "tuic", "naiveproxy", "xhttp_tls"])
    client = SimpleNamespace(id=77, name=bundle.SERVICE_CLIENT_NAME)
    calls = []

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
            "anytls,tuic,naiveproxy,xray_xhttp_tls",
        )
    ]
