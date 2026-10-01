from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD_RUN = (ROOT / "build-run.sh").read_text(encoding="utf-8")


def test_run_payload_never_uses_tmp_partition_for_extraction() -> None:
    assert 'RUN_TMP_ROOT="${SG_GATEWAY_RUN_TMPDIR:-/opt/sg-gateway-bootstrap-tmp}"' in BUILD_RUN
    assert 'mktemp -d "$RUN_TMP_ROOT/sg-gateway-${token}.XXXXXX"' in BUILD_RUN
    assert '/tmp/sg-gateway-' not in BUILD_RUN


def test_run_disk_preflight_uses_portable_df_invocation() -> None:
    assert 'df -Pk "$RUN_TMP_ROOT"' in BUILD_RUN
    assert 'df -P --output' not in BUILD_RUN
    assert 'required_kb=$(( payload_kb * 3 + 65536 ))' in BUILD_RUN


def test_builder_workspace_stays_next_to_checkout_by_default() -> None:
    assert 'BUILD_TMP_ROOT="${SG_GATEWAY_BUILD_TMPDIR:-$ROOT/.sg-build-tmp}"' in BUILD_RUN
    assert 'mktemp -d "$BUILD_TMP_ROOT/sg-gateway-build.XXXXXX"' in BUILD_RUN
