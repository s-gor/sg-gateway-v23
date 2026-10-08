from __future__ import annotations

from pathlib import Path

from app.cascade import bundle, runtime


def test_run32g_shared_template_contract():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    client_part, exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)

    assert "data-cascade-grid-form" in client_part
    assert "data-cascade-grid-slot" not in client_part
    assert "cs-ten-channel-grid" in client_part
    assert "cs-shared-channels" in client_part
    assert "cs-shared-channels" in exit_part
    assert ">Сохранить</button>" in client_part
    assert ">Обновить B</button>" in client_part
    assert '<input type="hidden" name="mode" value="priority">' in client_part


def test_run32g_shared_js_reorders_cards_directly():
    js = Path("app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
    assert "RUN32G · Gateway A uses the same 2x5 channel matrix as Gateway B." in js
    assert 'const defaultSelected = ["awg31", "reality_tcp", "xhttp_reality", "mieru"]' in js
    assert 'localStorage.setItem(storageKey' in js
    assert 'localStorage.getItem(storageKey)' in js
    assert "dragstart" in js
    assert "dragover" in js
    assert "grid.insertBefore(dragged" in js
    assert "data-cascade-grid-slot" not in js


def test_run32g_shared_css_is_two_by_five_on_both_sides():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    assert "RUN32G · One shared Cascade row component for Gateway A and Gateway B." in css
    assert "grid-template-columns:repeat(2,minmax(0,1fr))" in css
    assert "grid-template-rows:repeat(5,minmax(0,1fr))" in css
    assert ".cs-shared-row-a" in css
    assert ".cs-shared-row-b" in css
    assert "SG-CASCADE-GRID12-RUN22" not in css


def test_run22_default_no_tls_quartet_order():
    expected = ("awg31", "reality_tcp", "xhttp_reality", "mieru")
    assert bundle.DEFAULT_SERVICE_CHANNEL_IDS == expected
    assert runtime.DEFAULT_PRIORITY[:4] == list(expected)


def test_run22_runtime_default_mode_is_priority(tmp_path, monkeypatch):
    state = tmp_path / "cascade.json"
    monkeypatch.setenv("SG_GATEWAY_CASCADE_STATE_PATH", str(state))

    payloads = {
        "reality_tcp": "vless://11111111-2222-3333-4444-555555555555@gw.example:443?type=tcp&security=reality&flow=xtls-rprx-vision&sni=www.bing.com&fp=chrome&pbk=pk&sid=abcd",
        "xhttp_reality": "vless://11111111-2222-3333-4444-555555555555@gw.example:443?type=xhttp&security=reality&sni=www.bing.com&fp=chrome&pbk=pk&sid=abcd&path=%2Fsg&mode=stream-one&encryption=mlkem768x25519plus.native.0rtt",
        "awg31": "awg31://import/v1/test-payload",
        "mieru": "mierus://user:pass@gw.example?profile=default&port=443&protocol=TCP",
    }
    document = {
        "format": bundle.BUNDLE_FORMAT,
        "channels": [
            {
                "id": channel_id,
                "title": title,
                "kind": kind,
                "engine": engine,
                "payload": payloads[channel_id],
            }
            for channel_id, title, kind, engine in bundle.BASE_CHANNEL_SPECS
        ],
    }

    result = runtime.import_bundle(document)
    assert result["mode"] == "priority"
    assert result["selected_channels"] == ["awg31", "reality_tcp", "xhttp_reality", "mieru"]
    assert result["priority"] == ["awg31", "reality_tcp", "xhttp_reality", "mieru"]
