from flask import Flask

from app.panel24 import create_panel24_blueprint


def test_panel24_blueprint_renders_all_primary_screens():
    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(create_panel24_blueprint())

    expected = (
        "system",
        "connections",
        "clients",
        "outbounds",
        "routing",
        "cascade",
        "security",
        "maintenance",
        "help",
    )

    with app.test_client() as client:
        root = client.get("/panel24-preview")
        assert root.status_code == 200
        assert b"23.04 NEW PANEL" in root.data

        for page in expected:
            response = client.get(f"/panel24-preview/{page}")
            assert response.status_code == 200


def test_panel24_skeleton_has_no_legacy_frontend_dependencies():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app" / "panel24"
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in root.rglob("*")
        if path.is_file()
    )

    assert "app.web" not in text
    assert "web/templates" not in text
    assert "web/static" not in text
    assert "|tojson" not in text
    assert "localStorage" not in text
