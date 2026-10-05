from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Exact Git blob ids for the protected Cascade baseline.
# Backend/runtime remain on the RUN22 baseline; the three web UI files include
# the intentional RUN31 selection/partial-refresh visual changes.
FROZEN = {
    "app/main.py": "f6a09c382c92a28e7cc2a6085d5448e78b0a6ffd",
    "app/cascade/__init__.py": "a3d7ff487628322d0ef18d61f327892b6c692129",
    "app/cascade/adapters.py": "dc0dc7358e2f7e02021b6c430493541370c9b612",
    "app/cascade/awg_ingress.py": "c43466ffe29d5a275e1efc12735c16aa6d3ea4c7",
    "app/cascade/awg_test_helper.py": "ca65c3cc958a533de97dbafb913958a2dbf697dd",
    "app/cascade/bundle.py": "852500e0fab6d508705ca284d19bb9b39b7e13ab",
    "app/cascade/channel_test.py": "f640142c902291ba9a07880b6e774ae863f85b87",
    "app/cascade/peer_heartbeat.py": "8868768d2a53391ad7ada18576fad2fdb959b91d",
    "app/cascade/peer_state.py": "6a4251e57ec03c7d49921e5a82d90e43af220a39",
    "app/cascade/runtime.py": "a197fff56dbd77686e13deb2a98030bc050ec44b",
    "app/cascade/runtime_helper.py": "c641d189dd8619436fe5013b887417338a54c427",
    "app/cascade/sidecar.py": "ddbe3ab24db3f73b7b91c9de188703242609e685",
    "app/routing/runtime.py": "12e02562982bcbb6ddadb5098362f15e7b215308",
    "app/web/templates/cascade.html": "2549e39af3716e939d5a83a9b7d74e9196f5bf3d",
    "app/web/static/sg-cascade-v23-02.js": "0e3e1f3ed313506c5c7552650d96371a84a5e430",
    "app/web/static/sg-ui-cascade-v23-02.css": "67381cb6bad4cab3e4d04e82811937415ac1103c",
}


def _git_blob_sha1(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def test_run25_restore_work_cannot_modify_frozen_cascade():
    mismatches = {}
    for rel, expected in FROZEN.items():
        path = ROOT / rel
        actual = _git_blob_sha1(path) if path.is_file() else "<missing>"
        if actual != expected:
            mismatches[rel] = {"expected": expected, "actual": actual}
    assert not mismatches, (
        "RUN25 restore branch modified frozen RUN22 Cascade files: "
        f"{mismatches}"
    )
