"""SQLite checkpoint history plus a separate transactional long-term store."""
import json
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from uuid import uuid4

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from ai_agent.settings import DATA_DIR
from ai_agent import postgres
from ai_agent.state import ITSupportState

CHECKPOINT_DB = DATA_DIR / "agent_memory.sqlite"
STORE = DATA_DIR / "support.sqlite"
SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles(user TEXT PRIMARY KEY, device TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS traces(
 id TEXT PRIMARY KEY, user TEXT, thread TEXT, query TEXT, answer TEXT, metrics TEXT,
 created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS episodes(
 trace TEXT, user TEXT, query TEXT, resolution TEXT, verified INTEGER,
 PRIMARY KEY(trace, verified));
CREATE TABLE IF NOT EXISTS escalations(
 id TEXT PRIMARY KEY, trace TEXT UNIQUE, user TEXT, diagnostics TEXT,
 created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS feedback(
 trace TEXT, author TEXT, rating INTEGER, correction TEXT, PRIMARY KEY(trace,author));
CREATE TABLE IF NOT EXISTS examples(
 trace TEXT, author TEXT, example TEXT, PRIMARY KEY(trace,author));
CREATE TABLE IF NOT EXISTS reviews(
 trace_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, requester TEXT NOT NULL,
 action TEXT NOT NULL, request TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 reviewer TEXT, approved INTEGER, decided_at TEXT);
"""


@asynccontextmanager
async def store() -> AsyncIterator[aiosqlite.Connection]:
    if postgres.enabled():
        async with postgres.store() as db:
            yield db
        return
    STORE.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(STORE, timeout=10) as db:
        db.row_factory = aiosqlite.Row
        await db.executescript(SCHEMA)
        yield db
        await db.commit()


@asynccontextmanager
async def checkpoints() -> AsyncIterator[AsyncSqliteSaver]:
    if postgres.enabled():
        async with postgres.checkpoints() as saver:
            yield saver
        return
    CHECKPOINT_DB.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(CHECKPOINT_DB)) as saver:
        yield saver


async def queue_review(s: ITSupportState) -> None:
    async with store() as db:
        await db.execute("""INSERT INTO reviews
            (trace_id,conversation_id,requester,action,request) VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING""",
            (s["trace_id"], s["thread_id"], s["user_id"], s["selected"], s["sanitized_query"]))


async def decide_review(s: ITSupportState, reviewer: str, approved: bool) -> None:
    async with store() as db:
        changed = await db.execute("""UPDATE reviews SET reviewer=?, approved=?, decided_at=CURRENT_TIMESTAMP
            WHERE trace_id=? AND conversation_id=? AND requester=? AND action=? AND approved IS NULL""",
            (reviewer, int(approved), s["trace_id"], s["thread_id"], s["user_id"], s["selected"]))
        if changed.rowcount != 1:
            raise ValueError("Decision already recorded or request missing")


async def load_profile(user: str) -> dict:
    async with store() as db:
        await db.execute("INSERT INTO profiles(user) VALUES (?) ON CONFLICT DO NOTHING", (user,))
        profile = (await db.execute_fetchall("SELECT device FROM profiles WHERE user=?", (user,)))[0]
        rows = await db.execute_fetchall("""
            SELECT query,resolution,verified FROM episodes e WHERE user=?
            AND (verified=1 OR NOT EXISTS (SELECT 1 FROM feedback f
                WHERE f.trace=e.trace AND (f.rating<=2 OR f.correction IS NOT NULL)))
            ORDER BY verified DESC,rowid DESC LIMIT 20""", (user,))
        return {"device": profile["device"], "resolved": [dict(row) for row in rows]}


async def escalate(s: ITSupportState) -> str:
    payload = {"summary": s["sanitized_query"], "ticket": s["ticket_id"],
               "attempted_steps": s["attempted"], "errors": s["critiques"],
               "findings": [r["text"][:300] for r in s["tool_results"]]}
    async with store() as db:
        await db.execute("INSERT INTO escalations(id,trace,user,diagnostics) VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                         ("HELP-" + uuid4().hex[:12], s["trace_id"], s["user_id"], json.dumps(payload)))
        return (await db.execute_fetchall("SELECT id FROM escalations WHERE trace=?", (s["trace_id"],)))[0]["id"]


async def record(s: ITSupportState, metrics: dict) -> None:
    async with store() as db:
        await db.execute("INSERT INTO traces(id,user,thread,query,answer,metrics) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET answer=excluded.answer,metrics=excluded.metrics",
                         (s["trace_id"], s["user_id"], s["thread_id"], s["sanitized_query"],
                          s["final_response"], json.dumps(metrics)))
        if s["verified"] and s["status"] in ("completed", "fallback"):
            await db.execute("INSERT INTO episodes VALUES(?,?,?,?,0) ON CONFLICT DO NOTHING",
                             (s["trace_id"], s["user_id"], s["sanitized_query"], s["final_response"][:800]))
            for r in s["tool_results"]:
                if r["tool"] == "check_device_health" and not r["error"]:
                    await db.execute("UPDATE profiles SET device=? WHERE user=?", (r["text"], s["user_id"]))
