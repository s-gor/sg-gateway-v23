from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
TEMPLATE = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")


def test_run32e_ordinary_windows_are_one_size_on_both_pages() -> None:
    assert "grid-template-columns:190px 190px minmax(430px,1fr) 190px;" in CSS
    assert "grid-template-columns:190px minmax(430px,1fr) 190px 190px;" in CSS
    assert "grid-template-columns:170px 170px minmax(390px,1fr) 170px;" in CSS
    assert "grid-template-columns:170px minmax(390px,1fr) 170px 170px;" in CSS


def test_run32e_protocol_windows_share_exact_shell_geometry() -> None:
    assert ".cs-client-story-channels.cs-ten-channel-shell.cs-grid12-selector," in CSS
    assert ".cs-story-channels.cs-ten-channel-shell{" in CSS
    assert "grid-template-rows:auto minmax(0,1fr);" in CSS
    assert "gap:8px;" in CSS
    assert "padding:16px!important" in CSS


def test_run32e_gateway_a_uses_same_two_by_five_protocol_matrix_as_gateway_b() -> None:
    assert "{% set grid_left = ['reality_tcp','xhttp_reality','awg31','mieru','xhttp_tls'] %}" in TEMPLATE
    assert "{% set grid_right = ['hysteria2','anytls','tuic','naiveproxy','sgnet'] %}" in TEMPLATE
    assert "column_index * 5 + loop.index0" in TEMPLATE
    assert "column_index * 6 + loop.index0" not in TEMPLATE
    assert "grid-template-rows:repeat(5,minmax(0,1fr));" in CSS


def test_run32e_protocol_header_exists_inside_both_protocol_windows() -> None:
    assert TEMPLATE.count("КАНАЛЫ CASCADE ·") >= 2
    assert '<div class="cnv1-card-kicker">КАНАЛЫ CASCADE · 10 ПРОФИЛЕЙ</div>' in TEMPLATE
