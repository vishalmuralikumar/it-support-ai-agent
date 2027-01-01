"""PostgreSQL session connections. Only application SQL goes through the adapters."""
import os
import re
from contextlib import contextmanager, asynccontextmanager
from threading import Lock

import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver


def hosted_desk():
    # Even a malformed config must disable the shared test identity.
    return "RELAY_JIRA_CONFIG" in os.environ


def testing():
    return os.getenv("APP_ENV") == "guide-test" and not hosted_desk()


def enabled():
    return hosted_desk() or testing() or bool(os.getenv("RELAY_DATABASE_URL"))


def options():
    url = os.environ.get("RELAY_DATABASE_URL")
    if not url:
        raise RuntimeError("Missing RELAY_DATABASE_URL")
    args = dict(conninfo=url, connect_timeout=8, prepare_threshold=None)
    if hosted_desk() or testing() or os.getenv("APP_ENV") == "production":
        args["sslmode"] = "require"
    return args


def sql(statement):
    # The existing SQLite schema uses the PostgreSQL keyword user as a column.
    if statement == "BEGIN IMMEDIATE":
        return "SELECT pg_advisory_xact_lock(798142)"
    return re.sub(r"\buser\b", '"user"', statement.replace("?", "%s"))


_lock = Lock()
_initialized = False


def initialize():
    global _initialized
    from ai_agent.memory import SCHEMA
    with _lock:
        if _initialized:
            return
        with psycopg.connect(**options(), autocommit=True, row_factory=dict_row) as conn:
            conn.execute("SELECT pg_advisory_lock(798143)")
            conn.execute("CREATE SCHEMA IF NOT EXISTS relay_private")
            conn.execute("REVOKE ALL ON SCHEMA relay_private FROM PUBLIC")
            conn.execute("SET search_path TO relay_private")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tokens(digest TEXT PRIMARY KEY, "user" TEXT UNIQUE NOT NULL);
                CREATE TABLE IF NOT EXISTS hits("user" TEXT, at DOUBLE PRECISION);
                CREATE INDEX IF NOT EXISTS hit_time ON hits(at);
                CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, "user" TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ticket_chats(
                    "user" TEXT NOT NULL, ticket_id TEXT NOT NULL, chat_id TEXT UNIQUE NOT NULL,
                    PRIMARY KEY ("user", ticket_id));
            """)
            schema = SCHEMA.replace("TEXT DEFAULT CURRENT_TIMESTAMP", "TEXT DEFAULT CURRENT_TIMESTAMP::text")
            conn.execute(sql(schema.replace("PRIMARY KEY(trace, verified)", "rowid BIGSERIAL, PRIMARY KEY(trace, verified)")))
            for table in ("reviews", "escalations"):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS rowid BIGSERIAL")
            PostgresSaver(conn).setup()
            conn.execute("SELECT pg_advisory_unlock(798143)")
        _initialized = True


class Access:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, query, params=()):
        return self.conn.execute(sql(query), params)


class Store:
    def __init__(self, conn):
        self.conn = conn

    async def execute(self, query, params=()):
        return await self.conn.execute(sql(query), params)

    async def execute_fetchall(self, query, params=()):
        return await (await self.execute(query, params)).fetchall()


@contextmanager
def access():
    initialize()
    with psycopg.connect(**options()) as conn:
        conn.execute("SET LOCAL search_path TO relay_private")
        yield Access(conn)


@contextmanager
def snapshots():
    initialize()
    with psycopg.connect(**options(), autocommit=True, row_factory=dict_row) as conn:
        conn.execute("SET search_path TO relay_private")
        yield PostgresSaver(conn)


@asynccontextmanager
async def session(autocommit):
    import asyncio
    await asyncio.to_thread(initialize)
    async with await psycopg.AsyncConnection.connect(
        **options(), autocommit=autocommit, row_factory=dict_row
    ) as conn:
        await conn.execute("SET search_path TO relay_private")
        yield conn


@asynccontextmanager
async def store():
    async with session(False) as conn:
        yield Store(conn)


@asynccontextmanager
async def checkpoints():
    async with session(True) as conn:
        yield AsyncPostgresSaver(conn)
