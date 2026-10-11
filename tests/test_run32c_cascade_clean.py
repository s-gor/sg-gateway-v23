from __future__ import annotations

from pathlib import Path

import app.cascade.runtime as runtime

ROOT = Path(__file__).resolve().parents[1]


def _state(*, selected, ready, mode="priority", priority=None, manual=""):
    channels = {
        channel_id: {"id": channel_id, "ready": channel_id in set(ready)}
        for channel_id in runtime.CHANNEL_IDS
    }
    return {
        "enabled": True,
        "channels": channels,
        "selected_channels": list(selected),
        "priority": list(priority or selected),
        "mode": mode,
        "manual_channel": manual,
    }


def test_priority_never_falls_back_to_unselected_ready_channel() -> None:
    state = _state(
        selected=["reality_tcp", "xhttp_reality", "awg31", "mieru"],
        ready=["anytls"],
    )
    assert runtime._choose_active_channel(state) == ""


def test_priority_uses_first_ready_selected_channel_only() -> None:
    state = _state(
        selected=["reality_tcp", "xhttp_reality", "awg31", "mieru"],
        ready=["anytls", "xhttp_reality", "mieru"],
        priority=["reality_tcp", "mieru", "xhttp_reality", "awg31"],
    )
    assert runtime._choose_active_channel(state) == "mieru"


def test_manual_never_falls_back_when_manual_channel_not_ready() -> None:
    state = _state(
        selected=["reality_tcp", "xhttp_reality", "awg31", "mieru"],
        ready=["xhttp_reality"],
        mode="manual",
        manual="reality_tcp",
    )
    assert runtime._choose_active_channel(state) == ""


def test_multi_channel_enabled_ignores_unselected_ready_channels() -> None:
    state = _state(
        selected=["reality_tcp", "xhttp_reality", "awg31", "mieru"],
        ready=["anytls"],
    )
    assert runtime._multi_channel_enabled(state) is False


def test_cascade_ui_has_no_misleading_tls_readiness_row_or_numeric_ranks() -> None:
    html = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    js = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
    css = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "TLS-каналы" not in html
    assert "tls_state" not in html
    assert "data-cascade-grid-rank" not in html
    assert "data-cascade-grid-rank" not in js
    assert "cs-grid12-rank" not in css
    assert "'%02d' | format(loop.index)" not in html
    assert "'%02d' | format(channel.rank)" not in html


def test_cascade_protocol_geometry_is_uniform() -> None:
    css = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    run33 = css.split("/* RUN33 · VERIFIED A 2x5 MATRIX */", 1)[1]
    assert "grid-template-columns:repeat(2,minmax(0,1fr))!important" in run33
    assert "grid-template-rows:repeat(5,minmax(0,1fr))!important" in run33
    assert "grid-auto-flow:column!important" in run33


def test_update_restore_includes_cascade_service_before_stage9() -> None:
    install = (ROOT / "install.sh").read_text(encoding="utf-8")
    first = install.split("restore_update_runtime_services() {", 1)[1].split("stage9_verify_nginx() {", 1)[0]
    assert "sg-gateway-cascade.service" in first
    assert 'service_was_active_before_update "$service"' in first
    assert 'systemctl_with_retry restart "$service"' in first
