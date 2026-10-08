from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUN33_FROZEN = {
    'app/cascade/runtime.py': 'a2c0587a83a4b579de587a2d2e34ec1e33b7410f15930e44ea4c7e91f8cec2d1',
    'app/web/templates/cascade.html': 'e1062135c6169240fda93e7692cc51c2b1ed0ffb069cc2df60ca1882df5499e4',
    'app/web/static/sg-cascade-v23-02.js': 'ca46c8e08e715d215d8ece1628ce4fcf1d7496db70aeaf653cc6e56d598ec310',
    'app/web/static/sg-ui-cascade-v23-02.css': '75e1a5c49e5e38ac9458899159cd428126928660c5278b73190ceba7dd5ea75b'
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_run33_cascade_surface_is_frozen() -> None:
    mismatches = {}
    for rel, expected in RUN33_FROZEN.items():
        path = ROOT / rel
        actual = _sha256(path) if path.is_file() else "<missing>"
        if actual != expected:
            mismatches[rel] = {"expected": expected, "actual": actual}
    assert not mismatches, f"RUN33 Cascade surface drifted: {mismatches}"


def test_run32c_keeps_vless_reality_contract() -> None:
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    bundle = (ROOT / "app/cascade/bundle.py").read_text(encoding="utf-8")
    runtime = (ROOT / "app/cascade/runtime.py").read_text(encoding="utf-8")
    for channel_id in ("reality_tcp", "xhttp_reality"):
        assert channel_id in template
        assert channel_id in bundle
        assert channel_id in runtime
