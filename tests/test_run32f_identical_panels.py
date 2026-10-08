from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
JS = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
TEMPLATE = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")


def test_run32f_old_twelve_slot_browser_state_cannot_be_restored() -> None:
    assert 'const storageKey = "sg-cascade-grid10-v2:" + location.host;' in JS
    assert 'layout.length !== slots().length' in JS
    assert 'layout.length !== 12' not in JS


def test_run32f_gateway_a_instruction_no_longer_claims_twelve_positions() -> None:
    assert "Перетаскивайте профили между 12 позициями" not in TEMPLATE
    assert "Перетаскивайте 10 профилей" in TEMPLATE


def test_run32f_a_and_b_protocol_cards_share_the_same_height_contract() -> None:
    assert "body.page-cascade .cs-grid12-card," in CSS
    assert "body.page-cascade .cs-ten-channel-grid .cs-story-channel{" in CSS
    assert "height:100%;" in CSS
    assert "grid-template-rows:repeat(5,minmax(0,1fr));" in CSS


def test_run32f_all_ordinary_windows_share_one_box_model() -> None:
    assert "body.page-cascade .cs-client-story-node,\nbody.page-cascade .cs-story-node{" in CSS
    assert "min-height:360px;" in CSS
    assert "height:360px;" in CSS
    assert "font-size:16px;" in CSS


def test_run32f_both_protocol_shells_share_one_box_model() -> None:
    assert "body.page-cascade .cs-client-story-channels.cs-ten-channel-shell.cs-grid12-selector," in CSS
    assert "body.page-cascade .cs-story-channels.cs-ten-channel-shell{" in CSS
    assert "padding:16px!important;" in CSS
