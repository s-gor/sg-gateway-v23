from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Exact Git blob ids for the protected RUN33 Cascade baseline.
# RUN33 intentionally removed retired Reality channels while preserving the
# accepted Cascade layout and current active transport set.
FROZEN = {
    "app/main.py": "d36536ed57775ccd3ff65ab7ca95d049dd68a078",
    "app/cascade/__init__.py": "a3d7ff487628322d0ef18d61f327892b6c692129",
    "app/cascade/adapters.py": "101f009039b2641b4575ae5b39acf07b8607e54b",
    "app/cascade/awg_ingress.py": "c43466ffe29d5a275e1efc12735c16aa6d3ea4c7",
    "app/cascade/awg_test_helper.py": "ca65c3cc958a533de97dbafb913958a2dbf697dd",
    "app/cascade/bundle.py": "ab9c0eb86a1435165482f1821be700e0218a3d71",
    "app/cascade/channel_test.py": "509dbdf5b79177099744cbe98f23880714b1c625",
    "app/cascade/peer_heartbeat.py": "8868768d2a53391ad7ada18576fad2fdb959b91d",
    "app/cascade/peer_state.py": "2848f4cef378bb68fd8f13b6039443051bbfd652",
    "app/cascade/runtime.py": "9f06ae622a95dc609d543d38431496de20042500",
    "app/cascade/runtime_helper.py": "c641d189dd8619436fe5013b887417338a54c427",
    "app/cascade/sidecar.py": "337d70578e4c980127ec2814f8d73297b4a55670",
    "app/routing/runtime.py": "12e02562982bcbb6ddadb5098362f15e7b215308",
    "app/web/templates/cascade.html": "ef201fc9f24f42dd9696f050d2c5040e95a74174",
    "app/web/static/sg-cascade-v23-02.js": "26001d22d14e97a7a55c7ff3ff56bb5fdcbd4918",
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
        "RUN33 cleanup modified frozen Cascade files: "
        f"{mismatches}"
    )
