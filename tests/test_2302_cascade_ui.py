from __future__ import annotations

from pathlib import Path


def test_cascade_is_a_first_class_menu_section():
    base = Path("app/web/templates/base.html").read_text(encoding="utf-8")
    assert "url_for('cascade')" in base
    assert "<strong>Cascade</strong>" in base
    assert "SG-Gateway → SG-Gateway" in base
    assert base.index("url_for('outbounds')") < base.index("url_for('cascade')") < base.index('href="/routing"')



def test_cascade_page_uses_sg_ui_shell_and_real_state():
    source = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    assert '{% extends "base.html" %}' in source
    assert "SG-Gateway · Cascade" in source
    assert "SG-GATEWAY / CASCADE" in source
    assert "<h1>Cascade</h1>" in source
    assert "data-cascade-role" in source
    assert "Выберите роль этого SG-Gateway в каскаде" in source
    assert "Gateway A · сервер клиентов" in source
    assert "Gateway B · выходной сервер" in source
    assert "GATEWAY A · ВЫБОР КАНАЛОВ" in source
    assert "ВХОДЯЩИЕ СОЕДИНЕНИЯ CASCADE" in source
    assert "cascade.channels" in source
    assert "cascade_server.channels" in source
    assert "cascade_test_all" in source
    assert "cascade_bundle_export" in source
    assert "cascade_import" in source
    assert "cascade_mode" in source
    assert "cascade_enable" in source
    assert "cascade_disable" in source
    assert "cascade_role" in source
    assert "cascade_role_clear" in source
    assert "confirm(" not in source
    assert "alert(" not in source
    assert "prompt(" not in source


def test_cascade_page_does_not_echo_saved_secrets():
    source = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    assert "channel.payload" not in source
    assert "cascade.outbound" not in source
    assert "publicKey" not in source
    assert "shortId" not in source
    assert "password" not in source.lower()



def test_cascade_routes_are_present():
    source = Path("app/main.py").read_text(encoding="utf-8")
    for route in (
        '@app.get("/cascade")',
        '@app.get("/cascade/bundle")',
        '@app.post("/cascade/import")',
        '@app.post("/cascade/test-all")',
        '@app.post("/cascade/mode")',
        '@app.post("/cascade/enable")',
        '@app.post("/cascade/disable")',
        '@app.post("/cascade/remove")',
        '@app.post("/cascade/role")',
        '@app.post("/cascade/role/clear")',
    ):
        assert route in source
    assert 'active_page="cascade"' in source
    assert "set_cascade_role(" in source
    assert "clear_cascade_role()" in source


def test_routing_exposes_verified_cascade_actions():
    source = Path("app/web/templates/routing.html").read_text(encoding="utf-8")
    backend = Path("app/routing/templates.py").read_text(encoding="utf-8")
    assert "Каскад · IPv4" in source
    assert "Каскад · IPv6" in source
    assert "caps.get('cascade4')" in source
    assert "caps.get('cascade6')" in source
    assert '"cascade4"' in backend
    assert '"cascade6"' in backend
    assert "custom_cascade4_domains" in backend
    assert "custom_cascade6_domains" in backend
    assert "blocked_cascade" in source
    assert "all_cascade" in source
    assert '"blocked_cascade"' in backend
    assert '"all_cascade"' in backend



def test_cascade_dashboard_has_four_real_channel_slots():
    source = Path("app/cascade/bundle.py").read_text(encoding="utf-8")
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    for channel_id in ("reality_tcp", "xhttp_reality", "awg31", "mieru"):
        assert f'("{channel_id}",' in source
    assert "for channel in cascade.channels" in template
    assert "for channel in cascade_server.channels" in template
    assert "Проверить все каналы" in template
    assert "Порядок каналов" in template
    assert "Создать / скачать config" in template
    assert "КАНАЛЫ CASCADE · {{ cascade_server.ready_count }}/10" in template
    assert "cascade.ready_count < 1" in template
    assert "GATEWAY A · ВЫБОР КАНАЛОВ" in template
    assert "ВХОДЯЩИЕ СОЕДИНЕНИЯ CASCADE" in template
    assert "Название выходного сервера" not in template
    assert "data-config-preview" in template
    assert "Config не выбран" in template


