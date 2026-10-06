from pathlib import Path

from app.main import create_app


ROOT = Path(__file__).resolve().parents[1]


def test_2304_uses_only_clean_panel_tree():
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert 'template_folder="web24/templates"' in main
    assert 'static_folder="web24/static"' in main
    assert 'template_folder="web/templates"' not in main
    assert 'static_folder="web/static"' not in main


def test_2304_clean_panel_has_complete_page_set():
    names = {
        "base.html", "login.html", "system.html", "connections.html",
        "clients.html", "client_detail.html", "outbounds.html", "routing.html",
        "cascade.html", "security.html", "maintenance.html", "help.html",
        "recovery.html", "operation_job.html", "_sg_subscription_dual.html",
    }
    actual = {p.name for p in (ROOT / "app/web24/templates").glob("*.html")}
    assert names <= actual


def test_2304_cascade_controller_is_clean_and_positional():
    js = (ROOT / "app/web24/static/app.js").read_text(encoding="utf-8")
    assert "localStorage" not in js
    assert "SG-CASCADE-" not in js
    assert "[0,1,2,3]" in js
    assert "channels_order" in js
    assert "data-channel" in js


def test_2304_login_and_primary_pages_render(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SG_GATEWAY_ADMIN_PASSWORD", "secret")
    app = create_app()
    client = app.test_client()
    response = client.post("/login", data={"password": "secret"})
    assert response.status_code in {302, 303}

    for path in ["/", "/system", "/connections", "/clients", "/outbounds",
                 "/routing", "/cascade", "/security", "/maintenance", "/help"]:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
        body = response.get_data(as_text=True)
        assert "web/templates" not in body


def test_2304_release_identity():
    assert (ROOT / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0-023.04"
    install = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'VERSION="0.1.0-023.04"' in install
    assert "02303" not in install
