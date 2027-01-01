"""Jira Service Management Cloud. Every call uses the signed-in user's Jira identity."""
import base64
import binascii
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from ai_agent.security import role_for
from ai_agent import postgres

router = APIRouter(prefix="/desk")
ROOT = "/rest/servicedeskapi"
ISSUE = "/rest/api/3/issue"
CATEGORIES = ("Hardware", "Software Access", "VPN & Network", "Password Reset")
PRIORITIES = ("Low", "Medium", "High", "Critical")
STATUSES = ("New", "Open", "In Progress", "Pending User", "Resolved", "Closed")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Account(Strict):
    email: str = Field(min_length=3)
    token: SecretStr = Field(min_length=12)
    account_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    department: str = ""
    location: str = ""


class Config(Strict):
    cloud_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$")
    site: str = Field(pattern=r"^https://[a-z0-9][a-z0-9-]*\.atlassian\.net$")
    project: str = Field(pattern=r"^[A-Z][A-Z0-9]{1,14}$")
    desk: str = Field(pattern=r"^\d+$")
    request_types: dict[str, str]
    accounts: dict[str, Account]
    status_map: dict[str, str] = {}
    priorities: dict[str, str] = {}
    fields: dict[str, str] = {}

    @model_validator(mode="after")
    def validate_config(self):
        if (set(self.request_types) != set(CATEGORIES)
                or len(set(self.request_types.values())) != len(CATEGORIES)
                or any(not v.isdigit() for v in self.request_types.values())
                or not self.accounts
                or len({a.account_id for a in self.accounts.values()}) != len(self.accounts)
                or any(v not in STATUSES for v in self.status_map.values())
                or any(k not in PRIORITIES for k in self.priorities)
                or any(not re.fullmatch(r"customfield_\d+", v) for v in self.fields.values())
                or set(self.fields) - {"asset_id", "software", "subcategory", "assigned_group", "type", "resolution_code", "sla_due_at"}):
            raise ValueError("Invalid Jira mappings")
        return self


def enabled() -> bool:
    return postgres.hosted_desk() or os.getenv("APP_ENV") == "production" or bool(os.getenv("JSM_CONFIG_FILE"))


def hosted_settings():
    data = json.loads(os.environ["RELAY_JIRA_CONFIG"])
    if not isinstance(data, dict) or not isinstance(data.get("accounts"), dict) or not data["accounts"]:
        raise ValueError("Invalid Jira settings")
    for user, account in data["accounts"].items():
        if (not re.fullmatch("[a-z][a-z0-9_]{0,47}", user)
                or not isinstance(account, dict) or "token" in account):
            raise ValueError("Invalid Jira identity")
    return data


def config() -> Config:
    try:
        if postgres.hosted_desk():
            data = hosted_settings()
            for user, account in data["accounts"].items():
                account["token"] = os.environ["JIRA_TOKEN_" + user.upper()].strip()
            cfg = Config.model_validate(data)
            if not cfg.cloud_id:
                raise ValueError("A cloud ID is required for scoped Jira tokens")
            return cfg
        return Config.model_validate_json(Path(os.environ["JSM_CONFIG_FILE"]).read_text(encoding="utf-8-sig"))
    except (OSError, KeyError, ValueError):
        raise HTTPException(503, "Jira is not configured. Contact the service administrator.") from None


def transport(cfg: Config, account: Account) -> httpx.Client:
    base = f"https://api.atlassian.com/ex/jira/{cfg.cloud_id}" if cfg.cloud_id else cfg.site
    return httpx.Client(base_url=base, auth=(account.email, account.token.get_secret_value()),
                        timeout=10, trust_env=False, follow_redirects=False, headers={"Accept": "application/json"})


class Upload(Strict):
    id: str
    filename: str = Field(pattern=r"^[^/\\:\x00-\x1f]{1,150}$")
    mime_type: Literal["text/plain", "image/png", "image/jpeg", "application/pdf"]
    url: str = Field(max_length=7_000_000)

    def decode(self) -> bytes:
        prefix = f"data:{self.mime_type};base64,"
        signatures = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff",
                      "application/pdf": b"%PDF-", "text/plain": b""}
        extensions = {"image/png": (".png",), "image/jpeg": (".jpg", ".jpeg"),
                      "application/pdf": (".pdf",), "text/plain": (".txt", ".log")}
        try:
            if not self.url.startswith(prefix) or not self.filename.lower().endswith(extensions[self.mime_type]):
                raise ValueError
            content = base64.b64decode(self.url[len(prefix):], validate=True)
            if not 0 < len(content) <= 5 * 1024**2 or not content.startswith(signatures[self.mime_type]):
                raise ValueError
            if self.mime_type == "text/plain":
                content.decode()
            return content
        except (ValueError, binascii.Error):
            raise HTTPException(422, "Invalid attachment format or size") from None


