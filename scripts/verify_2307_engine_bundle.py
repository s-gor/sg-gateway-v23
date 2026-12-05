#!/usr/bin/env python3
"""Offline verification gate for SG-Gateway 23.07 protocol engine bundle.

No existing binaries or running services are changed. Installation is forbidden
until all required downloadable assets and source-built AWG artifacts are attested.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "release-targets/2307-protocol-engines.json"
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
SIZE_LIMIT = 256 << 20


def parse_lock(path: Path = LOCK) -> dict:
    obj = json.loads(path.read_text(encoding="utf-8"))
    if obj.get("format") != "sg-gateway-2307-locked-engine-targets-v1":
        raise ValueError("unrecognized 23.07 protocol engine lock")
    names = set()
    for entry in obj.get("assets", []) + obj.get("optional_replacement_assets", []):
        name = entry.get("file", "")
        digest = entry.get("sha256", "")
        url = entry.get("url", "")
        parsed = urlparse(url)
        if (
            not isinstance(name, str)
            or not name
            or name in {".", ".."}
            or "/" in name
            or "\\" in name
            or name in names
            or not isinstance(digest, str)
            or not SHA256.fullmatch(digest)
            or parsed.scheme != "https"
            or parsed.hostname != "github.com"
            or not parsed.path.endswith("/" + name)
            or "/releases/download/" not in parsed.path
        ):
            raise ValueError("unsafe or malformed engine lock entry: " + repr(name))
        names.add(name)
    if len(obj.get("assets", [])) < 4:
        raise ValueError("incomplete engine lock")
    return obj


def check_file(directory: Path, entry: dict) -> None:
    file = directory / entry["file"]
    if file.is_symlink() or not file.is_file():
        raise ValueError("engine archive missing or symlink: " + entry["file"])
    size = file.stat().st_size
    if not 1024 <= size <= SIZE_LIMIT:
        raise ValueError("engine archive bad size: " + entry["file"])
    h = hashlib.sha256()
    with file.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    if h.hexdigest() != entry["sha256"]:
        raise ValueError("engine SHA256 mismatch: " + entry["file"])


def verify_bundle(directory: Path, lock: dict, include_optional: bool = True) -> list[str]:
    if not directory.is_dir():
        raise ValueError("engine bundle directory missing")
    assets = list(lock["assets"])
    if include_optional:
        assets += list(lock["optional_replacement_assets"])
    for entry in assets:
        check_file(directory, entry)
    for entry in lock.get("source_build_required", []):
        digest = entry.get("artifact_sha256")
        filename = entry.get("artifact_file")
        if not isinstance(digest, str) or not SHA256.fullmatch(digest) or not filename:
            raise ValueError("unverified source-built AWG runtime: " + str(entry.get("engine")))
        check_file(directory, {"file": filename, "sha256": digest})
    return [entry["engine"] for entry in assets]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=LOCK)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--include-optional", action="store_true")
    args = parser.parse_args()
    try:
        lock = parse_lock(args.lock)
        if args.bundle is None:
            print("LOCK FORMAT PASS; 23.07 bundle and AWG builds are NOT verified")
            print("Required:", ", ".join(x["engine"] for x in lock["assets"]))
            return 0
        engines = verify_bundle(args.bundle, lock, include_optional=args.include_optional)
    except (OSError, ValueError, json.JSONDecodeError) as err:
        print("BLOCKED: " + str(err), file=sys.stderr)
        return 1
    print("ASSET ATTEST PASS:", ", ".join(engines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
