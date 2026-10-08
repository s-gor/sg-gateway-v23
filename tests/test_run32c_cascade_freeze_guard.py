from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUN32C_FROZEN = {
    'app/cascade/runtime.py': '37a716327c19c8bdd77b75fcf62d2b1d62de47d9',
    'app/web/templates/cascade.html': '3146b8bf8244c37ae7dca1b39d874367ce3a7038',
    'app/web/static/sg-cascade-v23-02.js': '3e350df1bbaefa7cbd40bfb173e926ccbdafde81',
    'app/web/static/sg-ui-cascade-v23-02.css': '4ce46ff6841a707ccc5329142a5d1e94c9bf6b5b'
}


def _git_blob_sha1(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def test_run32c_cascade_surface_is_frozen() -> None:
    mismatches = {}
    for rel, expected in RUN32C_FROZEN.items():
        path = ROOT / rel
        actual = _git_blob_sha1(path) if path.is_file() else "<missing>"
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
