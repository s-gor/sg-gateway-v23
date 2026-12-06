from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
JS = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
CSS = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")


def test_run32_keeps_vless_reality_channels() -> None:
    assert "reality_tcp" in HTML
    assert "xhttp_reality" in HTML
    assert "VLESS" in MAIN


def test_run32_live_poll_is_lightweight_json_not_full_page() -> None:
    assert '@app.get("/cascade/live-state")' in MAIN
    assert 'LIVE_URL = "/cascade/live-state"' in JS
    optimized = JS.split("/* SG_GATEWAY_RUN32_OPTIMIZED:BEGIN */", 1)[1]
    assert "_cascade_live" not in optimized
    assert "new URL(window.location.href)" not in optimized
    assert 'headers: {"Accept": "application/json"}' in optimized


def test_run32_ajax_has_structured_success_and_error_responses() -> None:
    assert '== "SG-Cascade-Ajax"' in MAIN
    assert 'return jsonify({"ok": False, "error": message}), 409' in MAIN
    assert '"state": _cascade_live_payload(result)' in MAIN
    assert '"X-Requested-With": "SG-Cascade-Ajax"' in JS
    assert "if (!response.ok || !payload?.ok)" in JS


def test_run32_does_not_silently_replace_user_selection_during_polling() -> None:
    optimized = JS.split("/* SG_GATEWAY_RUN32_OPTIMIZED:BEGIN */", 1)[1]
    assert "input.checked =" not in optimized
    assert "Preserve the user's four current choices" in optimized


def test_run32_has_request_timeout_and_busy_guards() -> None:
    optimized = JS.split("/* SG_GATEWAY_RUN32_OPTIMIZED:BEGIN */", 1)[1]
    assert "new AbortController()" in optimized
    assert "timeoutMs = 8000" in optimized
    assert "window.setTimeout(() => controller.abort(), timeoutMs)" in optimized
    assert "}, 600000);" in optimized
    assert "if (submitBusy) return;" in optimized
    assert "if (liveBusy || submitBusy || document.hidden" in optimized
    assert "if (!submitBusy && epoch === mutationEpoch)" in optimized
    assert "form.inert = true" in optimized and "form.inert = false" in optimized
    assert "Сервер не подтвердил операцию вовремя" in optimized


def test_run32_active_only_visual_contract() -> None:
    assert "Первые 4 позиции слева" in HTML
    assert "Авто / Приоритет / Вручную на Gateway B не используются." in HTML
    run33 = CSS.split("/* RUN33 · VERIFIED A 2x5 MATRIX */", 1)[1]
    assert ".cs-a-channel-selector .cs-story-channel.is-selected:not(.is-active)" in run33
    assert ".cs-a-channel-selector .cs-story-channel.is-active" in run33
    assert ".cs-grid12-ajax-status.is-error" in CSS
