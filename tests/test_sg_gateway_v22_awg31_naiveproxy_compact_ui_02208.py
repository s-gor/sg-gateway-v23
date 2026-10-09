from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "app/web/templates/connections.html").read_text(encoding="utf-8")
AWG31 = (ROOT / "app/web/templates/_awg31_panel.html").read_text(encoding="utf-8")
NAIVE = (ROOT / "app/web/templates/_naiveproxy_panel.html").read_text(encoding="utf-8")
CSS = (ROOT / "app/web/static/sg-ui-connections-v22-08.css").read_text(encoding="utf-8")



def test_awg31_and_naiveproxy_are_top_protocol_cards() -> None:
    assert "<strong>AmneziaWG 3.1</strong>" in TEMPLATE
    assert "<strong>NaiveProxy</strong>" in TEMPLATE
    assert '{% include "_awg31_panel.html" %}' not in TEMPLATE
    assert '{% include "_naiveproxy_panel.html" %}' not in TEMPLATE
    assert "data-naive-top-card" in TEMPLATE


def test_awg31_top_card_has_no_dns_or_manual_service_controls() -> None:
    assert "<strong>AmneziaWG 3.1</strong>" in TEMPLATE
    assert "update_awg_dns" not in TEMPLATE
    assert 'name="dns"' not in TEMPLATE
    assert "/connections/amneziawg31/service/" not in TEMPLATE


def test_naiveproxy_top_card_is_status_only() -> None:
    assert "<strong>NaiveProxy</strong>" in TEMPLATE
    assert "data-naive-top-card" in TEMPLATE
    assert "data-naive-top-state" in TEMPLATE
    assert "'/api/naiveproxy/status'" in TEMPLATE
    assert "data-naive-submit" not in TEMPLATE


def test_top_protocol_overview_is_compact_and_noise_free() -> None:
    for name in ("AmneziaWG 3.1", "NaiveProxy", "Mieru", "AnyTLS", "TUIC v5"):
        assert f"<strong>{name}</strong>" in TEMPLATE
    assert "TOP_PROTOCOL_GRID_2X5_V4" in TEMPLATE
    assert "grid-template-columns: repeat(5, minmax(0, 1fr))" in TEMPLATE
    assert "HTTPS proxy · TLS · порт" not in TEMPLATE


def test_naiveproxy_has_no_manual_apply_action() -> None:
    assert "data-naive-top-card" in TEMPLATE
    assert "data-naive-submit" not in TEMPLATE
    assert "NaiveProxy sync" not in TEMPLATE

def test_naiveproxy_helper_labels_are_removed() -> None:
    assert "HTTPS-домен" not in NAIVE
    assert "HTTPS настроен" not in NAIVE


def test_compact_protocol_badges_are_unified_and_endpoint_has_no_separators() -> None:
    assert "body.page-connections .mhv2-listener-icon," in CSS
    assert "body.page-connections .cnv1-compact-protocol-icon" in CSS
    assert "width: 40px;" in CSS
    assert "height: 40px;" in CSS
    assert "font-size: 11px;" in CSS
    endpoint = CSS.split("body.page-connections .cnv1-compact-protocol-endpoint {", 1)[1].split("}", 1)[0]
    assert "border: 0;" in endpoint
    assert "border-top" not in endpoint
    assert "border-bottom" not in endpoint