def test_cascade_uses_four_real_channels_and_visual_priority():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    js = Path("app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")

    assert "cs-select10-grid" in template
    assert "cs-channel-grid-secondary" not in template
    assert "Порядок каналов" in template
    assert "data-cascade-priority-list" in template
    assert "data-cascade-priority-input" in template
    assert "data-priority-move" in template
    assert "sg-cascade-v23-02.js" in template
    assert "dragstart" in js
    assert "dragend" in js
    assert "data-priority-channel" in js
    assert "cs-priority-item-reserved" not in template
    assert "SG-Net" in template
    assert "10 ПРОФИЛЕЙ" in template
    assert "cs-ten-channel-grid" in template



def test_cascade_channel_summary_replaces_large_state_panel():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    assert "cs-channel-summary" in template
    assert "Выбрано {{ cascade.selected_channels|length }}/4" in template
    assert "Готово · {{ cascade_server.ready_count }}/10" in template
    assert '<div class="cnv1-card-kicker">СОСТОЯНИЕ</div>' not in template



def test_cascade_roles_have_distinct_user_interfaces():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    runtime = Path("app/cascade/runtime.py").read_text(encoding="utf-8")

    assert "{% if not cascade_role %}" in template
    assert "{% elif cascade_role == 'client' %}" in template
    assert "{% elif cascade_role == 'exit' %}" in template
    assert "Этот блок относится только к Gateway A." in template
    assert "Авто / Приоритет / Вручную на Gateway B не используются." in template
    assert "Gateway B принимает трафик от Gateway A" in template
    assert 'data-cascade-role="{{ cascade_role }}"' in template
    assert "cs-role-grid" in css
    assert "data-cascade-role=\"client\"" in css
    assert "data-cascade-role=\"exit\"" in css
    assert 'VALID_ROLES = {"client", "exit"}' in runtime
    assert "def set_role(role: str) -> dict:" in runtime
    assert "def clear_role() -> dict:" in runtime


def test_cascade_reuses_native_connections_visual_components():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    for asset in (
        "sg-ui-connections-components-v22-08.css",
        "sg-xray-profiles-v2.css",
        "sg-ui-connections-v22-08.css",
    ):
        assert asset in template

    for klass in (
        "cnv1-heading",
        "cnv1-heading-actions",
        "cnv1-engine-card",
        "cnv1-engine-head",
        "cnv1-engine-title",
        "cnv1-engine-status",
        "cnv1-endpoint-card",
        "cnv1-endpoint-main",
        "cnv1-port-chip",
        "xps2-panel",
        "xps2-top-actions",
        "xps2-selection",
        "xps2-section-head",
        "xps2-choice-grid",
        "xps2-choice",
        "xps2-choice-topline",
        "xps2-choice-status",
        "xps2-parameters",
        "cnv1-compact-protocol-grid",
        "cnv1-compact-protocol-card",
    ):
        assert klass in template

    assert "cs-primary" not in template
    assert "cs-secondary" not in template
    assert "cs-board" not in template
    assert "cs-setup-grid" not in template
    assert "The page intentionally mirrors Connections" in css


def test_cascade_channel_card_markup_matches_connections_profile_cards():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    start = template.index('<article class="xps2-choice cs-channel')
    sample = template[start:start + 1600]
    assert "xps2-choice-topline" in sample
    assert "<strong>{{ channel.title }}</strong>" in sample
    assert "<p>" in sample
    assert "xps2-choice-status" in sample
    assert "cs-channel-head" not in sample
    assert "cs-channel-icon" not in sample



def test_gateway_a_channels_are_before_mode_controls():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    channels = template.index("GATEWAY A · ВЫБОР КАНАЛОВ")
    mode = template.index('id="cascade-mode"')
    assert channels < mode



def test_gateway_a_setup_channels_mode_order():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    setup = template.index("Импортировать Gateway B")
    channels = template.index("GATEWAY A · ВЫБОР КАНАЛОВ")
    mode = template.index('id="cascade-mode"')
    assert setup < channels < mode


