from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_clean_panel_does_not_import_legacy_ui_or_cascade():
    panel = ROOT / "app" / "panel24"
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in panel.rglob("*.py")
    )
    assert "app.main" not in text
    assert "app.production" not in text
    assert "app.cascade" not in text
    assert "app.web" not in text


def test_service_starts_clean_panel_directly():
    unit = (ROOT / "deploy" / "systemd" / "sg-gateway.service").read_text(encoding="utf-8")
    assert "app.panel24.app:app" in unit
    assert "app.production:app" not in unit


def test_run_strips_legacy_frontend():
    build = (ROOT / "build-run.sh").read_text(encoding="utf-8")
    assert 'rm -rf "$STAGE/app/web/templates" "$STAGE/app/web/static"' in build


def test_clean_panel_pages_exist():
    app = (ROOT / "app" / "panel24" / "app.py").read_text(encoding="utf-8")
    for page in ("system","connections","clients","outbounds","routing","cascade","security","maintenance","help"):
        assert f'("{page}",' in app
