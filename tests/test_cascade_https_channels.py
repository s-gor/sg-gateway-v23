from types import SimpleNamespace

from app.cascade import bundle


def test_https_expands_gateway_b_available_channels_but_not_gateway_a_selection(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "SG_GATEWAY_CASCADE_SERVICE_SELECTION_PATH",
        str(tmp_path / "cascade-service-channels.json"),
    )
    monkeypatch.setattr(bundle, "_https_ready", lambda: False)
    assert [item[0] for item in bundle._active_channel_specs()] == [
        "reality_tcp", "xhttp_reality", "awg31", "mieru"
    ]

    monkeypatch.setattr(bundle, "_https_ready", lambda: True)
    active_specs = bundle.BASE_CHANNEL_SPECS + bundle.HTTPS_CHANNEL_SPECS
    assert [item[0] for item in bundle._active_channel_specs()] == [
        item[0] for item in active_specs
    ]

    bundle.set_service_channels(["xhttp_tls", "hysteria2", "anytls", "tuic"])
    assert [item[0] for item in bundle._active_channel_specs()] == [
        item[0] for item in active_specs
    ]
    assert bundle._service_access().split(",") == [
        bundle.ACCESS_TOKEN_BY_CHANNEL_ID[item[0]] for item in active_specs
    ]


def test_existing_cascade_service_access_tracks_gateway_b_capability_not_selected_four(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "SG_GATEWAY_CASCADE_SERVICE_SELECTION_PATH",
        str(tmp_path / "cascade-service-channels.json"),
    )
    monkeypatch.setattr(bundle, "_https_ready", lambda: True)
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
    active_specs = bundle.BASE_CHANNEL_SPECS + bundle.HTTPS_CHANNEL_SPECS
    expected_access = ",".join(
        bundle.ACCESS_TOKEN_BY_CHANNEL_ID[item[0]] for item in active_specs
    )
    assert calls == [(77, bundle.SERVICE_CLIENT_NAME, None, expected_access)]
