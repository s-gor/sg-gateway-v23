from __future__ import annotations

from app.storage import read_json, write_json

FILE = "routing-24.01.json"


def overview() -> dict:
    state = read_json(FILE, {"rules": [], "enabled": True})
    if not isinstance(state, dict):
        state = {"rules": [], "enabled": True}
    return state


def add_rule(name: str, destination: str, outbound: str, family: str) -> None:
    state = overview()
    rules = state.setdefault("rules", [])
    rules.append(
        {
            "id": (max([int(item.get("id") or 0) for item in rules] or [0]) + 1),
            "name": str(name or "Rule").strip() or "Rule",
            "destination": str(destination or "").strip(),
            "outbound": str(outbound or "direct4").strip(),
            "family": str(family or "both").strip().lower(),
            "enabled": True,
        }
    )
    write_json(FILE, state)


def delete_rule(rule_id: int) -> None:
    state = overview()
    state["rules"] = [item for item in state.get("rules") or [] if int(item.get("id") or 0) != int(rule_id)]
    write_json(FILE, state)
