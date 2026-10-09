import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = (ROOT / "install.sh").read_text(encoding="utf-8")


def _section(start: str, end: str) -> str:
    return INSTALLER.split(start, 1)[1].split(end, 1)[0]


def test_update_preserves_complete_https_state() -> None:
    helper = _section(
        "saved_https_access() {",
        "\nstage_systemd_units() {",
    )

    assert 'state.get("https_ready")' in helper
    assert 'state.get("domain")' in helper
    assert 'state.get("certificate_path")' in helper
    assert 'state.get("key_path")' in helper
    assert "public_port != panel_port" in helper
    assert "ssl_certificate" in helper
    assert "ssl_certificate_key" in helper
    assert "server_name" in helper
    assert "listen_pattern" in helper


def test_update_does_not_replace_working_https_with_http() -> None:
    stage = _section(
        "stage_systemd_units() {",
        "\nstage_firewall_and_network() {",
    )

    assert 'https_domain="$(saved_https_access)"' in stage
    assert 'if [[ -n "$https_domain" ]]; then' in stage
    assert "Сохраняю рабочий HTTPS" in stage
    assert stage.index('if [[ -n "$https_domain" ]]; then') < stage.index(
        "cat > /etc/nginx/sites-available/sg-gateway"
    )


def test_final_update_check_uses_real_https_domain() -> None:
    check = _section(
        "stage9_verify_nginx() {",
        "\nrun_final_stage() {",
    )
    helper = _section(
        "http_wait_resolved_https_json() {",
        "\nhttp_wait_file_match() {",
    )

    assert (
        'http_wait_resolved_https_json "$https_domain" "$PANEL_PORT" '
        '"sg-gateway-panel" 15'
    ) in check
    assert 'local url="https://${domain}:${port}/health"' in helper
    assert '--resolve "${domain}:${port}:127.0.0.1"' in helper
    assert "domain, certificate and Nginx config preserved" in check


def test_real_renewal_hook_is_in_transactional_backup() -> None:
    assert (
        "etc/letsencrypt/renewal-hooks/deploy/"
        "reload-sg-gateway-nginx.sh"
    ) in INSTALLER


def test_final_output_keeps_https_address() -> None:
    assert "final_https_domain" in INSTALLER
    assert "https://%s/" in INSTALLER


def test_reinstall_recovers_live_https_when_tls_state_is_missing(tmp_path: Path) -> None:
    cert = tmp_path / "fullchain.pem"
    key = tmp_path / "privkey.pem"
    nginx = tmp_path / "sg-gateway"
    state = tmp_path / "security" / "tls-state.json"

    cert.write_text("certificate", encoding="utf-8")
    key.write_text("key", encoding="utf-8")
    nginx.write_text(
        f"""
server {{
    listen 63443 ssl;
    listen [::]:63443 ssl;
    server_name panel.example.test;
    ssl_certificate {cert};
    ssl_certificate_key {key};

    location / {{
        proxy_pass http://127.0.0.1:18080;
    }}
}}
""".lstrip(),
        encoding="utf-8",
    )

    script = f"""
set -Eeuo pipefail
source {ROOT / "install.sh"}
UPDATE_MODE=0
PANEL_PORT=63443
BACKEND_PORT=18080
PANEL_GROUP="$(id -gn)"
export SG_GATEWAY_TLS_STATE_FILE={state}
export SG_GATEWAY_NGINX_SITE_FILE={nginx}
saved_https_access
"""
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )

    assert result.stdout.strip() == "panel.example.test"
    recovered = json.loads(state.read_text(encoding="utf-8"))
    assert recovered["https_ready"] is True
    assert recovered["domain"] == "panel.example.test"
    assert recovered["public_port"] == 63443
    assert recovered["backend_port"] == 18080
    assert recovered["certificate_path"] == str(cert)
    assert recovered["key_path"] == str(key)
    assert recovered["last_action"] == "installer-recovered-live-https"


def test_https_recovery_no_longer_depends_on_update_mode() -> None:
    helper = _section(
        "saved_https_access() {",
        "\nensure_full_restore_upload_nginx() {",
    )

    assert "UPDATE_MODE == 1" not in helper
    assert "installer-recovered-live-https" in helper
    assert "proxy_pass http://127.0.0.1:{backend_port};" in helper
