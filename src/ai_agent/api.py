import asyncio
import logging
import os
import sqlite3
import tempfile
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from pathlib import Path

import httpx
from ai_agent.provider import provider_options
from ai_agent import postgres
from ai_agent.settings import CHAT_SLOTS, CHAT_TIMEOUT, DATA_DIR
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers

from ai_agent.access import authenticate, database
from ai_agent.evals import Feedback, ingest
from ai_agent.graph import PendingConflict, build_graph
from ai_agent.security import reviewers, role_for
from ai_agent.memory import store, checkpoints
from ai_agent.agent import conversation_messages, list_conversations, run_agent
from ai_agent.tickets import get_ticket, list_tickets
from ai_agent import jira

PRODUCTION = postgres.hosted_desk() or os.getenv("APP_ENV") == "production"
app = FastAPI(title="IT Support Agent", openapi_url=None if PRODUCTION or postgres.testing() else "/openapi.json")
app.include_router(jira.router)
STATIC_DIR = Path(__file__).parent / "static"
MAX_BODY = 16384
workers = ThreadPoolExecutor(max_workers=CHAT_SLOTS)
capacity = BoundedSemaphore(CHAT_SLOTS)
logger = logging.getLogger(__name__)


class ApiBoundary:
    def __init__(self, app):
        self.app = app
        self.failures = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        original_send = send

        async def protected_send(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).extend([
                    (b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"), (b"cache-control", b"private, no-store")])
            await original_send(message)

        send = protected_send
        public = {"/", "/health", "/ready"}
        if not PRODUCTION and not postgres.testing():
            public.update({"/docs", "/openapi.json", "/redoc", "/docs/oauth2-redirect"})
        if scope["path"] not in public | {"/app.js", "/app.css", "/assistant", "/assistant.js", "/assistant.css"}:
            ip = headers.get("x-relay-client") if PRODUCTION and not postgres.hosted_desk() else None
            ip = ip or (scope.get("client") or ("local",))[0]
            start, failures = self.failures.get(ip, (time.monotonic(), 0))
            if time.monotonic() - start >= 60:
                start, failures = time.monotonic(), 0
            if failures >= 30:
                return await JSONResponse({"detail":"Too many authentication failures"}, 429,
                    headers={"Retry-After":"60"})(scope, receive, send)
            scheme, _, token = headers.get("authorization", "").partition(" ")
            user, limited = await run_in_threadpool(authenticate, token if scheme.lower() == "bearer" else "")
            if not user:
                self.failures[ip] = start, failures + 1
                if len(self.failures) > 4096:
                    self.failures.popitem(last=False)
                return await JSONResponse({"detail":"A valid user token is required"}, 401,
                    headers={"WWW-Authenticate":"Bearer"})(scope, receive, send)
            if limited:
                return await JSONResponse({"detail":"Request limit reached"}, 429,
                    headers={"Retry-After":"60"})(scope, receive, send)
            scope.setdefault("state", {})["user"] = user
        # Enforce the limit on actual bytes, including requests without Content-Length.
        body = bytearray()
        while True:
            part = await receive()
            if part["type"] == "http.disconnect":
                return
            chunk = part.get("body", b"")
            upload = scope["method"] == "POST" and (scope["path"] == "/desk" or
                      (scope["path"].startswith("/desk/") and scope["path"].endswith("/comments")))
            if len(body) + len(chunk) > (36 * 1024**2 if upload else MAX_BODY):
                return await JSONResponse({"detail":"Request too large"}, 413)(scope, receive, send)
            body.extend(chunk)
            if not part.get("more_body"):
                break
        delivered = False
        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type":"http.request", "body":bytes(body), "more_body":False}
        await self.app(scope, replay, send)


app.add_middleware(ApiBoundary)
if origin := os.getenv("FRONTEND_ORIGIN"):
    from urllib.parse import urlsplit
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname or origin != "https://" + parsed.hostname or "*" in origin:
        raise ValueError("FRONTEND_ORIGIN must be one exact HTTPS origin")
    app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_methods=["GET", "POST", "PATCH"],
                       allow_headers=["Authorization", "Content-Type"], max_age=600)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse({"detail":"Invalid request. Check the message and identifiers."}, 422)


@app.exception_handler(Exception)
async def server_error(request, exc):
    return JSONResponse({"detail":"The service could not complete this request."}, 500)


class ChatRequest(BaseModel):
    ticket_id: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9]{1,14}-\d+$", max_length=32)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None


class ChatResponse(BaseModel):
    trace_id: str
    status: str
    retry_count: int
    cost_tracker: dict
    approval_required: dict | None
    escalation_id: str | None
    reply: str
    sources: list[str]
    ticket: dict | None
    conversation_id: UUID
    intent: str


class ConversationMessage(BaseModel):
    role: str
    content: str
    trace_id: str | None = None


class ConversationHistory(BaseModel):
    conversation_id: UUID
    messages: list[ConversationMessage]
    approval_required: dict | None = None


class ConversationSummary(BaseModel):
    conversation_id: UUID
    title: str
    updated_at: str



@app.get("/", include_in_schema=False)
def home():
    if postgres.testing():
        return assistant()
    if jira.enabled():
        return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8").replace(
            "<head>", '<head><meta name="relay-live" content="true">'))
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/assistant", include_in_schema=False)
def assistant():
    if postgres.testing():
        template = (STATIC_DIR / "assistant.html").read_text(encoding="utf8")
        return HTMLResponse(template.replace("<head>", '<head><meta name="guide-test" content="true">'))
    return FileResponse(STATIC_DIR / "assistant.html")