def test_manual_channel_picker_lives_inside_manual_mode_card():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "cs-mode-manual" in template
    assert "cs-manual-picker" in template
    assert 'select name="manual_channel"' in template
    assert "xps2-parameter-row is-visible" not in template
    assert 'cs-mode-manual:has(input[value="manual"]:checked) .cs-manual-picker' in css
    assert 'appearance:none!important' in css
    assert 'min-width:12px!important' in css
    assert 'min-height:12px!important' in css
    assert 'cs-mode-choice:has(input[name="mode"]:checked)' not in css
    assert "margin-top:12px" in css
    assert "row-gap:6px" in css
    assert "min-height:56px" in css
    assert "min-width:36px" in css


def test_cascade_action_buttons_share_one_visual_contract_and_version_is_2303():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    version = Path("VERSION").read_text(encoding="utf-8").strip()

    for label in (
        "Проверить все каналы",
        "Отключить каскад",
        "Включить каскад",
        "Создать / скачать config",
        "Применить config",
        "Выбрать config",
        "Сохранить режим",
    ):
        assert label in template
    assert template.count("cs-cascade-action") >= 7
    assert "body.page-cascade .cs-cascade-action" in css
    assert "width:220px" in css
    assert "min-width:220px" in css
    assert "max-width:220px" in css
    assert "min-height:42px" in css
    assert "height:42px" in css
    assert "font-size:13px!important" in css
    assert "font-weight:600!important" in css
    assert version == "0.1.0-023.03"


def test_cascade_file_and_import_buttons_have_identical_typography_and_order():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    file_pos = template.index("Выбрать config")
    import_pos = template.index("Применить config")
    assert file_pos < import_pos
    assert "font-family:inherit!important" in css
    assert "font-size:13px!important" in css
    assert "font-style:normal!important" in css
    assert "font-weight:600!important" in css
    assert "line-height:1!important" in css
    assert "letter-spacing:0!important" in css
    assert "text-transform:none!important" in css


def test_all_textual_cascade_actions_share_exact_size_and_font():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert '<a class="button cs-cascade-action" href="{{ url_for(\'routing\') }}">Открыть Routing</a>' in template
    assert "width:220px" in css
    assert "height:42px" in css
    assert "font-size:13px!important" in css
    assert "font-weight:600!important" in css
    assert "border-radius:9px" in css


def test_saved_cascade_mode_uses_only_green_selector_dot():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "Активен" not in template
    assert "Сохранённый режим:" not in template
    assert "cs-mode-saved-dot" not in template
    assert 'cs-mode-choice:has(input[name="mode"]:checked)' not in css
    assert 'border-color:var(--sg-green)!important' in css
    assert 'background:var(--sg-green)!important' in css
    assert 'box-shadow:none!important' in css


def test_manual_picker_does_not_resize_mode_card_when_selected():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "position:absolute" in css
    assert "bottom:10px" in css
    assert "visibility:hidden" in css
    assert "opacity:0" in css
    assert "visibility:visible" in css
    assert "pointer-events:auto" in css


def test_selected_mode_highlights_only_radio_not_status_pill():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert 'background:var(--sg-green)!important' in css
    assert 'body.page-cascade .cs-mode-choice .xps2-choice-status.active' in css
    assert 'background:var(--sg-panel-deep)!important' in css
    assert 'color:var(--sg-muted)!important' in css


def test_cascade_mode_cards_have_their_own_header_spacing_only():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "body.page-cascade .cs-mode-form" in css
    assert "margin-top:0" in css
    assert "body.page-cascade .cs-mode-grid" in css
    assert "margin-top:17px" in css
    channel_block = css[css.index("body.page-cascade .cs-channel-rows"):css.index("body.page-cascade .cs-channel-grid")]
    assert "margin-top" not in channel_block


def test_cascade_mode_cards_are_compact_again():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "gap:8px" in css
    assert "margin-top:12px" in css
    assert "padding:10px 14px" in css
    assert "margin:8px 0 10px" in css
    assert "width:12px!important" in css
    assert "height:12px!important" in css


