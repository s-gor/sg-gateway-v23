from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAIVE = ROOT / "app/web/templates/_naiveproxy_panel.html"
CONNECTIONS = ROOT / "app/web/templates/connections.html"
CSS = ROOT / "app/web/static/sg-compact-protocol-cards-v1.css"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")



def test_naiveproxy_is_top_runtime_status_card() -> None:
    connections = _read(CONNECTIONS)

    assert "<strong>NaiveProxy</strong>" in connections
    assert "data-naive-top-card" in connections
    assert "data-naive-top-state" in connections
    assert "'/api/naiveproxy/status'" in connections
    assert '{% include "_naiveproxy_panel.html" %}' not in connections
    assert "data-naive-submit" not in connections

def test_hysteria2_has_effective_compact_overrides() -> None:
    css = _read(CSS)
    marker = "/* SG-Gateway 022.07 · compact protocol cards */"

    assert marker in css
    assert '.xps2-parameter-row[data-profile-panel="hysteria2"] .xps2-salamander {' in css
    assert "gap: 8px 10px;" in css
    assert "padding: 9px 11px;" in css
    assert "min-height: 30px;" in css
    assert "min-height: 34px;" in css
    assert ".xps2-naiveproxy-card" in css
    assert ".xps2-naiveproxy-meta" in css
    assert ".xps2-naiveproxy-action" in css


def test_light_client_fingerprint_has_explicit_high_contrast_surface() -> None:
    css = _read(CSS)

    assert 'html[data-theme="light"] body.page-connections .xps2-parameter-row[data-fingerprint-panel]' in css
    assert "border-color: #7f96a5;" in css
    assert "background: #f2f5f7;" in css
    assert "color: #172531;" in css
    assert "color: #455d6b;" in css
