from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUB = (ROOT / "app/clients/sg_subscription.py").read_text(encoding="utf-8")


def test_combined_subscription_keeps_device_identity_for_every_profile() -> None:
    assert "return str(device.get(\"name\") or \"\").strip()" in SUB
    assert "device_name = str(getattr(device, \"name\", \"\") or \"\").strip()" in SUB
    assert 'display_name = f"{device_name} · {name}" if device_name else name' in SUB
    assert '"name": str(device.name or "").strip(),' in SUB


def test_subscription_labels_include_device_before_profile_name() -> None:
    assert "parts.append(device_name)" in SUB
    assert 'return " · ".join(parts)' in SUB