class NewRequest(Strict):
    subject: str = Field(min_length=1, max_length=150)
    description: str = Field(min_length=1, max_length=5000)
    category: Literal["Hardware", "Software Access", "VPN & Network", "Password Reset"]
    subcategory: str = Field(max_length=100)
    priority: Literal["Low", "Medium", "High", "Critical"]
    type: Literal["Incident", "Service Request", "Bug", "Change Request"]
    software: str | None = Field(default=None, max_length=150)
    asset_id: str | None = Field(default=None, max_length=150)
    requester: str | None = None
    attachments: list[Upload] = Field(default_factory=list, max_length=5)


class Comment(Strict):
    text: str = Field(max_length=10000)
    kind: Literal["Public Reply", "Internal Note"]
    files: list[Upload] = Field(default_factory=list, max_length=5)


class Update(Strict):
    status: str | None = None
    priority: str | None = None
    assignee: str | None = None
    tags: list[str] | None = Field(default=None, max_length=20)
    subcategory: str | None = None
    type: str | None = None
    assigned_group: str | None = None
    sla_due_at: str | None = None
    asset_id: str | None = None
    resolution_code: str | None = None


class Rating(Strict):
    score: int = Field(strict=True, ge=1, le=5)


def timestamp(value: dict | None) -> str:
    return (value or {}).get("iso8601", "")