def test_cascade_remove_action_is_confirmed_and_preserves_client_scope():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    source = Path("app/main.py").read_text(encoding="utf-8")
    runtime = Path("app/cascade/runtime.py").read_text(encoding="utf-8")

    assert "Удалить каскад" in template
    assert "Обычные клиенты не изменятся" in template
    assert "data-sg-confirm-title=\"Удалить Каскад\"" in template
    assert "url_for('cascade_remove')" in template
    assert '@app.post("/cascade/remove")' in source
    assert "remove as remove_cascade" in source
    assert "def remove() -> dict:" in runtime
    assert "path.unlink()" in runtime


def test_gateway_b_uses_compact_traffic_soc_instead_of_protocol_cards():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "ВХОДЯЩИЕ СОЕДИНЕНИЯ CASCADE" in template
    assert "Gateway B принимает трафик от Gateway A" in template
    assert "cs-exit-story-flow" in template
    assert "cs-story-channels" in template
    assert "cs-story-gateway-a" in template
    assert "cs-story-gateway-b" in template
    assert "cs-soc-facts" not in template
    assert "cs-soc-reserve" not in template
    assert "Live-соединения и скорость добавим после подключения runtime-счётчиков." not in template
    assert "body.page-cascade .cs-exit-story-flow" in css
    assert "body.page-cascade .cs-story-channel" in css
    assert "body.page-cascade .cs-soc-facts" in css


def test_gateway_a_owns_four_selectable_protocol_slots_and_gateway_b_mirrors_them():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    source = Path("app/main.py").read_text(encoding="utf-8")
    client_part, exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)

    assert "GATEWAY A · ВЫБОР КАНАЛОВ" in client_part
    assert "Выберите 4 канала из 10" in client_part
    assert "cascade_catalog" in client_part
    assert "cascade.available_channels" in client_part
    assert 'name="channels"' in client_part
    assert 'name="channels_order"' in client_part
    assert "Сохранить 4 канала" in client_part
    assert "Gateway B ничего не выбирает" in exit_part
    assert "Сохранить 4 канала" not in exit_part
    assert "ВЫБОР GATEWAY A" in exit_part
    assert "@app.post(\"/cascade/service-channels\")" in source
    assert "set_cascade_selected_channels" in source
    assert 'request.form.get("channels_order", "")' in source
    assert 'request.form.getlist("channels")' in source


def test_gateway_b_story_has_distinct_a_b_internet_and_no_reserve_wall():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "cs-exit-story-flow" in template
    assert "cs-story-client" not in template
    assert "cs-story-gateway-a" in template
    assert "cs-story-gateway-b" in template
    assert "cs-story-art-a" in template
    assert "cs-story-art-b" in template
    assert "cs-story-internet" in template
    assert "cs-story-globe" in template
    assert "planned_cascade_channels" not in template
    assert "reserve_slot = namespace" not in template
    assert "body.page-cascade .cs-story-art-a svg" in css
    assert "body.page-cascade .cs-story-art-b svg" in css


def test_gateway_a_has_no_legacy_duplicate_channel_block():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    assert "extra_channels" not in template
    assert "Канал будет подключён к Cascade позже." not in template
    assert "05 · SG" not in template
    assert "РЕЗЕРВ · SG" not in template
    assert "reserve_slot = namespace" not in template


def test_gateway_a_setup_has_visual_cascade_dashboard():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    for token in (
        "cs-client-setup-dashboard",
        "cs-setup-visual",
        "Импортировать Gateway B",
        "Готовность Gateway A",
        "cs-client-story-flow",
        "cs-client-device",
        "cs-client-gateway-a",
        "cs-client-story-channels",
        "cs-client-gateway-b",
        "cs-readiness-ring",
        "cs-readiness-shell-a",
        "cs-health-list",
        "TLS-каналы",
    ):
        assert token in template

    for token in (
        "body.page-cascade .cs-setup-dashboard",
        "body.page-cascade .cs-setup-visual",
        "body.page-cascade .cs-client-story-flow",
        "body.page-cascade .cs-client-story-channel",
        "body.page-cascade .cs-readiness-ring",
        "conic-gradient",
        "body.page-cascade .cs-health-list",
    ):
        assert token in css

    assert "12.4" not in template
    assert "8.1" not in template
    assert "Мбит/с" not in template


