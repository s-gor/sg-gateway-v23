#!/usr/bin/env python3
"""Stage publisher-pinned SG-Gateway 23.07 engines without installing them.

This never runs sudo, writes active paths, or changes running VPN services.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request

try:
    from .verify_2307_engine_bundle import parse_lock, check_file, SIZE_LIMIT
except ImportError:
    from verify_2307_engine_bundle import parse_lock, check_file, SIZE_LIMIT


def download_asset(directory: Path, entry: dict, *, open_url=urllib.request.urlopen) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    file = directory / entry["file"]
    if file.exists() or file.is_symlink():
        check_file(directory, entry)
        return
    temporary = ""
    try:
        with tempfile.NamedTemporaryFile(
            dir=directory, prefix=".sg2307.", delete=False
        ) as out:
            temporary = out.name
            os.fchmod(out.fileno(), 0o644)
            actual = hashlib.sha256()
            total = 0
            with open_url(entry["url"], timeout=45) as stream:
                while data := stream.read(1024 * 1024):
                    total += len(data)
                    if total > SIZE_LIMIT:
                        raise ValueError("publisher asset larger than allowed size")
                    out.write(data)
                    actual.update(data)
            out.flush()
            os.fsync(out.fileno())
        if total < 1024 or actual.hexdigest() != entry["sha256"]:
            raise ValueError("publisher checksum mismatch: " + entry["file"])
        if file.exists() or file.is_symlink():
            raise ValueError("refusing to overwrite an existing engine archive")
        os.replace(temporary, file)
        temporary = ""
        check_file(directory, entry)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def stage_all(directory: Path, *, include_optional=False, open_url=urllib.request.urlopen):
    lock = parse_lock()
    items = list(lock["assets"])
    if include_optional:
        items.extend(lock["optional_replacement_assets"])
    for entry in items:
        download_asset(directory, entry, open_url=open_url)
    return [entry["engine"] for entry in items]


def main() -> int:
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--out", type=Path, required=True)
    arg.add_argument("--include-optional", action="store_true")
    args = arg.parse_args()
    try:
        result = stage_all(args.out, include_optional=args.include_optional)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        arg.exit(1, "BLOCKED: " + str(exc) + "\n")
    print("PINNED ARCHIVE DOWNLOAD PASS:", ", ".join(result))
    print("AWG source-built artifacts and live compatibility are NOT yet verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
