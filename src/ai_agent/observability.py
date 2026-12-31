"""Local spans omit content, credentials and raw exception text."""
import hashlib
import json
import logging
import os
import time
from contextlib import contextmanager
from functools import wraps
from collections.abc import Iterator

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Span, SpanContext, NonRecordingSpan, TraceFlags
from langgraph.errors import GraphInterrupt

from ai_agent.state import ITSupportState

provider = TracerProvider()
tracer = provider.get_tracer("ai_agent.support")
logger = logging.getLogger("ai_agent.traces")
if os.getenv("SUPPORT_JSON_LOGS", "0") == "1":
    logger.setLevel(logging.INFO)
    logger.addHandler(logging.StreamHandler())
    logger.propagate = False


def fields(s: ITSupportState, latency: float) -> dict:
    cost = s["cost_tracker"]
    return {"ticket_id": s.get("ticket_id") or s["thread_id"],
            "user_id": hashlib.sha256(s["user_id"].encode()).hexdigest()[:16],
            "retry_count": s["retry_count"], "action_count": cost["action_count"],
            "tokens_used": cost["total_tokens"], "estimated_cost_usd": cost["estimated_usd"],
            "latency_ms": round(latency * 1000, 2), "pii_redacted": s["pii_detected"],
            "fallback_triggered": s["fallback_triggered"]}


@contextmanager
def span(name: str, state: ITSupportState, resume: str | None = None) -> Iterator[Span]:
    parent = None
    if resume:
        ctx = SpanContext(int(resume, 16), 1, True, TraceFlags(TraceFlags.SAMPLED))
        parent = trace.set_span_in_context(NonRecordingSpan(ctx))
    start = time.monotonic()
    with tracer.start_as_current_span(name, context=parent, record_exception=False,
                                      set_status_on_exception=False) as current:
        outcome = "ok"
        try:
            yield current
        except GraphInterrupt:
            outcome = "paused"
            raise
        except BaseException as exc:
            outcome = type(exc).__name__
            current.set_status(trace.StatusCode.ERROR)
            raise
        finally:
            data = fields(state, time.monotonic()-start)
            data.update(node=name, outcome=outcome, trace_id=f"{current.get_span_context().trace_id:032x}",
                        span_id=f"{current.get_span_context().span_id:016x}",
                        parent_id=f"{current.parent.span_id:016x}" if current.parent else "")
            current.set_attributes(data)
            logger.info(json.dumps(data))


def instrument(fn):
    @wraps(fn)
    async def wrapped(state: ITSupportState):
        snapshot = dict(state)
        with span(fn.__name__, snapshot):
            result = await fn(state)
            snapshot.update(result)
            return result
    return wrapped
