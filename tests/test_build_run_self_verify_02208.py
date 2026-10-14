from pathlib import Path


ROOT = Path(__file__).parents[1]
BUILD_RUN = ROOT / "build-run.sh"


def test_build_run_verifies_bare_output_filename_without_path_lookup():
    source = BUILD_RUN.read_text(encoding="utf-8")

    assert 'bash "$OUT" --verify-only' in source
    assert '\n"$OUT" --verify-only\n' not in source


def test_release_packages_python_312_and_314_bytecode_and_installer_selects_native_tree():
    build = (ROOT / "build-run.sh").read_text(encoding="utf-8")
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/sggateway-2306-sgnet11-preview.yml").read_text(encoding="utf-8")

    assert 'compile_runtime_bytecode "3.12"' in build
    assert 'compile_runtime_bytecode "3.14"' in build
    assert '$root/.sg-pyc/3.12/app/main.pyc' in build
    assert '$root/.sg-pyc/3.14/app/main.pyc' in build
    assert 'activate_packaged_python_bytecode' in installer
    assert 'version="$(python3 -c' in installer
    assert 'bundle="$root/.sg-pyc/$version"' in installer
    assert 'cp -a "$bundle/." "$root/"' in installer
    assert 'rm -rf "$root/.sg-pyc"' in installer
    assert "python-version: '3.14'" in workflow
    assert 'SG_GATEWAY_PYTHON_312:' in workflow
    assert 'SG_GATEWAY_PYTHON_314:' in workflow