def test_2303_gateway_b_compact_readiness_dashboard_contract():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert 'cs-server-setup-dashboard' in template
    assert 'cs-readiness-shell-b' in template
    assert 'Готовность Gateway B' in template
    assert 'Служебный доступ' in template
    assert 'TLS-каналы' in template
    assert 'Выход в Internet' in template
    assert 'class="cs-exit-mini-route"' not in template
    assert 'Gateway A' in template
    assert 'Internet' in template
    assert '.cs-server-setup-dashboard' in css
    assert '.cs-exit-overview' in css
    assert '.cs-exit-mini-route' in css


def test_2303_gateway_b_visual_cleanup_removes_duplicate_dashboard_noise():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "cs-soc-facts" not in template
    assert "cs-exit-mini-route" not in template
    assert "conn · —" not in template
    assert "Выход в Internet" in template
    assert "Служебный доступ" in template
    assert "TLS-каналы" in template
    assert "grid-template-areas:\"num title state\"" in css


def test_gateway_a_selector_is_single_four_of_ten_flow():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    js = Path("app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
    assert "Исходящие каналы Cascade" not in template
    assert "data-cascade-select-form" in template
    assert "data-cascade-select-count" in template
    assert "data-cascade-select-input" in template
    assert "data-cascade-selection-order" in template
    assert "selectionOrder" in js
    assert 'checked.length >= 4' in js
    assert 'submit.disabled = checked.length !== 4' in js


def test_gateway_a_priority_contains_only_imported_four_channels():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    assert "for channel_id in cascade.priority" in template
    assert "cs-priority-item-reserved" not in template
    assert "SG-Net" in template
    assert "10 ПРОФИЛЕЙ" in template


def test_gateway_b_clean_rack_story_matches_real_panel_contract():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "cs-network-backdrop" not in template
    assert "cs-world-map" not in template
    assert "cs-clean-waves" in template
    assert "cs-clean-wave-green" in template
    assert "cs-clean-wave-blue" in template
    assert "cs-rack-svg" in template
    assert "cs-rack-shell" in template
    assert "cs-rack-bay" in template
    assert "cs-rack-led" in template
    assert "cs-story-client" not in template
    assert "cs-story-gateway-a" in template
    assert "cs-story-gateway-b" in template
    assert "cs-story-internet" in template
    assert "cs-story-globe" in template
    assert "входной сервер" in template
    assert "выходной сервер" in template
    assert "выход для трафика" in template
    assert "grid-template-columns:190px minmax(430px,1fr) 210px 170px" in css
    assert "height:360px" in css
    assert "body.page-cascade .cs-clean-waves" in css
    assert "body.page-cascade .cs-rack-svg" in css


def test_gateway_b_internet_globe_keeps_soft_glow():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    assert "restore restrained Internet globe glow" in css
    assert "0 0 24px color-mix(in srgb,#55a8d8 22%,transparent)" in css
    assert "drop-shadow(0 0 5px color-mix(in srgb,#55a8d8 46%,transparent))" in css


def test_gateway_a_client_server_story_matches_gateway_b_visual_language():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "cs-setup-route" not in template
    assert "cs-client-waves" in template
    assert "cs-client-wave-green" in template
    assert "cs-client-wave-blue" in template
    assert "cs-client-device" in template
    assert "cs-client-gateway-a" in template
    assert "cs-client-gateway-b" in template
    assert "cs-rack-svg" in template
    assert "cs-client-story-channels" in template
    assert "is-active" in template
    assert "АКТИВНЫЙ" in template
    assert "Gateway A · сервер клиентов" in template
    assert "выходной сервер" in template
    assert "grid-template-columns:minmax(170px,.78fr) minmax(215px,1fr) minmax(470px,2.15fr) minmax(220px,1fr)" in css
    assert "height:340px" in css
    assert "body.page-cascade .cs-client-wave-green" in css
    assert "body.page-cascade .cs-client-story-channel.is-active" in css


def test_gateway_b_setup_matches_gateway_a_a13_polish():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)[1]
    assert "cs-a11-setup-note" in exit_part
    assert "Подготовить Gateway B" in exit_part
    assert "cs-a9-plain-head" in exit_part
    assert "cs-b-work-module" in exit_part
    assert "cs-b-export-preview" in exit_part
    assert "Config не создан" in exit_part
    assert "Config готов" in exit_part
    assert "cs-a9-readiness-head" in exit_part
    assert "Готовность Gateway B" in exit_part
    assert "TLS-каналы" in exit_part
    assert "НАСТРОЙКА GATEWAY B" not in exit_part
    assert "Этот сервер — выход в интернет" not in exit_part
    assert "body.page-cascade .cs-readiness-shell.cs-readiness-shell-b" in css
    assert "body.page-cascade .cs-b-work-module" in css
    assert "body.page-cascade .cs-b-export-meta" in css


