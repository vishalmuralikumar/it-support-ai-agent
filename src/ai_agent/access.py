"""Server-side user tokens, request quotas and chat ownership."""
import argparse
import hashlib
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager, closing
from ai_agent.settings import DATA_DIR
from ai_agent import postgres
from psycopg import IntegrityError as PgIntegrityError

DB = DATA_DIR / "access.sqlite"
RPM = int(os.environ.get("REQUESTS_PER_MINUTE", "30"))
if RPM < 1:
    raise ValueError("REQUESTS_PER_MINUTE must be positive")


@contextmanager
def database():
    if postgres.enabled():
        with postgres.access() as db:
            yield db
        return
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tokens (digest TEXT PRIMARY KEY, user TEXT UNIQUE NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS hits (user TEXT, at REAL)")
        db.execute("CREATE INDEX IF NOT EXISTS hit_time ON hits(at)")
        db.execute("CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, user TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS ticket_chats (
            user TEXT NOT NULL, ticket_id TEXT NOT NULL, chat_id TEXT UNIQUE NOT NULL,
            PRIMARY KEY (user, ticket_id))""")
        yield db


def authenticate(token):
    guide = postgres.testing()
    if guide:
        expected = os.getenv("RELAY_GUIDE_TOKEN", "")
        if len(expected) < 40 or not secrets.compare_digest(token.encode(), expected.encode()):
            return None, False
    elif not re.fullmatch(r"usr_[A-Za-z0-9_-]{43}", token):
        return None, False
    digest = hashlib.sha256(token.encode()).hexdigest()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = ("guide-tester",) if guide else db.execute("SELECT user FROM tokens WHERE digest=?", (digest,)).fetchone()
        if not row:
            return None, False
        user = row[0]
        now = time.time()
        db.execute("DELETE FROM hits WHERE at <= ?", (now - 60,))
        count = db.execute("SELECT count(*) FROM hits WHERE user=?", (user,)).fetchone()[0]
        if count >= RPM:
            return user, True
        db.execute("INSERT INTO hits VALUES (?,?)", (user, now))
        return user, False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["create", "revoke"])
    parser.add_argument("user")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_.@-]{1,80}", args.user):
        parser.error("Use a user ID of 1 to 80 letters, digits or _.@-")
    with database() as db:
        if args.action == "revoke":
            db.execute("DELETE FROM tokens WHERE user=?", (args.user,))
            return
        token = "usr_" + secrets.token_urlsafe(32)
        try:
            db.execute("INSERT INTO tokens VALUES (?,?)", (hashlib.sha256(token.encode()).hexdigest(), args.user))
        except (sqlite3.IntegrityError, PgIntegrityError):
            parser.error("This user already has a token. Revoke it before issuing another.")
    print(token)


if __name__ == "__main__":
    main()
