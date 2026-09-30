from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build-run.sh"


def test_public_package_contract_keeps_ui_assets_and_hides_python_source() -> None:
    text = BUILD.read_text(encoding="utf-8")

    assert '-m compileall -q -b -f --invalidation-mode unchecked-hash' in text
    assert 'compile_runtime_bytecode "3.12"' in text
    assert 'compile_runtime_bytecode "3.14"' in text
    assert 'find "$STAGE/$runtime_root" -type f -name \'*.py\' -delete' in text
    assert 'rm -rf "$STAGE/tests" "$STAGE/docs" "$STAGE/tools" "$STAGE/.github"' in text
    assert '"$root/app/main.pyc"' in text
    assert '"$root/app/production.pyc"' in text
    assert "RUNTIME-SHA256SUMS" in text
    assert "Public release does not provide source extraction" in text