class Desk:
    def __init__(self, cfg: Config, client: httpx.Client, user: str):
        self.cfg, self.client, self.user = cfg, client, user
        self.me = cfg.accounts[user]
        self.staff = role_for(user) in {"agent", "admin"}
        self.people = [self.me] + [a for k, a in cfg.accounts.items() if self.staff and k != user]
        staff_ids = {a.account_id for k, a in cfg.accounts.items() if role_for(k) != "user"}
        self.agents = [a for a in self.people if a.account_id in staff_ids]

    def call(self, method: str, path: str, **kwargs):
        try:
            response = self.client.request(method, path, **kwargs)
            if response.status_code == 401:
                raise HTTPException(502, "Jira authentication failed. Check the server-side account and token.")
            if response.status_code in (403, 404):
                raise HTTPException(404, "Request unavailable or access denied")
            if response.status_code == 429:
                raise HTTPException(429, "Jira is busy. Please try again later.")
            if response.status_code == 400:
                raise HTTPException(422, "Jira rejected this change. Check fields and workflow permissions.")
            response.raise_for_status()
            return response.json() if response.content else {}
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "Jira did not confirm the operation. Refresh before retrying.") from None

    def pages(self, path: str, **params):
        start = 0
        for _ in range(50):
            page = self.call("GET", path, params={**params, "start": start, "limit": 50})
            values = page["values"]
            yield from values
            if page.get("isLastPage", True) or not values:
                return
            start += len(values)
        raise HTTPException(503, "Narrow the Jira project scope before loading more results.")

    def valid(self, key: str) -> bool:
        return bool(re.fullmatch(self.cfg.project + r"-[1-9]\d{0,10}", key))

    def visible(self, row: dict) -> bool:
        return (self.valid(row["issueKey"]) and str(row["serviceDeskId"]) == self.cfg.desk
                and (self.staff or row.get("reporter", {}).get("accountId") == self.me.account_id))

    def get(self, key: str) -> dict:
        if self.valid(key):
            row = self.call("GET", f"{ROOT}/request/{key}")
            if row["issueKey"] == key and self.visible(row):
                return row
        raise HTTPException(404, "Ticket not found")

    def requests(self):
        for row in self.pages(ROOT + "/request", serviceDeskId=self.cfg.desk):
            if self.visible(row):
                yield row

    def normalized_status(self, name: str) -> str:
        return self.cfg.status_map.get(name, name)

    def summary(self, row: dict) -> dict:
        return {"ticket_id": row["issueKey"], "summary": row.get("summary", ""),
                "status": self.normalized_status(row["currentStatus"]["status"]), "owner": self.cfg.project}

    def workspace(self):
        rows = list(self.requests())
        details = {}
        # Batch platform fields for agents. Customers use only the portal API.
        if self.staff:
            for start in range(0, len(rows), 50):
                keys = [r["issueKey"] for r in rows[start:start+50]]
                params = {"jql": "key in (" + ",".join(keys) + ")", "maxResults": 50,
                          "fields": ["assignee", "priority", "updated", "labels", *self.cfg.fields.values()]}
                while True:
                    data = self.call("POST", "/rest/api/3/search/jql", json=params)
                    details.update({i["key"]: i["fields"] for i in data["issues"]})
                    if not data.get("nextPageToken"):
                        break
                    params["nextPageToken"] = data["nextPageToken"]
                if any(k not in details for k in keys):
                    raise HTTPException(502, "Jira issue data is incomplete. Refresh the queue.")
        tickets = []
        people = [a.model_dump(exclude={"token", "email"}) for a in self.people]
        agents = [{"name": a.name, "account_id": a.account_id} for a in self.agents]

        def index(items, person):
            account_id = person.get("accountId")
            for i, item in enumerate(items):
                if item["account_id"] == account_id:
                    return i
            items.append({"account_id": account_id, "name": person.get("displayName", "Unknown")})
            return len(items)-1

        for row in rows:
            key = row["issueKey"]
            values = {f["fieldId"]: f.get("value") for f in row.get("requestFieldValues", [])}
            fields = details.get(key, {})
            category = next((k for k, v in self.cfg.request_types.items() if v == str(row["requestTypeId"])), "Other")
            created = timestamp(row["createdDate"])
            current = row["currentStatus"]
            priority = (fields.get("priority") or {}).get("name", "")
            ticket = dict(ticket_id=key, subject=row["summary"], description=str(values.get("description") or ""),
                          category=category, status=self.normalized_status(current["status"]),
                          priority=next((k for k,v in self.cfg.priorities.items() if v == priority), priority),
                          requester_id=index(people, row["reporter"]),
                          assignee_id=index(agents, fields["assignee"]) if fields.get("assignee") else None,
                          created_at=created, updated_at=fields.get("updated") or timestamp(current.get("statusDate")) or created,
                          first_response_at=None, tags=fields.get("labels", []), asset_id=None, type="",
                          resolution_code=None, subcategory="", assigned_group=self.cfg.project,
                          sla_due_at="", events=[], attachments=[], csat_score=None,
                          link=f"{self.cfg.site}/browse/{key}" if self.staff else f"{self.cfg.site}/servicedesk/customer/portal/{self.cfg.desk}/{key}")
            for name, field in self.cfg.fields.items():
                value = fields.get(field, values.get(field))
                if isinstance(value, str):
                    ticket[name] = value
            tickets.append(ticket)
        return {"tickets": tickets, "people": people, "agents": agents, "staff": self.staff,
                "editable": ["priority", "status", "tags", "assignee_id", *self.cfg.fields]}

    def upload(self, files: list[Upload]) -> list[str]:
        if not files:
            return []
        parts = [("file", (f.filename, f.decode(), f.mime_type)) for f in files]
        result = self.call("POST", f"{ROOT}/servicedesk/{self.cfg.desk}/attachTemporaryFile",
                           files=parts, headers={"X-Atlassian-Token": "no-check", "X-ExperimentalApi": "opt-in"})
        return [v["temporaryAttachmentId"] for v in result["temporaryAttachments"]]

    def comment(self, key: str, text: str, public: bool, files: list[str]):
        if files:
            return self.call("POST", f"{ROOT}/request/{key}/attachment",
                             json={"public": public, "temporaryAttachmentIds": files, "additionalComment": {"body": text}})
        return self.call("POST", f"{ROOT}/request/{key}/comment", json={"public": public, "body": text})

    def create(self, data: NewRequest):
        if (data.category == "Hardware" and not data.asset_id) or (data.category == "Software Access" and not data.software):
            raise HTTPException(422, "Enter the asset ID or software name for this request.")
        fields = {"summary": data.subject, "description": data.description}
        for name in ("type", "subcategory", "software", "asset_id", "priority"):
            value = getattr(data, name)
            if value and name in self.cfg.fields:
                fields[self.cfg.fields[name]] = value
            elif value:
                fields["description"] += f"\n{name.replace('_',' ').title()}: {value}"
        body = {"serviceDeskId": self.cfg.desk, "requestTypeId": self.cfg.request_types[data.category],
                "requestFieldValues": fields}
        if data.requester and data.requester != self.me.account_id:
            if not self.staff or data.requester not in {a.account_id for a in self.people}:
                raise HTTPException(403, "Requester not allowed")
            body["raiseOnBehalfOf"] = data.requester
        files = self.upload(data.attachments)
        row = self.call("POST", ROOT + "/request", json=body)
        key = row["issueKey"]
        if not self.valid(key):
            raise HTTPException(502, "Check the configured Jira project before retrying.")
        if files:
            try:
                self.comment(key, "Files supplied with request", True, files)
            except HTTPException:
                return {"key": key, "warning": f"{key} created. Add the files again in a reply."}
        return {"key": key}


