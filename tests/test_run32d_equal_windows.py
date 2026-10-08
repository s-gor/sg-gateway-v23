from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")


def test_gateway_a_matches_gateway_b_desktop_window_geometry() -> None:
    assert "grid-template-columns:190px 190px minmax(430px,1fr) 190px;" in CSS
    assert "grid-template-columns:190px minmax(430px,1fr) 190px 190px;" in CSS
    assert "gap:24px;" in CSS
    assert "padding:24px 20px;" in CSS


def test_gateway_a_matches_gateway_b_compact_window_geometry() -> None:
    assert "grid-template-columns:170px 170px minmax(390px,1fr) 170px;" in CSS
    assert "grid-template-columns:170px minmax(390px,1fr) 170px 170px;" in CSS


def test_gateway_a_channel_window_keeps_same_height_contract_as_b() -> None:
    assert "body.page-cascade .cs-exit-story-flow .cs-story-node," in CSS
    assert "body.page-cascade .cs-client-story-flow .cs-client-story-node," in CSS
    assert "min-height:360px;" in CSS
    assert "height:360px;" in CSS
