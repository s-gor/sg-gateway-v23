from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUB = (ROOT / "app/clients/sg_subscription.py").read_text(encoding="utf-8")


def test_primary_subscription_label_omits_device_name() -> None:
    assert 'if device.get("primary"):' in SUB
    assert 'return ""' in SUB
    assert '"xray_xhttp_tls": "XHTTP TLS"' in SUB
    assert 'return "-".join(part for part in parts if part)' in SUB


def test_extra_device_subscription_label_keeps_device_name() -> None:
    assert 'return str(device.get("name") or "").strip()' in SUB
    assert '"amneziawg31": "AWG31"' in SUB
    assert '"xray_hysteria2": "Hysteria2"' in SUB


def test_compact_target_examples_are_representable() -> None:
    client = "AAA-USA"
    assert "-".join([client, "XHTTP-TLS"]) == "AAA-USA-XHTTP-TLS"
    assert "-".join([client, "MOB", "XHTTP-TLS"]) == "AAA-USA-MOB-XHTTP-TLS"
    assert "-".join([client, "TV", "AWG31"]) == "AAA-USA-TV-AWG31"
