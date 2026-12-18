"""Local trace ledger plus optional Langfuse spans; records metadata, not prompts."""

from __future__ import annotations

import json
import os
import statistics
import time
import contextvars
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

PROJECT_DIRECTORY = Path(__file__).resolve().parent
_lock = Lock()
_langfuse = None
_current_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("incidentiq_trace_id", default=None)


def _trace_path() -> Path:
    state = Path(os.getenv("INCIDENTIQ_STATE_DIR", str(PROJECT_DIRECTORY / "state")))
    state.mkdir(parents=True, exist_ok=True)
    return state / "traces.jsonl"


def _write(event: dict[str, Any]) -> None:
    try:
        with _lock, _trace_path().open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass


def _client():
    global _langfuse
    if _langfuse is not None:
        return _langfuse
    if not (os.getenv("LANGFUSE_SECRET_KEY") and os.getenv("LANGFUSE_PUBLIC_KEY")):
        return None
    try:
        from langfuse import get_client

        _langfuse = get_client()
        return _langfuse
    except Exception:
        return None


class SpanRecord:
    def __init__(self):
        self.attributes: dict[str, Any] = {}

    def update(self, **attributes: Any) -> None:
        # Only bounded scalar metadata is accepted to keep traces free of user payloads.
        for key, value in attributes.items():
            if isinstance(value, (str, int, float, bool)) or value is None:
                self.attributes[key[:64]] = value if not isinstance(value, str) else value[:300]


@contextmanager
def observe(name: str, **metadata: Any):
    started = time.perf_counter()
    trace_id = metadata.pop("trace_id", None) or _current_trace_id.get() or uuid4().hex
    context_token = _current_trace_id.set(trace_id)
    span = SpanRecord()
    client = _client()
    langfuse_context = None
    langfuse_span = None
    if client is not None:
        try:
            langfuse_context = client.start_as_current_observation(
                as_type="span", name=name, metadata={key: value for key, value in metadata.items() if isinstance(value, (str, int, float, bool))}
            )
            langfuse_span = langfuse_context.__enter__()
        except Exception:
            langfuse_context = langfuse_span = None
    status = "ok"
    error_type = None
    caught_error = None
    try:
        yield span
    except Exception as error:
        status = "error"
        error_type = type(error).__name__
        caught_error = error
        raise
    finally:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        event = {
            "trace_id": trace_id,
            "name": name,
            "status": status,
            "error_type": error_type,
            "duration_ms": duration_ms,
            "at": datetime.now(timezone.utc).isoformat(),
            **{key: value for key, value in metadata.items() if isinstance(value, (str, int, float, bool))},
            **span.attributes,
        }
        _write(event)
        if langfuse_span is not None:
            try:
                langfuse_span.update(output={"status": status, "duration_ms": duration_ms, "error_type": error_type}, metadata=span.attributes)
            except Exception:
                pass
        if langfuse_context is not None:
            try:
                if caught_error is None:
                    langfuse_context.__exit__(None, None, None)
                else:
                    langfuse_context.__exit__(type(caught_error), caught_error, caught_error.__traceback__)
            except Exception:
                pass
        _current_trace_id.reset(context_token)


def recent_traces(limit: int = 200) -> list[dict[str, Any]]:
    try:
        lines = _trace_path().read_text(encoding="utf-8").splitlines()[-max(1, min(limit, 1000)):]
    except OSError:
        return []
    result = []
    for line in lines:
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                result.append(value)
        except json.JSONDecodeError:
            continue
    return list(reversed(result))


def trace_summary() -> dict[str, Any]:
    items = recent_traces(1000)
    durations = sorted(float(item.get("duration_ms", 0)) for item in items)
    total_cost = sum(float(item.get("estimated_cost_usd", 0) or 0) for item in items)
    return {
        "trace_count": len({item.get("trace_id") for item in items if item.get("trace_id")}),
        "span_count": len(items),
        "error_count": sum(item.get("status") == "error" for item in items),
        "tokens": sum(int(item.get("total_tokens", 0) or 0) for item in items),
        "estimated_cost_usd": round(total_cost, 8),
        "median_latency_ms": statistics.median(durations) if durations else 0,
        "langfuse_configured": bool(os.getenv("LANGFUSE_SECRET_KEY") and os.getenv("LANGFUSE_PUBLIC_KEY")),
    }
