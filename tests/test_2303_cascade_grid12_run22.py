from __future__ import annotations

from pathlib import Path

from app.cascade import bundle, runtime


def test_run22_grid12_template_contract():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    client_part = template.split("{% elif cascade_role == 'exit' %}", 1)[0]

    assert "data-cascade-grid-form" in client_part
    assert client_part.count("data-cascade-grid-slot") == 1  # emitted by the 6x2 Jinja loop
    assert "{% set grid_left = ['awg31','reality_tcp','xhttp_reality','mieru',none,none] %}" in client_part
    assert "{% set grid_right = ['anytls','tuic','naiveproxy','xhttp_tls','hysteria2','sgnet'] %}" in client_part
    assert '<span class="cs-grid12-priority-title">Приоритет</span>' not in client_part
    assert ">Сохранить</button>" in client_part
    assert ">Обновить B</button>" in client_part
    assert ">Авто<" not in client_part
    assert ">Вручную<" not in client_part
    assert '<input type="hidden" name="mode" value="priority">' in client_part


def test_run22_grid12_js_supports_free_slot_swaps_and_persistent_layout():
    js = Path("app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
    grid = js.split("/* SG-CASCADE-GRID12-RUN22 */", 1)[1]

    assert 'const defaultSelected = ["awg31", "reality_tcp", "xhttp_reality", "mieru"]' in grid
    assert 'localStorage.setItem(storageKey' in grid
    assert 'localStorage.getItem(storageKey)' in grid
    assert 'slot.querySelector("[data-cascade-grid-card]")' in grid
    assert "dragstart" in grid
    assert "dragover" in grid
    assert "drop" in grid
    assert "draggedFrom.appendChild(target)" in grid
    assert "slot.appendChild(dragged)" in grid


def test_run22_grid12_css_is_two_columns_of_six_slots():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    grid = css.split("/* SG-CASCADE-GRID12-RUN22 */", 1)[1]

    assert "grid-template-columns:1fr 1fr" in grid
    assert "grid-template-rows:repeat(6,42px)" in grid
    assert ".cs-grid12-card.is-selected" in grid
    assert ".cs-grid12-top-actions" in grid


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
