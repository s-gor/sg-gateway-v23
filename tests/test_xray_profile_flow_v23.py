from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
HOSTD = ROOT / "hostd"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HOSTD) not in sys.path:
    sys.path.insert(0, str(HOSTD))

from sg_hostd import client_runtime, commands  # noqa: E402


def _profiles() -> dict:
    return {
        "profiles": [
            SimpleNamespace(
                id="xhttp_tls", title="VLESS XHTTP TLS",
                enabled=True, ready=True, tls_required=True,
                port=10445, path="/sg-xhttp-tls",
            ),
            SimpleNamespace(
                id="hysteria2", title="Hysteria 2",
                enabled=False, ready=False, tls_required=True,
                port=443, path="",
            ),
        ],
        "tls_ready": True,
        "tls_domain": "edge.example.test",
    }


def test_selected_server_profiles_render_without_clients(monkeypatch):
    monkeypatch.setattr(
        client_runtime,
        "_read_env",
        lambda path: {
            "SG_GATEWAY_VLESS_ENCRYPTION": "mlkem768x25519plus.native.0rtt.100-111-1111.75-0-111.50-0-3333.Q0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0NDQ0M",
            "SG_GATEWAY_VLESS_DECRYPTION": "mlkem768x25519plus.native.600s.100-111-1111.75-0-111.50-0-3333.U1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTU1NTUw",
        },
    )
    monkeypatch.setattr(
        client_runtime,
        "get_connection_settings",
        lambda engine: SimpleNamespace(
            config={"xhttp_tls_enabled": True, "hysteria2_enabled": False},
            host="203.0.113.10",
            port=10445,
        ),
    )
    monkeypatch.setattr(client_runtime, "xray_profiles_overview", _profiles)
    monkeypatch.setattr(
        client_runtime,
        "_sync_xray_tls_material",
        lambda domain: ("/tmp/fullchain.pem", "/tmp/privkey.pem"),
    )

    config = json.loads(client_runtime._render_xray_config([]))
    assert [item["tag"] for item in config["inbounds"]] == [
        "sg-vless-xhttp-tls",
        "sg-shared-routing-in",
    ]
    assert config["inbounds"][0]["settings"]["clients"] == []
    assert config["inbounds"][0]["settings"]["decryption"].startswith("mlkem768x25519plus.native.600s.")


def test_xray_test_command_uses_candidate_renderer(monkeypatch):
    monkeypatch.setattr(
        commands,
        "test_xray_candidate",
        lambda: {"ok": True, "message": "candidate ok", "candidate": "/tmp/test.json"},
    )
    result = commands.execute_command("xray.test")
    assert result.status == "ok"
    assert result.message == "candidate ok"
    assert result.payload["candidate"] == "/tmp/test.json"


def test_connections_template_has_only_check_and_apply_actions():
    template = (ROOT / "app/web/templates/connections.html").read_text(encoding="utf-8")
    assert template.count('name="action" value="test"') == 1
    assert template.count('name="action" value="apply"') >= 1  # Mihomo has its own apply action.
    xray_start = template.index('id="xray-profiles"')
    xray_end = template.index("</form>", xray_start) + len("</form>")
    xray = template[xray_start:xray_end]
    assert xray.count('name="action" value="test"') == 1
    assert xray.count('name="action" value="apply"') == 1
    assert "Сохранить Xray-профили" not in xray
    assert "Открыть терминал" not in xray
    assert "ЭТАП 1" not in xray


def test_preview24_final_css_is_loaded_last():
    base = (ROOT / "app/web/templates/base.html").read_text(encoding="utf-8")
    assert base.index("sg-preview28-final.css") > base.index("sg-luxury-jade-depth-v2.css")
    css = (ROOT / "app/web/static/sg-preview28-final.css").read_text(encoding="utf-8")
    assert "border-color: transparent !important" in css
    assert ".sv1-summary.sg-ljd-system-summary" in css
