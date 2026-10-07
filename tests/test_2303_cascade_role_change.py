from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_role_change_is_always_available_in_cascade_header():
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")

    header = template.split("</header>", 1)[0]
    assert "Изменить роль" in header
    assert "{% if not cascade.configured %}" not in header
    assert "Смена роли удалит текущую настройку Cascade. Продолжить?" in header

    exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)[1]
    assert exit_part.count("Изменить роль") == 0


def test_configured_gateway_a_is_removed_before_role_reset():
    source = (ROOT / "app/main.py").read_text(encoding="utf-8")

    route = source.split('@app.post("/cascade/role/clear")', 1)[1]
    route = route.split('@app.post("/cascade/mode")', 1)[0]

    assert 'cascade_state = cascade_overview()' in route
    assert 'if cascade_state.get("configured"):' in route
    assert "remove_cascade()" in route
    assert "clear_cascade_role()" in route
    assert route.index("remove_cascade()") < route.index("clear_cascade_role()")
