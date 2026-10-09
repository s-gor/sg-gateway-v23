from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_mihomo_is_settings_only_below_top_protocol_overview():
    panel = (ROOT / "app/web/templates/_mihomo_panel.html").read_text(encoding="utf-8")
    connections = (ROOT / "app/web/templates/connections.html").read_text(encoding="utf-8")
    assert "mhv2-compact-meta" not in panel
    assert "MIHOMO_SETTINGS_POPOVER_ONLY_V1" in panel
    for key in ("mieru", "anytls", "tuic"):
        assert f'data-protocol-panel="{key}"' in panel
        assert f'data-protocol-settings="{key}"' in connections

def test_three_mihomo_listeners_share_desktop_row():
    css = (ROOT / "app/web/static/sg-preview28-final.css").read_text(encoding="utf-8")
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in css
    assert "grid-column: 1 / -1;" in css
    assert "Mieru spans the row" not in css


def test_engine_pair_stretches_without_forced_hundred_percent_height():
    css = (ROOT / "app/web/static/sg-preview28-final.css").read_text(encoding="utf-8")
    assert ".cnv1-engine-pair { align-items: stretch; }" in css
    assert "height: auto; align-self: stretch;" in css
    assert "height: 100%; align-self: stretch;" not in css


def test_preview28_css_is_loaded_after_luxury_jade():
    base = (ROOT / "app/web/templates/base.html").read_text(encoding="utf-8")
    assert base.index("sg-preview28-final.css") > base.index("sg-luxury-jade-depth-v2.css")
