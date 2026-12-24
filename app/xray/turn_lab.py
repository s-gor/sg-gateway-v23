"""Opt-in, offline-only TURN UDP FinalMask config staging for Xray >=26.12.22.

This module never updates live Xray configs or restarts services.  It writes
a separate candidate with restrictive permissions for xray -test and review.
TURN is intentionally not exposed as a default cascade protocol.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
from pathlib import Path
from typing import Any

_HOST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")


class TurnLabError(ValueError):
    pass


def _validate_server(server: str) -> str:
    server = server.strip()
    if not server or "://" in server or "/" in server or "@" in server:
        raise TurnLabError("TURN server must be host:port (no scheme or credentials)")
    if server.startswith("["):
        m = re.fullmatch(r"\[([^\]]+)\]:(\d{1,5})", server)
        if m is None:
            raise TurnLabError("IPv6 TURN server must use [address]:port")
        try:
            ipaddress.IPv6Address(m.group(1))
        except ValueError as exc:
            raise TurnLabError("Invalid IPv6 TURN address") from exc
        port = int(m.group(2))
    else:
        if server.count(":") != 1:
            raise TurnLabError("TURN server must be host:port")
        host, port_text = server.rsplit(":", 1)
        if not _HOST_RE.fullmatch(host) or not port_text.isdecimal():
            raise TurnLabError("Invalid TURN host or port")
        port = int(port_text)
    if not 1 <= port <= 65535:
        raise TurnLabError("TURN port is outside 1-65535")
    return server


def stage_turn(
    config: dict[str, Any],
    *,
    outbound_tag: str,
    server: str,
    username: str,
    password: str,
) -> dict[str, Any]:
    """Clone an Xray config and add an isolated TURN mask to one outbound."""
    if not username or not password:
        raise TurnLabError("Explicit TURN username and password are required")
    if not outbound_tag:
        raise TurnLabError("Explicit outbound tag is required")
    import copy
    candidate = copy.deepcopy(config)
    outbounds = candidate.get("outbounds")
    if not isinstance(outbounds, list):
        raise TurnLabError("Xray config has no outbounds list")
    matches = [out for out in outbounds if isinstance(out, dict) and out.get("tag") == outbound_tag]
    if len(matches) != 1:
        raise TurnLabError("Outbound tag must match exactly one outbound")
    outbound = matches[0]
    stream = outbound.setdefault("streamSettings", {})
    if not isinstance(stream, dict):
        raise TurnLabError("streamSettings must be an object")
    finalmask = stream.setdefault("finalmask", {})
    if not isinstance(finalmask, dict):
        raise TurnLabError("finalmask must be an object")
    if finalmask.get("udp"):
        raise TurnLabError("Outbound already has UDP FinalMask; refusing to overwrite")
    finalmask["udp"] = [{
        "type": "turn",
        "settings": {
            "servers": [{
                "server": _validate_server(server),
                "username": username,
                "password": password,
            }]
        },
    }]
    return candidate


def main() -> int:
    p = argparse.ArgumentParser(description="Stage an opt-in Xray 26.12.22 TURN UDP config candidate")
    p.add_argument("--input", type=Path, required=True, help="Existing Xray JSON (read only)")
    p.add_argument("--output", type=Path, required=True, help="New candidate JSON (not live)")
    p.add_argument("--outbound-tag", required=True)
    p.add_argument("--server", required=True, help="host:port or [IPv6]:port")
    args = p.parse_args()
    username = os.environ.get("SG_TURN_USERNAME", "")
    password = os.environ.get("SG_TURN_PASSWORD", "")
    if not username or not password:
        p.error("set SG_TURN_USERNAME and SG_TURN_PASSWORD in environment, not command arguments")
    try:
        if args.input.resolve() == args.output.resolve():
            raise TurnLabError("Refusing to overwrite source config")
        if args.output.exists():
            raise TurnLabError("Output already exists; refusing to overwrite")
        candidate = stage_turn(
            json.loads(args.input.read_text(encoding="utf-8")),
            outbound_tag=args.outbound_tag,
            server=args.server,
            username=username,
            password=password,
        )
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(candidate, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("Candidate written with mode 0600; TURN is NOT activated.")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        p.error(f"candidate generation failed: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