@app.get("/assistant.js", include_in_schema=False)
def assistant_script():
    return FileResponse(STATIC_DIR / "assistant.js", media_type="application/javascript")


@app.get("/assistant.css", include_in_schema=False)
def assistant_styles():
    return FileResponse(STATIC_DIR / "assistant.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
def javascript():
    return FileResponse(STATIC_DIR / "app.js", media_type="application/javascript")


@app.get("/app.css", include_in_schema=False)
def stylesheet():
    return FileResponse(STATIC_DIR / "app.css", media_type="text/css")


@app.get("/health")
def health():
    return {"status":"ok"}


@app.get("/ready")
def readiness():
    try:
        if jira.enabled() and not postgres.hosted_desk():
            jira.config()
        if postgres.enabled():
            with database() as db:
                db.execute('SELECT 1 FROM tokens LIMIT 1')
            if postgres.hosted_desk():
                from ai_agent.access import personal_login
                try:
                    cfg = jira.config()
                except HTTPException:
                    return JSONResponse({"status": "pending", "mode": "jira-configuration"}, 503)
                if any(personal_login(os.getenv("RELAY_LOGIN_" + user.upper(), "")) != user
                       for user in cfg.accounts):
                    return JSONResponse({"status": "pending", "mode": "login-configuration"}, 503)
                return {"status": "ready", "mode": "jira-guides", "jira": "checked at sign-in"}
            if postgres.testing():
                if len(os.getenv("RELAY_GUIDE_TOKEN", "")) < 40:
                    raise ValueError("Missing test token")
                return {'status': 'ready', 'mode': 'guides-only'}
        # Exercise SQLite writes in the actual data volume.
        with tempfile.TemporaryDirectory(dir=DATA_DIR) as probe:
            with sqlite3.connect(Path(probe) / "probe.db") as db:
                db.execute("CREATE TABLE probe (id INTEGER)")
            db.close()
        options = provider_options()
        response = httpx.get(options["base_url"].rstrip("/") + "/api/tags",
                             headers=options["client_kwargs"]["headers"], timeout=2)
        response.raise_for_status()
        installed = {item["name"] for item in response.json()["models"]}
        for var, default in [("OLLAMA_CHAT_MODEL", "qwen3.5:9b"),
                             ("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")]:
            name = os.getenv(var, default)
            if name not in installed and name + ":latest" not in installed:
                raise ValueError("model unavailable")
    except Exception:
        raise HTTPException(503, "Service dependencies unavailable") from None
    return {"status": "ready"}


@app.get("/auth/status")
def status(request: Request):
    user = request.state.user
    return {"authenticated": True, "reviewer": role_for(user) == "admin" and user in reviewers()}


@app.get("/reviews")
async def review_inbox(request: Request):
    actor = request.state.user
    if actor not in reviewers() or role_for(actor) != "admin":
        raise HTTPException(403, "Designated reviewer required")
    async with store() as db:
        rows = await db.execute_fetchall("""SELECT trace_id, conversation_id, requester, action, request, created_at, reviewer, approved, decided_at FROM reviews
            WHERE requester<>? AND approved IS NULL ORDER BY rowid""", (actor,))
    return [dict(row) for row in rows]


@app.get("/reviews/{trace_id}")
async def review_record(trace_id: str, request: Request):
    async with store() as db:
        rows = await db.execute_fetchall(
            "SELECT trace_id, conversation_id, requester, action, request, created_at, reviewer, approved, decided_at FROM reviews WHERE trace_id=? AND (requester=? OR reviewer=?)",
            (trace_id, request.state.user, request.state.user))
    if not rows:
        raise HTTPException(404, "Review not found")
    row = dict(rows[0])
    if row["approved"] is not None:
        row["approved"] = bool(row["approved"])
    return row


def check_owner(chat_id, user):
    with database() as db:
        if not db.execute("SELECT 1 FROM chats WHERE id=? AND user=?", (str(chat_id), user)).fetchone():
            raise HTTPException(404, "Conversation not found")


@app.get("/conversations/{conversation_id}", response_model=ConversationHistory)
async def read_conversation(conversation_id: UUID, request: Request):
    await run_in_threadpool(check_owner, conversation_id, request.state.user)
    async with checkpoints() as saver:
        snapshot = await build_graph(saver).aget_state({"configurable": {"thread_id": str(conversation_id)}})
    return {"conversation_id": conversation_id, "messages": conversation_messages(snapshot.values.get("messages", [])),
            "approval_required": snapshot.interrupts[0].value if snapshot.interrupts else None}


@app.get("/conversations", response_model=list[ConversationSummary])
def read_conversations(request: Request):
    with database() as db:
        ids = db.execute("SELECT id FROM chats WHERE user=?", (request.state.user,)).fetchall()
    return list_conversations([row[0] for row in ids])


@app.get("/tickets")
def queue(request: Request):
    user = request.state.user
    if jira.enabled():
        with jira.connect(user) as desk:
            tickets = [desk.summary(row) for row in desk.requests()]
    else:
        tickets = list_tickets(user)
    with database() as db:
        threads = dict(db.execute("SELECT ticket_id, chat_id FROM ticket_chats WHERE user=?", (user,)))
    return [dict(ticket, conversation_id=threads.get(ticket["ticket_id"])) for ticket in tickets]


def ticket_thread(user: str, ticket_id: str):
    if jira.enabled():
        with jira.connect(user) as desk:
            desk.get(ticket_id)
    elif not get_ticket(ticket_id, user):
        raise HTTPException(404, "Ticket not found")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT chat_id FROM ticket_chats WHERE user=? AND ticket_id=?", (user, ticket_id)).fetchone()
        if row:
            return row[0]
        cid = str(uuid4())
        db.execute("INSERT INTO chats VALUES (?,?)", (cid, user))
        db.execute("INSERT INTO ticket_chats VALUES (?,?,?)", (user, ticket_id, cid))
        return cid


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    trace_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    approved: bool


@app.post("/feedback")
async def feedback(payload: Feedback, request: Request):
    try:
        return await ingest(payload, request.state.user)
    except LookupError:
        raise HTTPException(404, "Trace not found") from None
    except PermissionError:
        raise HTTPException(403, "Staff role required") from None
    except ValueError:
        raise HTTPException(422, "Correction rejected") from None


@app.get("/escalations")
async def escalations(request: Request):
    import json
    if role_for(request.state.user) not in ("admin", "agent"):
        raise HTTPException(403, "Staff role required")
    async with store() as db:
        rows = await db.execute_fetchall("SELECT id, trace, user, diagnostics, created FROM escalations ORDER BY rowid DESC LIMIT 100")
    return [{**dict(row), "diagnostics": json.loads(row["diagnostics"])} for row in rows]


def perform_chat(payload: ChatRequest, user: str, decision: Approval | None = None,
                 reviewer: str | None = None):
    cid = payload.conversation_id
    if payload.ticket_id:
        if cid:
            raise HTTPException(422, "Choose a ticket or a conversation")
        cid = ticket_thread(user, payload.ticket_id)
    elif cid is None:
        cid = uuid4()
        with database() as db:
            db.execute("INSERT INTO chats VALUES (?,?)", (str(cid), user))
    else:
        check_owner(cid, user)
    try:
        if decision:
            return run_agent("", str(cid), user, approval=(decision.trace_id, decision.approved), reviewer=reviewer)
        return run_agent(payload.message, str(cid), user, payload.ticket_id)
    except PendingConflict:
        raise HTTPException(409, "Conversation busy, awaiting approval or decision expired") from None
    except PermissionError:
        raise HTTPException(403, "A different designated reviewer must decide this request") from None
    except Exception:
        raise HTTPException(503, "The agent is temporarily unavailable") from None


@app.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request):
    return await dispatch(payload, request.state.user)


