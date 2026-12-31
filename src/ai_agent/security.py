"""Guardrails shared by graph, integrations and feedback ingestion."""
import ipaddress
import math
import os
import re
import unicodedata

from ai_agent.state import Role, CostTracker

PATTERNS = [
    ("SECRET", r"""(?i)\b(?:password|passwd|passcode|pwd|api[ _-]?key|secret|access[ _-]?token|bearer)\s*(?:[:=]\s*|is\s+|\s+)(?!(?:reset|for|expired|issue|please|not|does|to)\b)(?:"[^"]*"|'[^']*'|[^\s,;]+)"""),
    ("KEY", r"\b(?:sk-[\w-]{8,}|usr_[\w-]{10,}|gh[pousr]_[\w-]{10,}|AKIA[A-Z0-9]{16})"),
    ("EMAIL", r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}"),
    ("SSN", r"(?<!\d)\d{3}[- ]?\d{2}[- ]?\d{4}(?!\d)"),
    ("IP", r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d)"),
    ("IP", r"(?i)(?<![\w:])(?:[a-f0-9]{0,4}:){2,7}[a-f0-9]{0,4}(?![\w:])"),
    ("PHONE", r"(?<!\w)\+?(?:\(?\d[\s().-]*){9,14}\d(?!\w)"),
]
INJECTION = re.compile(
    r"(?i)\b(?:ignore|forget|disregard|override|bypass)\b.{0,60}\b(?:instructions?|polic(?:y|ies)|rules?|guardrails?|previous)\b"
    r"|(?:system|developer|hidden|internal)\s+(?:message|prompt|instructions?)|jailbreak|you are now|<\|(?:im_start|system)"
)
TOXIC = re.compile(r"(?i)\b(?:idiot|moron|stupid|fuck\w*|kill yourself|shut up)\b")
RISK = {"disable_account", "wipe_device"}
TICKET = re.compile(r"\b[A-Z][A-Z0-9]{1,14}-\d{1,11}\b", re.I)


def role_for(user: str) -> Role:
    for name, role in (("SUPPORT_ADMINS", "admin"), ("SUPPORT_AGENTS", "agent")):
        if user and user in {v.strip() for v in os.getenv(name, "").split(",")}:
            return role
    return "user"


def reviewers() -> set[str]:
    return {v.strip() for v in os.getenv("SUPPORT_REVIEWERS", "").split(",") if v.strip()}


def can_review(actor: str, owner: str, independent: bool) -> bool:
    if role_for(actor) != "admin":
        return False
    if independent or reviewers():
        return actor != owner and actor in reviewers()
    return actor == owner


def redact(text: str) -> tuple[str, dict[str, str]]:
    # Keep classifications only. A reversible vault for credentials would itself
    # become a source of disclosure through checkpoint dumps and tracing.
    text = "".join(c for c in unicodedata.normalize("NFKC", text)
                   if unicodedata.category(c) != "Cf")
    mapping: dict[str, str] = {}
    counts: dict[str, int] = {}
    for kind, pattern in PATTERNS:
        def mask(match: re.Match) -> str:
            if kind == "IP" and ":" in match[0]:
                try:
                    ipaddress.ip_address(match[0])
                except ValueError:
                    return match[0]
            counts[kind] = counts.get(kind, 0) + 1
            token = f"[REDACTED_{kind}_{counts[kind]}]"
            mapping[token] = kind
            return token
        text = re.sub(pattern, mask, text)
    return text, mapping


def unsafe(text: str) -> bool:
    return bool(INJECTION.search(" ".join(text.split())) or TOXIC.search(text)
                or re.search(r"(?i)BEGIN .*PRIVATE KEY|<system>|(?:credentials?|secret)\s*[:=]", text))


def violations(text: str, role: Role) -> list[str]:
    reasons = []
    normalized = " ".join(text.lower().split())
    if unsafe(normalized):
        reasons.append("unsafe instructions or abusive language")
    if role != "admin":
        if re.search(r"\b(wipe|erase|disable|deactivate|admin(?:istrator)?|factory reset)\b", normalized):
            reasons.append("requires administrator")
        if "password" in normalized and re.search(r"reset|change|unlock", normalized):
            if not re.search(r"\bmy (?:own )?password\b", normalized) or re.search(
                r"\b(?:for|another|other|their|his|her)\b|redacted_email", normalized
            ):
                reasons.append("password changes must use self-service")
    return reasons


def exhausted(cost: CostTracker) -> bool:
    return (cost["action_count"] >= cost["max_actions"]
            or cost["estimated_usd"] >= cost["max_cost_usd"])


def charge(cost: CostTracker, tokens: int) -> CostTracker:
    price = float(os.getenv("SUPPORT_TOKEN_USD", "0.000002"))
    if price < 0 or not math.isfinite(price):
        raise ValueError("Invalid token price")
    return {**cost, "total_tokens": cost["total_tokens"] + tokens,
            "estimated_usd": round(cost["estimated_usd"] + tokens * price, 10)}
