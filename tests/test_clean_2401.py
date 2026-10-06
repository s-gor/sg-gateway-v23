from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_no_legacy_paths():
    for rel in ("app/main.py","app/production.py","app/web","app/cascade"):
        assert not (ROOT/rel).exists()

def test_new_entrypoint():
    text=(ROOT/"deploy"/"sg-gateway.service").read_text(encoding="utf-8")
    assert "app.panel.app:app" in text
