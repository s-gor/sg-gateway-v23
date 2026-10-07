from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "app/web/static/sg-awg-dual-v1.css"


def test_retired_xray_identity_layout_is_absent() -> None:
    css = CSS_PATH.read_text(encoding="utf-8")

    assert 'data-profile-panel="reality_tcp"' not in css
    assert 'data-profile-panel="xhttp_reality"' not in css
    assert 'textarea[name="public_key"]' not in css


def test_xray_fingerprint_is_a_compact_responsive_row() -> None:
    css = CSS_PATH.read_text(encoding="utf-8")

    assert ".xps2-parameter-row[data-fingerprint-panel]" in css
    assert "display: flex !important" in css
    assert "flex: 0 1 420px" in css
    assert ".xps2-parameter-row[data-fingerprint-panel] .xps2-parameter-title" in css
    assert "flex-direction: column" in css


def test_xray_apply_actions_use_the_same_compact_inset() -> None:
    css = CSS_PATH.read_text(encoding="utf-8")

    assert ".page-connections .xps2-actions" in css
    assert "margin: 0 18px" in css
    assert "padding: 14px 16px" in css
