from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# RUN32C intentionally changes the Cascade template/JS/CSS. Keep the RUN32A
# backend integration point frozen here; the new UI/runtime surface is frozen
# in test_run32c_cascade_freeze_guard.py.
RUN32A_FROZEN = {
    "app/main.py": "b4e06a31cc165f63eec5d28d24fd4633da2c1525",
}


def _git_blob_sha1(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def test_run32a_cascade_surface_is_frozen() -> None:
    mismatches = {}
    for rel, expected in RUN32A_FROZEN.items():
        path = ROOT / rel
        actual = _git_blob_sha1(path) if path.is_file() else "<missing>"
        if actual != expected:
            mismatches[rel] = {"expected": expected, "actual": actual}
    assert not mismatches, f"RUN32A Cascade surface drifted: {mismatches}"


def test_run32a_keeps_vless_reality_contract() -> None:
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    bundle = (ROOT / "app/cascade/bundle.py").read_text(encoding="utf-8")
    runtime = (ROOT / "app/cascade/runtime.py").read_text(encoding="utf-8")

    for channel_id in ("reality_tcp", "xhttp_reality"):
        assert channel_id in template
        assert channel_id in bundle
        assert channel_id in runtime
