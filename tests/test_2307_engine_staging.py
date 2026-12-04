"""23.07 release downloads may only enter staging after digest verification."""
import hashlib
import io
import pytest

from scripts import stage_2307_engine_assets as stage


def entry(payload):
    return {
        "engine": "test",
        "file": "test-engine.tar.gz",
        "url": "https://github.com/example/example/releases/download/v1/test-engine.tar.gz",
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def test_valid_download_accepted_and_reused_without_network(tmp_path):
    payload = b"trusted" * 300
    calls = []
    def fetch(url, timeout):
        calls.append(url)
        return io.BytesIO(payload)
    asset = entry(payload)
    stage.download_asset(tmp_path, asset, open_url=fetch)
    assert (tmp_path / asset["file"]).read_bytes() == payload
    stage.download_asset(tmp_path, asset, open_url=lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("unexpected network")))
    assert calls == [asset["url"]]


def test_wrong_digest_blocks_and_removes_partial(tmp_path):
    payload = b"trusted" * 300
    asset = entry(payload)
    with pytest.raises(ValueError, match="checksum"):
        stage.download_asset(tmp_path, asset, open_url=lambda *_a, **_kw: io.BytesIO(b"malicious" * 300))
    assert not (tmp_path / asset["file"]).exists()
    assert not list(tmp_path.glob(".sg2307.*"))


def test_preexisting_bad_asset_is_never_replaced(tmp_path):
    asset = entry(b"trusted" * 300)
    (tmp_path / asset["file"]).write_bytes(b"bad" * 800)
    with pytest.raises(ValueError, match="mismatch"):
        stage.download_asset(tmp_path, asset, open_url=lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("unexpected download")))
    assert (tmp_path / asset["file"]).read_bytes() == b"bad" * 800


def test_symlink_cannot_escape_staging(tmp_path):
    asset = entry(b"trusted" * 300)
    outside = tmp_path.parent / "outside-test-engine"
    outside.write_bytes(b"safe")
    (tmp_path / asset["file"]).symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        stage.download_asset(tmp_path, asset, open_url=lambda *_a, **_kw: io.BytesIO(b"trusted" * 300))
    assert outside.read_bytes() == b"safe"
    outside.unlink()
