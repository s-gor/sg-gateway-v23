from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_legacy_paths():
    for rel in ("app/main.py", "app/production.py", "app/web", "app/cascade"):
        assert not (ROOT / rel).exists(), rel


def test_new_entrypoint():
    text = (ROOT / "deploy" / "sg-gateway.service").read_text(encoding="utf-8")
    assert "app.panel.app:app" in text


def test_every_navigation_page_has_own_template():
    template_dir = ROOT / "app" / "panel" / "templates"
    expected = {
        "system.html",
        "connections.html",
        "clients.html",
        "outbounds.html",
        "routing.html",
        "cascade.html",
        "security.html",
        "maintenance.html",
        "help.html",
    }
    actual = {p.name for p in template_dir.glob("*.html")}
    assert expected <= actual
    assert "placeholder.html" not in actual


def test_old_frontend_markers_absent():
    roots = (ROOT / "app", ROOT / "deploy")
    text = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for base in roots
        for p in base.rglob("*")
        if p.is_file() and p.suffix in {".py", ".html", ".css", ".js", ".service"}
    )
    for forbidden in (
        "from app.web",
        "import app.web",
        "from app.production",
        "import app.production",
        "from app.main ",
        "import app.main",
        "from app.cascade.runtime",
        "from app.cascade.bundle",
        "sg-ui-cascade-v23-02",
    ):
        assert forbidden not in text
