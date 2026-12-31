"""Read-only production integrations and explicitly simulated mutations."""
import asyncio
import os
import re
from collections.abc import Sequence

from ai_agent import agent, jira, postgres
from ai_agent.knowledge import KNOWLEDGE_DIR
from ai_agent.security import RISK, redact, unsafe
from ai_agent.state import ITSupportState, Result

KB = "search_knowledge_base"
LOOKUP = "check_ticket_status"
SIMULATED = {
    "reset_vpn_session": "Simulation: the VPN session was reset. Reconnect the VPN client.",
    "check_device_health": "Simulated device check: disk space and network adapter are healthy.",
    "disable_account": "Simulation only: account disable approved. No live account was changed.",
    "wipe_device": "Simulation only: device wipe approved. No live data was deleted.",
    "create_jira_ticket": "Simulated Jira request",
}


def select_tools(query: str, ticket: str | None) -> list[str]:
    q = query.lower()
    if re.search(r"\b(wipe|erase|factory reset)\b", q):
        return ["wipe_device"]
    if re.search(r"\b(disable|deactivate)\b", q):
        return ["disable_account"]
    if re.search(r"\b(create|open|file|raise)\b.{0,30}\b(jira|ticket|incident)\b", q):
        return ["create_jira_ticket"]
    if re.search(r"reset.{0,15}vpn|vpn session reset", q):
        return ["reset_vpn_session"]
    if re.search(r"device health|diagnos\w* (?:my )?(?:device|laptop)|health check", q):
        return ["check_device_health"]
    if ticket:
        return [LOOKUP, KB] if re.search(r"troubleshoot|how (?:to|can)|fix|steps|guide", q) else [LOOKUP]
    return [KB]


def lexical(query: str) -> tuple[str, list[str]]:
    words = set(re.findall(r"[a-z0-9]+", query.lower()))
    for path in sorted(KNOWLEDGE_DIR.rglob("*.md")):
        if path.stem.lower() in words:
            return path.read_text(encoding="utf-8")[:2500], [path.name]
    return "", []


def result(name: str, text: str = "", sources: Sequence[str] = (),
           ticket: dict | None = None, error: str = "") -> Result:
    clean = redact(text)[0]
    if unsafe(clean):
        clean, error = "", "Unsafe evidence discarded"
    return {"tool": name, "text": clean, "sources": [redact(x)[0] for x in sources],
            "ticket": ticket, "error": error}


async def execute(s: ITSupportState, name: str, query: str, approved: bool = False) -> Result:
    if (jira.enabled() or postgres.testing()) and name in SIMULATED:
        raise PermissionError("Requires human support")
    if name in RISK and (s["user_role"] != "admin" or not approved):
        raise PermissionError("Approval required")
    if name == LOOKUP:
        if postgres.testing():
            return result(name, "Ticket lookup is unavailable in guide test mode.")
        if jira.enabled():
            def lookup():
                with jira.connect(s["user_id"]) as desk:
                    return desk.summary(desk.get(s["ticket_id"]))
            ticket = await asyncio.to_thread(lookup)
        else:
            ticket = await agent.call_ticket_mcp(s["ticket_id"], s["user_id"])
        if not ticket:
            return result(name, "No accessible ticket found for this ID.")
        ticket = {k: redact(str(v))[0] for k, v in ticket.items()}
        return result(name, "{ticket_id}: {summary}. Status: {status}. Assigned team: {owner}.".format(**ticket),
                      ticket=ticket)
    if name == "verified_resolution":
        return result(name, s["memory_context"]["matched"])
    if name == "local_guide" or (name == KB and s["offline"]):
        text, sources = await asyncio.to_thread(lexical, query)
        return result(name, text, sources, error="" if text else "No matching local guide")
    if name == KB:
        if jira.enabled() or os.getenv("FAST_GUIDES") == "1":
            text, sources = await asyncio.to_thread(lexical, query)
            if text:
                return {**result(name, text, sources), "exact_guide": True}
        documents = await asyncio.to_thread(agent.search_knowledge, query, limit=4)
        return result(name, "\n".join(d.page_content for d in documents)[:3600],
                      list(dict.fromkeys(str(d.metadata.get("source", "guide")) for d in documents)),
                      error="" if documents else "No relevant evidence")
    if name not in SIMULATED:
        raise ValueError("Unsupported tool")
    text = SIMULATED[name]
    if name == "create_jira_ticket":
        text += " IT-" + s["trace_id"][:10]
    return result(name, text)
