from __future__ import annotations

import json
import sys

from app.cascade.runtime import CascadeError, _refresh_xray_runtime_root


def main(argv: list[str] | None = None) -> int:
    action = (argv or sys.argv[1:] or ["refresh-xray"])[0]
    if action != "refresh-xray":
        print(json.dumps({"ok": False, "message": "Unsupported action"}))
        return 2
    try:
        _refresh_xray_runtime_root()
    except Exception as exc:
        print(json.dumps({"ok": False, "message": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(
        {"ok": True, "message": "Cascade Xray runtime применён через sg-hostd"},
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
