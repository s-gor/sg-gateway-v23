from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUN32C_FROZEN = {
    'app/cascade/runtime.py': 'a2c0587a83a4b579de587a2d2e34ec1e33b7410f15930e44ea4c7e91f8cec2d1',
    'app/web/templates/cascade.html': '57d8f89025e3f6518df8127ac3905f2b7c8f5de8287a1021154a7a494de20baf',
    'app/web/static/sg-cascade-v23-02.js': '2de8fb3af7566ad284b817c847ad5e7f257f4ff6ddc907a2a0e4b3673eec5ba8',
    'app/web/static/sg-ui-cascade-v23-02.css': '299c86fe1a72dec8a7a365a37e063e7471b5ff946b4ab487367dca17ed9dbc2a'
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
