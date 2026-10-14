"""The 23.06 offline RUN may be lean but must never lose required cores."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_only_one_canonical_bundled_geoip_source():
    canonical = ROOT / "assets/geofiles/geoip.dat"
    duplicate = ROOT / "assets/geoip/sg-country-geoip.dat"
    assert canonical.is_file()
    assert canonical.stat().st_size > 1_000_000
    assert not duplicate.exists()
    sources = (ROOT / "app/connections/geoip_country.py").read_text()
    assert '/opt/sg-gateway/assets/geofiles/geoip.dat' in sources
    assert '/usr/local/share/xray/geoip.dat' in sources


def test_build_verifies_source_before_excluding_nonruntime_files():
    s = (ROOT / "build-run.sh").read_text()
    check = '(cd "$STAGE" && sha256sum -c SOURCE-SHA256SUMS >/dev/null)'
    assert s.index(check) < s.index('rm -rf -- "$STAGE/docs/screenshots"')
    for optional in (
        '"$STAGE/docs/screenshots"', '"$STAGE/docs/superpowers"',
        '"$STAGE/tests"', '"$STAGE/release-checkpoints"',
        '"$STAGE/requirements-dev.txt"',
    ):
        assert optional in s
    for essential in (
        'sgnet-server-linux-amd64', 'sgnet-client-linux-amd64',
        'vendor/cores', 'RUNTIME-SHA256SUMS', 'vendor/sgnet-source',
    ):
        assert essential in s
    assert 'rm -rf -- "$STAGE/vendor/cores"' not in s
    assert 'rm -rf -- "$STAGE/assets/geofiles"' not in s


def test_source_docs_and_tests_preserved_for_maintenance():
    assert (ROOT / "tests/test_preview31_xray_updates.py").is_file()
    assert (ROOT / "docs/screenshots/maintenance.png").is_file()
    assert (ROOT / "vendor/cores/SHA256SUMS").is_file()
    assert (ROOT / "assets/geofiles/geosite.dat").is_file()
