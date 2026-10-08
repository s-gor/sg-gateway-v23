from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
CSS = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")


def test_checkbox_change_syncs_selection_and_hidden_order() -> None:
    assert 'input.addEventListener("change", () => {' in JS
    assert 'if (lastInput instanceof HTMLInputElement) lastInput.checked = false;' in JS
    assert "sync();" in JS
    assert 'orderInput.value = ids.join(",")' in JS
    assert 'priorityInput.value = ids.join(",")' in JS


def test_exactly_four_channels_remain_selected() -> None:
    assert "Keep the contract at exactly four selected channels." in JS
    assert "input.checked = true;" in JS


def test_priority_caption_is_removed_from_commandbar() -> None:
    assert '<span class="cs-grid12-priority-title">Приоритет</span>' not in HTML


def test_cascade_readiness_refresh_matches_system_partial_refresh_pattern() -> None:
    assert 'data-cascade-readiness-card="a"' in HTML
    assert 'data-cascade-readiness-card="b"' in HTML
    assert HTML.count("data-cascade-readiness-refresh") == 2
    assert 'const CARD_SELECTOR = "[data-cascade-readiness-card]";' in JS
    assert 'const BUTTON_SELECTOR = "[data-cascade-readiness-refresh]";' in JS
    assert 'fetch(url.toString(), {' in JS
    assert '"X-Requested-With": "SG-Cascade-Refresh"' in JS
    assert 'live.innerHTML = fresh.innerHTML;' in JS
    assert 'window.setInterval(() => refreshReadiness(false), 15000);' in JS
    assert "window.location.reload" not in JS


def test_only_active_cascade_channel_gets_connection_style_accent() -> None:
    assert ".cs-ten-channel-grid .cs-story-channel.is-selected" not in CSS
    assert ".cs-ten-channel-grid .cs-story-channel.is-ready{" in CSS
    assert ".cs-ten-channel-grid .cs-story-channel.is-active{" in CSS
    assert ".cs-client-story-channels .cs-story-channel.is-selected:not(.is-active)" in CSS
    assert ".cs-shared-channels .cs-story-channel.is-active{" in CSS
    assert "border-color:var(--sg-blue)" in CSS
