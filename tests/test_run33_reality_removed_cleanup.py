from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

ACTIVE_ROOTS = (
    ROOT / "app",
    ROOT / "hostd",
    ROOT / "deploy",
)
ACTIVE_FILES = (
    ROOT / "install.sh",
)

RETIRED_MARKERS = (
    "reality_tcp",
    "xhttp_reality",
    "VLESS Reality TCP",
    "XHTTP Reality",
    "SG_GATEWAY_REALITY_",
    "SG_SEED_REALITY_",
    "SG_SEED_XRAY_PUBLIC_KEY",
    "SG_SEED_XRAY_SHORT_ID",
    "sg-vless-reality-tcp",
    "sg-vless-xhttp-reality",
    "XHTTP_REALITY_INTERNAL_PORT",
    "REALITY_TCP_INTERNAL_PORT",
)

RETIRED_PORT_MARKERS = (
    "10443",  # retired Reality TCP backend; active TUIC uses 10453
    "10444",  # retired XHTTP Reality backend
)

TEXT_SUFFIXES = {".py", ".sh", ".html", ".js", ".css", ".service", ".yml", ".yaml"}


def _active_sources() -> list[Path]:
    files: list[Path] = list(ACTIVE_FILES)
    for root in ACTIVE_ROOTS:
        files.extend(
            path for path in root.rglob("*")
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES
        )
    return files


def test_retired_reality_protocols_are_absent_from_active_runtime() -> None:
    failures: list[str] = []
    for path in _active_sources():
        text = path.read_text(encoding="utf-8", errors="ignore")
        relative = path.relative_to(ROOT)
        for marker in RETIRED_MARKERS:
            if marker in text:
                failures.append(f"{relative}: retired marker {marker!r}")
    assert not failures, "\n".join(failures)


def test_retired_reality_backend_ports_are_absent_from_active_runtime() -> None:
    failures: list[str] = []
    for path in _active_sources():
        text = path.read_text(encoding="utf-8", errors="ignore")
        relative = path.relative_to(ROOT)
        for marker in RETIRED_PORT_MARKERS:
            if marker in text:
                failures.append(f"{relative}: retired backend port {marker}")
    assert not failures, "\n".join(failures)


def test_xhttp_tls_and_hysteria2_remain_active_xray_profiles() -> None:
    profiles = (ROOT / "app/xray/profiles.py").read_text(encoding="utf-8")
    runtime = (ROOT / "hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    subscriptions = (ROOT / "app/clients/sg_subscription.py").read_text(encoding="utf-8")

    assert '"xhttp_tls"' in profiles
    assert '"hysteria2"' in profiles
    assert '"xhttp_tls"' in runtime
    assert '"hysteria2"' in runtime
    assert "xray_xhttp_tls" in subscriptions


def test_xray_readiness_no_longer_depends_on_reality_identity() -> None:
    profiles = (ROOT / "app/xray/profiles.py").read_text(encoding="utf-8")
    assert 'config.get("public_key")' not in profiles
    assert 'config.get("short_id")' not in profiles
    assert "key_ready" not in profiles
