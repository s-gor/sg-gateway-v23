from pathlib import Path
import hashlib
import json
import pytest
from app.routing import geofiles as gf
from scripts.stage_2307_embedded_geofiles import EXPECTED, validate_pair

ROOT = Path(__file__).resolve().parents[1]

def test_native_and_installer_use_identical_expected_pair():
    assert tuple(EXPECTED.values()) == gf.SG_GEOFILES_01_SHA256
    install = (ROOT / "install.sh").read_text()
    for value in EXPECTED.values():
        assert value in install
    assert "install_or_preserve_routing_geofiles" in install
    assert 'install -m 0644 "$temp/geoip.dat"' not in install
    assert 'install -m 0644 "$temp/geosite.dat"' not in install
    assert '[[ -s "$target/geoip.dat" && -s "$target/geosite.dat" ]]' in install
    assert "verify_embedded_routing_geofiles" in install

def test_built_pair_and_separate_country_database():
    pair = ROOT / "assets/geofiles"
    if not (pair/"SHA256SUMS.txt").is_file():
        pytest.skip("actual embedded pair is generated in CI staging, not committed")
    manifest = validate_pair(pair)
    assert len(manifest["files"]["geoip.dat"]["categories"]) == 7
    assert len(manifest["files"]["geosite.dat"]["categories"]) == 29
    country = ROOT / "assets/geoip/sg-country-geoip.dat"
    assert country.stat().st_size == 19435989
    assert hashlib.sha256(country.read_bytes()).hexdigest() != EXPECTED["geoip.dat"]
    assert (pair/"NOTICE.md").is_file()
    assert len(list((pair/"licenses").glob("*.txt"))) == 4

def test_stale_manifest_does_not_hide_actual_embedded_identity(tmp_path, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace
    assets = tmp_path/"assets"
    assets.mkdir()
    for name in EXPECTED:
        (assets/name).write_bytes(b"fixture")
    monkeypatch.setattr(gf,"_asset_dir",lambda:assets)
    monkeypatch.setattr(gf,"_active_manifest_path",lambda:tmp_path/"manifest.json")
    original = gf.GeoPairReport(source_id="local",source_label="Old report",checked_at="old",
        valid=True,message="old",family="standard",geoip=gf.GeoFileReport("geoip","",1,"0"*64,("ru",),True,""),
        geosite=gf.GeoFileReport("geosite","",1,"1"*64,("category-ru",),True,""),
        missing_active_categories=(),ready=True)
    actual = replace(original,geoip=replace(original.geoip,sha256=EXPECTED["geoip.dat"]),
        geosite=replace(original.geosite,sha256=EXPECTED["geosite.dat"]))
    monkeypatch.setattr(gf,"_load_report",lambda _:original)
    monkeypatch.setattr(gf,"_validate_pair_cached",lambda *a:actual)
    result = gf._active_report()
    assert result.source_id == "sg_geofiles"
    assert result.source_label == "SG-GeoFiles Hybrid 01"
