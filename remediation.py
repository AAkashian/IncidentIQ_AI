"""Explicitly allowlisted, reversible actions for the local simulator only."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable

from investigation_tools import execute_tool


def _release() -> str:
    import main

    return str(main.SIMULATED_RELEASE)


def _set_release(value: str) -> None:
    import main

    if value not in {"stable", "demo-bad-release"}:
        raise ValueError("release is not allowlisted")
    main.SIMULATED_RELEASE = value


def _health_snapshot() -> dict[str, Any]:
    result = execute_tool("get_service_health", {"service": "payments"})
    data = result.get("data") or {}
    database = data.get("database", "not_configured")
    healthy = data.get("process") == "running" and database in {"healthy", "not_configured"}
    return {
        "healthy": healthy,
        "release": _release(),
        "process": data.get("process"),
        "database": database,
        "pool": data.get("database_pool"),
    }


def _restore_demo_release() -> dict[str, Any]:
    current = _release()
    if current != "demo-bad-release":
        return {"ok": False, "error": "The local simulator is not on demo-bad-release; action was not needed or is not applicable."}
    _set_release("stable")
    return {"ok": True, "message": "Local simulator release switched to stable."}


ALLOWLISTED_ACTIONS: dict[str, dict[str, Any]] = {
    "restore_demo_release": {
        "title": "Restore the local payment simulator to the stable release",
        "risk": "LOW",
        "environment": "local_simulator",
        "executor": _restore_demo_release,
        "rollback": _set_release,
    }
}


async def execute_approved_action(action_id: str) -> dict[str, Any]:
    """Execute a known local action, verify health, and restore prior state on failure."""
    action = ALLOWLISTED_ACTIONS.get(action_id)
    if action is None:
        return {"ok": False, "error": "Action is not allowlisted."}
    before = _health_snapshot()
    previous_release = before["release"]
    if action_id == "restore_demo_release" and previous_release != "demo-bad-release":
        return {"ok": False, "error": "Action is not applicable because the simulator is not on the faulty demo release.", "before": before}
    action_result = action["executor"]()
    if not action_result.get("ok"):
        return {"ok": False, "error": action_result.get("error", "Action failed."), "before": before}
    checks = []
    for attempt in range(4):
        if attempt:
            await asyncio.sleep(min(0.25 * (2 ** (attempt - 1)), 2))
        snapshot = _health_snapshot()
        checks.append({"attempt": attempt + 1, "healthy": snapshot["healthy"], "release": snapshot["release"], "database": snapshot["database"]})
        if snapshot["healthy"] and snapshot["release"] == "stable":
            return {"ok": True, "action_id": action_id, "before": before, "after": snapshot, "verification": checks, "rolled_back": False}
    action["rollback"](previous_release)
    rollback_snapshot = _health_snapshot()
    rollback_ok = rollback_snapshot["release"] == previous_release and rollback_snapshot["healthy"]
    return {
        "ok": False,
        "action_id": action_id,
        "error": "Post-action health verification did not pass; previous local release was restored.",
        "before": before,
        "after": rollback_snapshot,
        "verification": checks,
        "rolled_back": True,
        "rollback_verified": rollback_ok,
    }
