from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from app.xray.sg_panel_vless import reality_tcp_link, xhttp_reality_link


ROOT = Path(__file__).resolve().parents[1]


def test_reality_tcp_preserves_vision_and_explicit_fingerprint() -> None:
    link = reality_tcp_link(
        uuid="00000000-0000-0000-0000-000000000001",
        host="vpn.example.org", port=443, title="TCP",
        fingerprint="hellochrome_155", server_name="www.example.org",
        public_key="public-key", short_id="abcd",
    )
    query = parse_qs(urlsplit(link).query)
    assert query["flow"] == ["xtls-rprx-vision"]
    assert query["fp"] == ["hellochrome_155"]
    assert query["type"] == ["tcp"]


def test_xhttp_reality_never_inherits_tcp_vision() -> None:
    link = xhttp_reality_link(
        uuid="00000000-0000-0000-0000-000000000001",
        host="vpn.example.org", port=443, title="XHTTP",
        fingerprint="hellochrome_155", server_name="www.example.org",
        public_key="public-key", short_id="abcd", path="/x",
        encryption="mlkem768x25519plus.native.0rtt.example",
        xmux={"maxConcurrency": 8, "maxConnections": 0},
    )
    query = parse_qs(urlsplit(link).query)
    assert "flow" not in query
    assert query["fp"] == ["hellochrome_155"]
    assert query["type"] == ["xhttp"]
    assert query["security"] == ["reality"]
    assert "xmux" in query["extra"][0]


def test_xhttp_tls_export_has_no_vision() -> None:
    source = (ROOT / "app/clients/exports.py").read_text(encoding="utf-8")
    start = source.index('elif profile_id == "xhttp_tls":', source.index("def build_xray_profile_link("))
    end = source.index('elif profile_id == "hysteria2":', start)
    assert '"flow": REALITY_TCP_FLOW' not in source[start:end]


def test_xhttp_legacy_link_rewriter_removes_vision() -> None:
    source = (ROOT / "app/clients/exports.py").read_text(encoding="utf-8")
    section = source.split("def _rewrite_xhttp_link(", 1)[1].split("def build_xray_profile_link(", 1)[0]
    assert 'key in {"extra", "flow"}' in section


def test_server_inbound_assignment_separates_tcp_and_xhttp() -> None:
    source = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    start = source.index('            elif profile_id == "reality_tcp":')
    end = source.index('    sniffing = {', start)
    section = source[start:end]
    assert '"flow": REALITY_TCP_FLOW' in section
    assert 'elif profile_id in {"reality_tcp", "xhttp_reality", "xhttp_tls"}' not in section
    assert 'grouped[profile_id].append({"id": user_id, "email": email})' in section
