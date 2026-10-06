from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

DATA_DIR = Path(os.getenv("SG_GATEWAY_DATA_DIR", "/var/lib/sg-gateway"))


def read_json(name: str, default):
    path = DATA_DIR / name
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default
    return value


def write_json(name: str, value) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    target = DATA_DIR / name
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", dir=str(DATA_DIR))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
