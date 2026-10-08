from __future__ import annotations

from pathlib import Path

from app.cascade import bundle, runtime


def test_run33_template_uses_shared_two_by_five_matrix():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    client_part = template.split("{% elif cascade_role == 'exit' %}", 1)[0]

    assert "data-cascade-grid-form" in client_part
    assert "cs-a-channel-selector" in client_part
    assert "cs-ten-channel-grid" in client_part
    assert "data-cascade-grid-slot" not in client_part
    assert "cs-grid12-card" not in client_part
    assert "cs-grid12-selector" not in client_part
    assert "Первые 4 позиции слева" in client_part
    assert ">Сохранить</button>" in client_part
    assert ">Обновить B</button>" in client_part
    assert '<input type="hidden" name="mode" value="priority">' in client_part


def test_run33_drag_matrix_persists_layout_and_selects_first_four():
    js = Path("app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
    grid = js.split("/* RUN33 · Gateway A 2x5 drag matrix", 1)[1]

    assert 'const storageKey = "sg-cascade-a-2x5-order:" + location.host' in grid
    assert "const selected = index < 4 && selectable(card)" in grid
    assert "all.slice(0, 4).filter(selectable)" in grid
    assert 'localStorage.setItem(storageKey' in grid
    assert 'localStorage.getItem(storageKey)' in grid
    assert "dragstart" in grid
    assert "dragover" in grid
    assert "drop" in grid
    assert "grid.insertBefore(dragged" in grid
    assert "applySelectionFromPositions()" in grid


def test_run33_css_is_two_columns_of_five_full_cards():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    grid = css.split("/* RUN33 · VERIFIED A 2x5 MATRIX */", 1)[1]

    assert "grid-template-columns:repeat(2,minmax(0,1fr))!important" in grid
    assert "grid-template-rows:repeat(5,minmax(0,1fr))!important" in grid
    assert "grid-auto-flow:column!important" in grid
    assert ".cs-a-channel-selector .cs-story-channel" in grid
    assert "cursor:grab!important" in grid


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
