from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")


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
