from pathlib import Path

from app.panel.app import create_app


ROOT = Path(__file__).resolve().parents[1]
WEB24 = ROOT / "app" / "web24"


def _login(client):
    from app.config import load_config
    from werkzeug.security import generate_password_hash

    app = client.application
    # Test app may have no configured hash in local CI; use the same session flag as auth guard.
    with client.session_transaction() as session:
        session["sg_admin"] = True


def test_web24_is_isolated_from_legacy_backend():
    assert (WEB24 / "templates" / "base.html").is_file()
    assert (WEB24 / "templates" / "clients.html").is_file()
    assert (WEB24 / "static" / "web24-bridge.css").is_file()

    forbidden = (
        "from app.clients.",
        "import app.clients.",
        "from app.cascade.",
        "import app.cascade.",
        "app.web.",
        "hostd.",
    )
    for path in WEB24.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".html", ".css", ".js"}:
            text = path.read_text(encoding="utf-8")
            for marker in forbidden:
                assert marker not in text, f"{marker!r} leaked into {path}"


def test_clients_uses_web24_template_and_assets():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()
    _login(client)

    response = client.get("/clients")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "SG-GATEWAY / CLIENTS" in html
    assert "/web24-static/sg-clients-visual-v2.css" in html
    assert "Новая архитектура" in html

    asset = client.get("/web24-static/sg-panel-shell-v1.css")
    assert asset.status_code == 200
    assert "SG-Gateway UI STEP 1" in asset.get_data(as_text=True)
