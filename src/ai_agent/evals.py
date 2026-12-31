"""Trace scoring, restricted feedback and review dataset ingestion."""
import asyncio
import json
from statistics import mean
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai_agent.memory import store
from ai_agent.security import redact, role_for, unsafe


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    trace_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    csat: int | None = Field(default=None, ge=1, le=5, strict=True)
    thumbs: Literal["up", "down"] | None = None
    correction: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def validate_rating(self):
        if self.csat is None and not self.thumbs and not self.correction:
            raise ValueError("A rating or correction is required")
        return self


async def ingest(data: Feedback, author: str) -> dict:
    staff = role_for(author) in ("admin", "agent")
    if data.correction and not staff:
        raise PermissionError
    correction = redact(data.correction)[0] if data.correction else None
    if correction and unsafe(correction):
        raise ValueError("Unsafe correction")
    async with store() as db:
        await db.execute("BEGIN IMMEDIATE")
        rows = await db.execute_fetchall("SELECT * FROM traces WHERE id=?", (data.trace_id,))
        if not rows or (author != rows[0]["user"] and not (staff and correction)):
            raise LookupError
        row = rows[0]
        if correction and json.loads(row["metrics"])["status"] == "blocked":
            raise ValueError("Policy decisions cannot be overridden through feedback")
        rating = data.csat if data.csat is not None else {"up": 5, "down": 1}.get(data.thumbs)
        review = bool(correction or data.thumbs == "down" or (rating and rating <= 2))
        await db.execute("INSERT INTO feedback VALUES(?,?,?,?) ON CONFLICT(trace,author) DO UPDATE SET rating=excluded.rating, correction=excluded.correction",
                         (data.trace_id, author, rating, correction))
        if review:
            sample = {"query": row["query"], "answer": row["answer"], "resolution": correction,
                      "rating": rating, "thumbs": data.thumbs}
            await db.execute("INSERT INTO examples VALUES(?,?,?) ON CONFLICT(trace,author) DO UPDATE SET example=excluded.example",
                             (data.trace_id, author, json.dumps(sample)))
        if correction:
            await db.execute("INSERT INTO episodes VALUES(?,?,?,?,1) ON CONFLICT(trace,verified) DO UPDATE SET resolution=excluded.resolution",
                             (data.trace_id, row["user"], row["query"], correction))
    return {"trace_id": data.trace_id, "queued_for_review": review, "memory_updated": bool(correction)}


async def evaluate(labels: dict[str, list[str]] | None = None) -> dict:
    """Optional independent reference tool labels keyed by trace ID."""
    async with store() as db:
        rows = await db.execute_fetchall("SELECT id,metrics,answer FROM traces")
        count = (await db.execute_fetchall("SELECT count(*) AS total FROM examples"))[0]["total"]
    scores = [json.loads(row["metrics"]) for row in rows]
    def average(values):
        values = list(values)
        return mean(values) if values else None
    return {
        "traces": len(rows), "review_examples": count,
        "task_completion_rate": average(s["verified"] for s in scores),
        "tool_selection_accuracy": average(
            set((labels or {}).get(row["id"], s["expected_tools"])) == set(s["attempted"]) - {"local_guide"}
            for row, s in zip(rows, scores) if s["expected_tools"] or row["id"] in (labels or {})),
        "groundedness_score": average(s["grounded"] for s in scores if s["evaluated"]),
        "pii_leak_rate": average(bool(redact(row["answer"])[1]) for row in rows),
        "average_retries": average(s["retry_count"] for s in scores),
        "cost_per_ticket_usd": average(s["estimated_cost_usd"] for s in scores),
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(evaluate()), indent=2))
