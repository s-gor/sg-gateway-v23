from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "web" / "static"
TEMPLATES = ROOT / "app" / "web" / "templates"


def test_connections_uses_explicit_shared_page_hooks():
    source = (TEMPLATES / "connections.html").read_text(encoding="utf-8")
    assert 'data-sg-ui-page="connections"' in source
    assert 'sg-ui-connections-head' in source
    assert 'data-sg-section="connections-head"' in source


def test_connections_uses_the_same_shared_frame_as_outbounds():
    shared = (STATIC / "sg-page-frame-routing-v1.css").read_text(encoding="utf-8")

    assert ":is(.secv2-page, .cnv1-page, .ob49-page, .mtv2-page, .hlpv1-page)" in shared
    assert ":is(.ts2-page-heading, .cnv1-heading, .ob49-heading, .mtv2-heading, .hlpv1-heading)" in shared
    assert ":is(.cv2-heading-actions-actions, .ts2-heading-actions, .cnv1-heading-actions, .ob49-heading-actions, .mtv2-heading-actions, .hlpv1-heading-actions)" in shared

    for declaration in (
        "border: 1px solid var(--sgpf-line-strong) !important;",
        "border-radius: 16px !important;",
        "background: var(--sgpf-page-bg) !important;",
        "min-height: 78px !important;",
        "padding: 12px 18px !important;",
        "border-bottom: 1px solid var(--sgpf-line-strong) !important;",
        "padding: 0 18px 18px !important;",
        "margin: 0 -18px !important;",
    ):
        assert declaration in shared


def test_connections_mobile_header_uses_the_shared_mobile_frame():
    shared = (STATIC / "sg-page-frame-routing-v1.css").read_text(encoding="utf-8")
    assert "@media (max-width: 760px)" in shared
    assert "gap: 10px !important;" in shared
    assert "padding: 0 10px 10px !important;" in shared
    assert "margin-right: -10px !important;" in shared
    assert "margin-left: -10px !important;" in shared
