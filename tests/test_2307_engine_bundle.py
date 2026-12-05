"""23.07 engine assets must match publishers' exact SHA-256 digests."""
import copy
import hashlib
from pathlib import Path
import tempfile

import pytest

from scripts.verify_2307_engine_bundle import parse_lock, verify_bundle, check_file


def test_published_engine_lock_parses():
    lock = parse_lock()
    assert {e["engine"] for e in lock["assets"]} == {
        "xray", "sing-box", "mihomo", "naiveproxy"
    }
    assert {e["engine"] for e in lock["optional_replacement_assets"]} == {
        "mieru-standalone", "hysteria-standalone"
    }
    assert all(len(e["sha256"]) == 64 for e in lock["assets"])


def test_build_is_blocked_until_awg_attestation(tmp_path):
    lock = parse_lock()
    with pytest.raises(ValueError, match="missing|AWG|mismatch"):
        verify_bundle(tmp_path, lock)


def test_identical_payload_passes_sha_and_mutation_fails(tmp_path):
    body = b"trusted payload" * 100
    target = tmp_path / "asset.tar.gz"
    target.write_bytes(body)
    entry = {"file": "asset.tar.gz", "sha256": hashlib.sha256(body).hexdigest()}
    check_file(tmp_path, entry)
    target.write_bytes(body + b"bad")
    with pytest.raises(ValueError, match="SHA256"):
        check_file(tmp_path, entry)


def test_symlink_is_rejected(tmp_path):
    original = tmp_path / "original.tar.gz"
    original.write_bytes(b"A" * 2048)
    linked = tmp_path / "asset.tar.gz"
    linked.symlink_to(original)
    with pytest.raises(ValueError, match="symlink"):
        check_file(tmp_path, {"file": "asset.tar.gz", "sha256": hashlib.sha256(original.read_bytes()).hexdigest()})


def test_verified_archives_alone_never_prove_source_built_awg(tmp_path):
    body = b"trusted payload" * 100
    digest = hashlib.sha256(body).hexdigest()
    lock = copy.deepcopy(parse_lock())
    for entry in lock["assets"] + lock["optional_replacement_assets"]:
        entry["sha256"] = digest
        (tmp_path / entry["file"]).write_bytes(body)
    with pytest.raises(ValueError, match="unverified source-built AWG"):
        verify_bundle(tmp_path, lock)