@app.post("/conversations/{conversation_id}/approval", response_model=ChatResponse)
async def approve(conversation_id: UUID, payload: Approval, request: Request):
    actor = request.state.user
    if role_for(actor) != "admin":
        raise HTTPException(403, "Administrator role required")
    owner = actor
    if reviewers():
        if actor not in reviewers():
            raise HTTPException(403, "Designated reviewer required")
        async with store() as db:
            rows = await db.execute_fetchall("""SELECT requester FROM reviews
                WHERE conversation_id=? AND trace_id=? AND approved IS NULL""",
                (str(conversation_id), payload.trace_id))
        if not rows:
            raise HTTPException(409, "Review no longer pending")
        owner = rows[0]["requester"]
        if owner == actor:
            raise HTTPException(403, "Self-review is disabled")
    return await dispatch(ChatRequest(message="Approval", conversation_id=conversation_id),
                          owner, payload, actor)


async def dispatch(*args):
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Agent is busy. Try again shortly.", headers={"Retry-After": "5"})
    try:
        work = workers.submit(perform_chat, *args)
    except BaseException:
        capacity.release()
        raise
    # A slow worker owns its slot until it exits, even after a client timeout.
    work.add_done_callback(lambda future: capacity.release())
    future = asyncio.wrap_future(work)
    try:
        return await asyncio.wait_for(future, timeout=CHAT_TIMEOUT)
    except asyncio.TimeoutError:
        logger.warning("Chat deadline exceeded")
        raise HTTPException(504, "The agent took too long to respond") from None


@app.get("/tickets/{ticket_id}")
def read_ticket(ticket_id: str, request: Request):
    if jira.enabled():
        with jira.connect(request.state.user) as desk:
            return desk.summary(desk.get(ticket_id))
    ticket = get_ticket(ticket_id, request.state.user)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    return ticket
