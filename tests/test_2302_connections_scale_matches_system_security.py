from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "web" / "static"
TEMPLATES = ROOT / "app" / "web" / "templates"


def test_connections_uses_explicit_shared_page_hooks():
    source = (TEMPLATES / "connections.html").read_text(encoding="utf-8")
    assert 'data-sg-ui-page="connections"' in source
    assert 'sg-ui-connections-head' in source
    assert 'data-sg-section="connections-head"' in source


def test_connections_uses_framed_outer_contract():
    css = (STATIC / "sg-ui-connections-v22-08.css").read_text(encoding="utf-8")
    for declaration in (
        "box-sizing: border-box;",
        "display: grid;",
        "padding: 0 18px 18px;",
        "border: 1px solid var(--sgpf-line-strong);",
        "border-radius: 16px;",
        "background: var(--sgpf-page-bg);",
        "box-shadow: var(--sgpf-shadow);",
        "min-height: 128px;",
        "margin: 0 -18px;",
        "padding: 12px 18px;",
        "border-bottom: 1px solid var(--sgpf-line-strong);",
    ):
        assert declaration in css


def test_connections_mobile_header_uses_framed_inset():
    css = (STATIC / "sg-ui-connections-v22-08.css").read_text(encoding="utf-8")
    assert "@media (max-width: 760px)" in css
    assert "padding: 0 10px 10px;" in css
    assert "margin-right: -10px;" in css
    assert "margin-left: -10px;" in css
    assert "padding: 12px 10px;" in css
    assert ".sg-ui-connections-head .sg-ui-actions {" in css
    assert "width: 100%;" in css