def test_gateway_b_a14_work_module_is_compact_and_full_width():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)[1]

    assert "cs-b-work-module" in exit_part
    assert "cs-b-export-button" in exit_part
    assert "cs-config-action-column cs-b-export-action" not in exit_part
    assert "body.page-cascade .cs-b-work-module" in css
    assert "width:100%!important" in css
    assert "min-height:258px" in css
    assert "gap:22px" in css


def test_gateway_a_a15_removes_ip_family_controls_and_uses_full_width_actions():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    source = Path("app/main.py").read_text(encoding="utf-8")

    client_part = template.split("{% elif cascade_role == 'exit' %}", 1)[0]
    assert "cs-a-work-module" in client_part
    assert "cs-a-twin-actions" in client_part
    assert "cs-a-twin-button" in client_part
    assert 'type="checkbox" name="ipv4_ready"' not in client_part
    assert 'type="checkbox" name="ipv6_ready"' not in client_part
    assert '<input type="hidden" name="ipv4_ready" value="1">' in client_part
    import_start = source.index("def cascade_import():")
    import_route = source[import_start:source.index('@app.post("/cascade/test-all")', import_start)]
    assert 'ipv4_ready=bool(request.form.get("ipv4_ready"))' in import_route
    assert 'ipv6_ready=bool(request.form.get("ipv6_ready"))' in import_route
    assert "body.page-cascade .cs-a-work-module" in css
    assert "body.page-cascade .cs-a-twin-actions" in css
    assert "width:100%!important" in css


def test_gateway_a_b_a16_setup_modules_are_visual_twins():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    js = Path("app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")

    client_part, exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)
    assert "cs-a-work-module" in client_part
    assert "cs-b-work-module" in exit_part
    assert "cs-a-import-meta" in client_part
    assert "cs-b-export-meta" in exit_part
    assert "<span>Каналы</span>" in client_part
    assert "<span>Выход</span>" in client_part
    assert "0/4 готовы" in client_part
    assert "cs-a-twin-actions" in client_part
    assert "cs-a-twin-button" in client_part
    assert "cs-b-export-button" in exit_part
    assert "cs-config-preview-hidden-value" in client_part
    assert "meta.hidden = false" not in js
    assert "/4 готовы" in js
    assert "body.page-cascade .cs-a-work-module," in css
    assert "body.page-cascade .cs-a-import-meta," in css
    assert "body.page-cascade .cs-readiness-shell.cs-readiness-shell-a," in css


def test_gateway_a_b_a17_exact_mirrored_setup_geometry():
    template = Path("app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    client_part, exit_part = template.split("{% elif cascade_role == 'exit' %}", 1)

    assert 'cs-a-work-module cs-b-work-module' in client_part
    assert 'cs-config-preview cs-b-export-preview' in client_part
    assert 'cs-a-import-meta cs-b-export-meta' in client_part
    assert 'cs-a-twin-actions' in client_part
    assert client_part.count('cs-a-twin-button') >= 2
    assert 'cs-b-work-module' in exit_part
    assert 'cs-b-export-preview' in exit_part
    assert 'cs-b-export-meta' in exit_part
    assert '23.03 A17 - exact mirrored setup geometry' in css
    assert 'grid-template-columns:1fr 1fr' in css
    assert 'height:258px' in css


def test_gateway_a_b_a18_setup_cards_do_not_clip_actions():
    css = Path("app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")

    assert "23.03 A18 - let mirrored setup cards stretch instead of clipping actions" in css
    assert "height:auto!important" in css
    assert "min-height:0!important" in css
    assert "align-self:stretch" in css