@contextmanager
def connect(user: str):
    if postgres.testing():
        raise HTTPException(403, "The guide demo cannot access Jira.")
    cfg = config()
    if user not in cfg.accounts:
        raise HTTPException(403, "No Jira account mapped to this user")
    with transport(cfg, cfg.accounts[user]) as client:
        desk = Desk(cfg, client, user)
        if postgres.hosted_desk():
            identity = desk.call("GET", "/rest/api/3/myself")
            if identity.get("accountId") != desk.me.account_id or not identity.get("active"):
                raise HTTPException(403, "The Jira account does not match your Relay login.")
        yield desk


@router.get("")
def workspace(request: Request):
    with connect(request.state.user) as desk:
        return desk.workspace()


@router.post("")
def create(data: NewRequest, request: Request):
    with connect(request.state.user) as desk:
        return desk.create(data)


@router.get("/{key}/events")
def events(key: str, request: Request):
    with connect(request.state.user) as desk:
        desk.get(key)
        rows = desk.pages(f"{ROOT}/request/{key}/comment")
        return [{"kind": "Public Reply" if row["public"] else "Internal Note",
                 "text": row["body"], "author": row["author"].get("displayName", "Jira user"),
                 "at": timestamp(row["created"])} for row in rows if row.get("public") is True or desk.staff]


@router.post("/{key}/comments")
def reply(key: str, data: Comment, request: Request):
    with connect(request.state.user) as desk:
        if data.kind == "Internal Note" and not desk.staff:
            raise HTTPException(403, "Staff only")
        if not data.text and not data.files:
            raise HTTPException(422, "Enter a reply or select a file")
        desk.get(key)
        desk.comment(key, data.text, data.kind == "Public Reply", desk.upload(data.files))
    return {"saved": True}


@router.post("/{key}/rating")
def rate(key: str, data: Rating, request: Request):
    with connect(request.state.user) as desk:
        row = desk.get(key)
        if (row["reporter"]["accountId"] != desk.me.account_id or
                desk.summary(row)["status"] not in ("Resolved", "Closed")):
            raise HTTPException(403, "Only the requester can rate a resolved ticket")
        desk.call("POST", f"{ROOT}/request/{key}/feedback", json={"type": "csat", "rating": data.score},
                  headers={"X-ExperimentalApi": "opt-in"})
    return {"saved": True}


@router.patch("/{key}")
def update(key: str, data: Update, request: Request):
    with connect(request.state.user) as desk:
        if not desk.staff:
            raise HTTPException(403, "Staff only")
        desk.get(key)
        changes = data.model_dump(exclude_unset=True)
        if len(changes) != 1:
            raise HTTPException(422, "Change one property at a time")
        name, value = next(iter(changes.items()))
        path = f"{ISSUE}/{key}"
        if name == "status":
            transitions = desk.call("GET", path + "/transitions")["transitions"]
            options = [t for t in transitions if desk.normalized_status(t["to"]["name"]) == value]
            if len(options) != 1 or value not in STATUSES:
                raise HTTPException(409, "Choose an available transition in Jira")
            desk.call("POST", path + "/transitions", json={"transition": {"id": options[0]["id"]}})
        else:
            if name == "assignee":
                if value is not None and value not in {a.account_id for a in desk.agents}:
                    raise HTTPException(422, "Select a configured agent")
                fields = {"assignee": {"accountId": value} if value else None}
            elif name == "priority" and value in PRIORITIES:
                fields = {"priority": {"name": desk.cfg.priorities.get(value, value)}}
            elif name == "tags" and value is not None:
                fields = {"labels": value}
            elif name in desk.cfg.fields:
                fields = {desk.cfg.fields[name]: value}
            else:
                raise HTTPException(422, "Property is managed by Jira")
            desk.call("PUT", path, json={"fields": fields})
    return {"saved": True}
