from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TLS_SCRIPT = (ROOT / "deploy" / "configure-panel-access.sh").read_text(encoding="utf-8")
BUILD_RUN = (ROOT / "build-run.sh").read_text(encoding="utf-8")


def test_https_refresh_uses_installed_data_directory_for_tls_edge() -> None:
    assert 'DATA_DIR="$(get_env "$ENV_FILE" SG_GATEWAY_DATA_DIR /var/lib/sg-gateway)"' in TLS_SCRIPT
    assert 'LOG_DIR="$(get_env "$ENV_FILE" SG_GATEWAY_LOG_DIR /var/log/sg-gateway)"' in TLS_SCRIPT
    assert 'SG_GATEWAY_DATA_DIR="$DATA_DIR"' in TLS_SCRIPT
    assert 'SG_GATEWAY_LOG_DIR="$LOG_DIR"' in TLS_SCRIPT
    assert 'expected_db = Path(os.environ["SG_GATEWAY_DATA_DIR"]) / "sg-gateway.sqlite"' in TLS_SCRIPT
    assert "actual_db = get_database_path()" in TLS_SCRIPT
    assert "shared TLS edge database mismatch" in TLS_SCRIPT


def test_https_refresh_does_not_fall_back_to_packaged_database() -> None:
    start = TLS_SCRIPT.index("bootstrap_tls_edge(){")
    end = TLS_SCRIPT.index("\\ndetect_public_ipv4()", start)
    block = TLS_SCRIPT[start:end]

    assert 'get_connection_settings("naiveproxy")' in block
    assert 'SG_GATEWAY_DATA_DIR="$DATA_DIR"' in block
    assert "get_database_path()" in block


def test_public_run_extracts_payload_on_persistent_disk_not_tmpfs() -> None:
    assert "SG_GATEWAY_RUN_TMPDIR:-/opt/sg-gateway-bootstrap-tmp" in BUILD_RUN
    assert 'mktemp -d "$BOOTSTRAP_ROOT/sg-gateway-${token}.XXXXXX"' in BUILD_RUN
    assert 'mktemp -d "/tmp/sg-gateway-' not in BUILD_RUN


def test_public_run_streams_embedded_payload_without_duplicate_archive() -> None:
    assert "PAYLOAD_UNPACKED_BYTES=" in BUILD_RUN
    assert "preflight_bootstrap_space()" in BUILD_RUN
    assert 'tail -n "+$payload_line" "$SELF" | sha256sum' in BUILD_RUN
    assert 'tail -n "+$payload_line" "$SELF" | tar -xzf - -C "$TEMP_DIR"' in BUILD_RUN
    wrapper = BUILD_RUN.split("cat >> \\"$OUT\\" <<\'EOSG\'", 1)[1].split("EOSG", 1)[0]
    assert "payload.tar.gz" not in wrapper


def test_public_run_checks_disk_space_before_extracting() -> None:
    wrapper = BUILD_RUN.split("cat >> \\"$OUT\\" <<\'EOSG\'", 1)[1].split("EOSG", 1)[0]

    assert "preflight_bootstrap_space" in wrapper
    assert 'df -Pk --output=avail "$BOOTSTRAP_ROOT"' in wrapper
    assert "Недостаточно места для установки" in wrapper
    assert wrapper.index("preflight_bootstrap_space") < wrapper.index(
        'TEMP_DIR="$(mktemp -d "$BOOTSTRAP_ROOT/sg-gateway-${token}.XXXXXX")"'
    )
