from pathlib import Path

from app.routing import geofiles


def test_nginx_server_names_hash_fix_is_idempotent_in_installer_and_https_helper():
    installer = Path("install.sh").read_text(encoding="utf-8")
    helper = Path("deploy/configure-panel-access.sh").read_text(encoding="utf-8")

    for source in (installer, helper):
        assert "server_names_hash_bucket_size 128;" in source
        assert "server_names_hash_bucket_size" in source
        assert "splitlines()" in source

    assert "map_hash_bucket_size 128;" in installer
    assert "map_hash_bucket_size 128;" in helper


def test_geofiles_lock_uses_writable_data_state_not_run(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("SG_GATEWAY_GEOFILES_STATE_DIR", str(tmp_path / "geo-state"))
    lock = geofiles._lock_path()
    assert lock == tmp_path / "geo-state" / ".geofiles.lock"
    assert "/run/sg-gateway" not in str(lock)

    stream = geofiles._lock(lock)
    try:
        assert lock.is_file()
    finally:
        stream.close()


def test_geofiles_runtime_source_has_no_run_lock_constant():
    source = Path("app/routing/geofiles.py").read_text(encoding="utf-8")
    assert 'Path("/run/sg-gateway/geofiles.lock")' not in source
    assert "_lock(_lock_path())" in source
