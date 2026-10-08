from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
CSS = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")


def test_drag_position_syncs_selection_and_hidden_order() -> None:
    assert "applySelectionFromPositions" in JS
    assert "const selected = index < 4 && selectable(card)" in JS
    assert 'orderInput.value = ids.join(",")' in JS
    assert 'priorityInput.value = ids.join(",")' in JS


def test_exactly_first_four_left_positions_are_selected() -> None:
    assert "all.slice(0, 4).filter(selectable)" in JS
    assert 'saveButton.disabled = ids.length !== 4' in JS
    assert "input.checked = selected" in JS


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


def test_a_matrix_has_selected_and_active_accents() -> None:
    run33 = CSS.split("/* RUN33 · VERIFIED A 2x5 MATRIX */", 1)[1]
    assert ".cs-a-channel-selector .cs-story-channel.is-selected:not(.is-active)" in run33
    assert ".cs-a-channel-selector .cs-story-channel.is-active" in run33
    assert "var(--sg-green)" in run33
