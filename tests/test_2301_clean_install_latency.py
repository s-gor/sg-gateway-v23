from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.sh"


def _function(source: str, name: str) -> str:
    marker = f"{name}() {{"
    start = source.index(marker)
    end = source.index("\n}", start) + 2
    return source[start:end]


def test_2301_clean_install_verifies_vendor_bundle_once_in_main_flow() -> None:
    source = INSTALLER.read_text(encoding="utf-8")

    media = _function(source, "stage_vendor_media_contract")
    assert media.count("verify_vendor_core_set") == 1
    assert media.count("verify_embedded_routing_geofiles") == 1
    assert media.index("verify_vendor_core_set") < media.index("verify_embedded_routing_geofiles")
    assert source.index('run_stage 3 "Проверка установочного комплекта"') < source.index('run_stage 4 "Резервная копия и исходник"')
    assert "verify_vendor_core_set" not in _function(source, "stage_prepare_install_context")
    assert "verify_vendor_core_set" not in _function(source, "stage_xray_runtime")
    assert "verify_vendor_core_set" not in _function(source, "stage_mihomo_runtime")
    assert "verify_vendor_core_set" not in _function(source, "stage_singbox_and_warp_runtime")


def test_2301_clean_install_does_not_repeat_package_index_or_xz_install() -> None:
    source = INSTALLER.read_text(encoding="utf-8")

    bootstrap = _function(source, "bootstrap_packages")
    system_packages = _function(source, "stage_system_packages")
    compatibility = _function(source, "stage_system_packages_02208")

    assert 'SG_GATEWAY_APT_INDEX_READY:-0' in bootstrap
    assert "xz-utils" in system_packages
    assert "apt_get install -y xz-utils" not in compatibility

def test_bootstrap_uses_only_required_packages_and_defers_compilers():
    import shlex
    source = INSTALLER.read_text(encoding="utf-8")
    bootstrap = _function(source, "bootstrap_packages")
    commands = [line.strip() for line in bootstrap.splitlines() if line.strip().startswith("apt_get install")]
    assert len(commands) == 1
    argv = shlex.split(commands[0])
    assert "--no-install-recommends" in argv
    assert "python3-pip" not in argv
    assert "python3-venv" in argv
    assert not {"gcc", "g++", "python3-dev", "build-essential", "dkms"} & set(argv)
    system = _function(source, "stage_system_packages")
    for required in ("build-essential", "dkms", "linux-headers-"):
        assert required in system
    assert "verify_embedded_routing_geofiles" not in _function(source, "install_or_preserve_routing_geofiles")
