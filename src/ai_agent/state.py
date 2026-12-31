"""Only sanitized turn data crosses the persistent graph boundary."""
from typing import Annotated, Literal, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

Role = Literal["user", "agent", "admin"]
Status = Literal["running", "completed", "fallback", "escalated", "blocked"]


class CostTracker(TypedDict):
    total_tokens: int
    estimated_usd: float
    action_count: int
    max_actions: int
    max_cost_usd: float


def budget(max_actions: int = 10, max_cost_usd: float = 0.50) -> CostTracker:
    return {"total_tokens": 0, "estimated_usd": 0.0, "action_count": 0,
            "max_actions": max_actions, "max_cost_usd": max_cost_usd}


class Result(TypedDict):
    exact_guide: NotRequired[bool]
    tool: str
    text: str
    sources: list[str]
    error: str
    ticket: dict | None


class Plan(TypedDict):
    goal: str
    tools: list[str]
    query: str


class ITSupportState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    trace_id: str
    thread_id: str
    ticket_id: str | None
    user_id: str
    user_role: Role
    original_query: str
    sanitized_query: str
    memory_context: dict
    plan: Plan
    tool_results: list[Result]
    selected: str
    approved_action: str | None
    attempted: list[str]
    critiques: list[str]
    retry_count: int
    max_retries: int
    cost_tracker: CostTracker
    policy_violations: list[str]
    pii_detected: bool
    redaction_map: dict[str, str]
    status: Status
    draft: str
    final_response: str
    verified: bool
    fallback_triggered: bool
    escalation_id: str | None
    intent: str
    ticket: dict | None
    sources: list[str]
    offline: bool
    started: float
    expected_tools: list[str]
