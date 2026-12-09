"""FIX2 source identity. The archived installer was independently matched to
20ab267a4dd66db061eb1deb12f07fcfe866a7aa by PEP 552 source hashes.
The release must retain every Routing module, not just its UI.
GeoFiles alone is intentionally updated to the reviewed embedded Hybrid 01
implementation (commit 621befca4c0a76c22190f17a679436fe21e23c3b).
The other identity guards remain mandatory.
"""
import hashlib
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
ROUTING_FIX2 = {
    "app/routing/__init__.py": "6ec8a0feb5d76c6debcce2e2457fd743cd2a2579",
    "app/routing/geofiles.py": "78ef460bda1b6db9b318e495cecceed605e0af99",
    "app/routing/geofiles_helper.py": "f7b046a03e489ff0cf2f3d6f434fb407265bd93c",
    "app/routing/runtime.py": "12e02562982bcbb6ddadb5098362f15e7b215308",
    "app/routing/templates.py": "d671102c9af687fe17cdd045a92533d612fc2122",
    "app/routing/templates_helper.py": "f44f2204afd6c79d266608787358dbf91687e223",
    "app/routing/warp.py": "3542247b62ef5a4f70ed3372dc01dc84b808a4ad",
    "app/routing/warp_helper.py": "463205778a4949c86084b63abeb4289639f5a4f6",
}

@pytest.mark.parametrize("rel,expected", ROUTING_FIX2.items())
def test_routing_module_unchanged_from_fix2(rel, expected):
    data = (ROOT / rel).read_bytes()
    assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == expected
