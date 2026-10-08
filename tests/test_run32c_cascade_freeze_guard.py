from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUN32C_FROZEN = {
    'app/cascade/runtime.py': 'a2c0587a83a4b579de587a2d2e34ec1e33b7410f15930e44ea4c7e91f8cec2d1',
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_run32c_cascade_surface_is_frozen() -> None:
    mismatches = {}
    for rel, expected in RUN32C_FROZEN.items():
        path = ROOT / rel
        actual = _sha256(path) if path.is_file() else "<missing>"
        if actual != expected:
            mismatches[rel] = {"expected": expected, "actual": actual}
    assert not mismatches, f"RUN32C Cascade surface drifted: {mismatches}"


def test_run32c_keeps_vless_reality_contract() -> None:
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    bundle = (ROOT / "app/cascade/bundle.py").read_text(encoding="utf-8")
    runtime = (ROOT / "app/cascade/runtime.py").read_text(encoding="utf-8")
    for channel_id in ("reality_tcp", "xhttp_reality"):
        assert channel_id in template
        assert channel_id in bundle
        assert channel_id in runtime


def test_run32g_uses_shared_cascade_visual_component() -> None:
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    css = (ROOT / "app/web/static/sg-ui-cascade-v23-02.css").read_text(encoding="utf-8")
    js = (ROOT / "app/web/static/sg-cascade-v23-02.js").read_text(encoding="utf-8")
    assert template.count("cs-shared-row") >= 2
    assert template.count("cs-shared-channels") >= 2
    assert "data-cascade-grid-slot" not in template
    assert "SG-CASCADE-GRID12-RUN22" not in css
    assert "SG-CASCADE-GRID12-RUN22" not in js
