from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "app/web/static/sg-ui-connections-v22-08.css").read_text(encoding="utf-8")
INSTALLER = (ROOT / "deploy/sgnet-compact-cards-run11.sh").read_text(encoding="utf-8")

def test_run11_keeps_three_equal_columns_and_existing_controls():
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in CSS
    for selector in (
        ".cnv1-compact-protocol-grid > .cnv1-compact-protocol-card",
        ".cnv1-compact-protocol-grid .cnv1-compact-protocol-head",
        ".cnv1-compact-protocol-grid .cnv1-compact-protocol-icon",
        ".cnv1-compact-protocol-grid .cnv1-compact-protocol-endpoint",
        ".cnv1-compact-protocol-controls input[name=\"dns\"]",
        ".naiveproxy-endpoint-row .button",
        ".sgnet-endpoint-row .button",
    ):
        assert selector in CSS
    assert "min-height: 148px" in CSS
    assert "width: 38px" in CSS
    assert "min-height: 40px" in CSS
    assert "@media (max-width: 900px)" in CSS

def test_run11_is_css_only_and_rolls_back_without_restart():
    assert "sg-ui-connections-v22-08.css" in INSTALLER
    assert "previous CSS restored" in INSTALLER
    assert "RUN10 three-card layout missing" in INSTALLER
    assert "sgnet-cards-stage" in INSTALLER
    assert "systemctl restart" not in INSTALLER
    assert "nginx -t" not in INSTALLER.lower()
    assert "systemctl reload" not in INSTALLER.lower()
    assert "css only" in INSTALLER.lower()
