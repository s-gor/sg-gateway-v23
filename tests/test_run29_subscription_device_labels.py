"""Regression: client/device display names must never include protocol labels.

This test extracts the production pure naming functions so no running server,
database or TLS certificate is needed in CI.
"""
import ast
import base64
import json
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
SUB = (ROOT / "app/clients/sg_subscription.py").read_text(encoding="utf-8")
EXPORTS = (ROOT / "app/clients/exports.py").read_text(encoding="utf-8")
MIHOMO = (ROOT / "app/mihomo/service.py").read_text(encoding="utf-8")


def _load_names():
    tree = ast.parse(SUB)
    selected = {
        "_subscription_device_name",
        "_subscription_label",
        "_config_device_label",
        "_config_marker",
        "_with_fragment",
    }
    body = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in selected
    ]
    assert len(body) == len(selected)
    module = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
    ns = {
        "base64": base64,
        "json": json,
        "quote": quote,
        "urlsplit": urlsplit,
        "urlunsplit": urlunsplit,
    }
    exec(compile(module, "sg_subscription_naming", "exec"), ns)
    return ns


def test_primary_subscription_label_omits_device_and_protocol() -> None:
    ns = _load_names()
    primary = {"primary": True, "name": "Основной доступ"}
    for proto in ("VLESS", "AWG31", "AnyTLS", "TUIC", "Mieru", "NaiveProxy"):
        assert ns["_subscription_label"]("AAA-USA", primary, proto) == "AAA-USA"


def test_extra_device_subscription_label_keeps_only_device() -> None:
    ns = _load_names()
    mobile = {"primary": False, "name": "MOB"}
    television = {"primary": False, "name": "TV"}
    assert ns["_subscription_label"]("AAA-USA", mobile, "VLESS") == "AAA-USA-MOB"
    assert ns["_subscription_label"]("AAA-USA", television, "AWG31") == "AAA-USA-TV"


def test_config_marker_preserves_protocol_identity_but_not_in_name() -> None:
    ns = _load_names()
    device = {"id": 4, "name": "MOB", "primary": False}
    profile = {"id": "amneziawg31", "name": "AWG31", "config": "[Interface]"}
    marker = ns["_config_marker"](profile, device, "AAA-USA")
    assert marker.startswith("# SG-CONFIG ")
    data = json.loads(marker.removeprefix("# SG-CONFIG "))
    assert data["profile"] == "amneziawg31"
    assert data["name"] == "AAA-USA · MOB"
    assert data["device"] == "AAA-USA · MOB"
    assert base64.urlsafe_b64decode(data["data"] + "==").decode() == "[Interface]"


def test_uri_fragment_is_only_client_device_name() -> None:
    ns = _load_names()
    uri = "vless://uuid@host:443?security=reality#Old-VLESS"
    labeled = ns["_with_fragment"](uri, "AAA-USA-MOB")
    assert labeled.split("#", 1)[-1] == "AAA-USA-MOB"
    assert labeled.split("#")[0] == uri.split("#")[0]


def test_direct_export_generators_do_not_add_protocol_titles() -> None:
    assert 'quote(f"{_label(client, device)} · {profile.title}"' not in EXPORTS
    assert 'title=f"{_label(client, device)} · {profile.title}"' not in EXPORTS
    assert 'quote(f"{_label(client, device)} · AnyTLS"' not in EXPORTS
    assert 'quote(f"{_label(client, device)} · TUIC v5"' not in EXPORTS
    assert 'title=_label(client, device)' in EXPORTS


def test_mihomo_yaml_proxy_names_unique_without_protocol_suffix() -> None:
    assert 'name = f"{safe_name} · Mieru"' not in MIHOMO
    assert 'name = f"{safe_name} · AnyTLS"' not in MIHOMO
    assert 'name = f"{safe_name} · TUIC"' not in MIHOMO
    assert 'name = next_display_name()' in MIHOMO
    assert 'return safe_name if index == 1 else f"{safe_name} {index}"' in MIHOMO
    # Transport is still carried as structured data in the exported YAML.
    for kind in ("mieru", "anytls", "tuic"):
        assert f'"    type: {kind}"' in MIHOMO

def test_sg_document_profile_names_retain_tv_mob_without_transport() -> None:
    tree = ast.parse(SUB)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_profile_entry")
    # Avoid invoking the export builders: each profile starts with a name even
    # before availability is checked.
    ns = {"protocol_ready": lambda *a, **k: False, "Client": object}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), "entry", "exec"), ns)
    from types import SimpleNamespace
    client = SimpleNamespace(name="AAA-USA")
    spec = ("xray_reality_tcp", "xray_reality_tcp", "xray-reality-tcp", "VLESS", "vless", "uri")
    for device_name in ("MOB", "TV", "TABLET"):
        entry = ns["_profile_entry"](client, SimpleNamespace(is_primary=False, name=device_name), spec)
        assert entry["name"] == "AAA-USA · " + device_name
        assert entry["id"] == "xray_reality_tcp"
        assert entry["protocol"] == "vless"
    primary = ns["_profile_entry"](client, SimpleNamespace(is_primary=True, name="ignored"), spec)
    assert primary["name"] == "AAA-USA"
