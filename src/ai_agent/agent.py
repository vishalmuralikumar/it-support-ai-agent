"""Existing synchronous CLI/API adapter to the asynchronous support graph."""
import asyncio
import os
import sys
import anyio
import httpx
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.sqlite import SqliteSaver
from ai_agent import postgres
from mcp import Client, StdioServerParameters

from ai_agent.knowledge import search_knowledge
from ai_agent.memory import CHECKPOINT_DB
from ai_agent.provider import provider_options
from ai_agent.settings import DATA_DIR

def chat_model() -> ChatOllama:
    # Each worker owns a separate event loop. Never reuse a connection across loops.
    return ChatOllama(
        model=os.getenv("OLLAMA_CHAT_MODEL", "qwen3.5:9b"),
        **provider_options(),
        async_client_kwargs={"limits": httpx.Limits(max_keepalive_connections=0)},
        temperature=0,
        reasoning=False,
        keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
        num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "4096")),
        num_predict=int(os.getenv("OLLAMA_NUM_PREDICT", "256")),
    )


async def call_ticket_mcp(ticket_id: str, user: str) -> dict | None:
    server = StdioServerParameters(
        command=sys.executable,
        env={"AGENT_TICKET_USER": user, "AGENT_DATA_DIR": str(DATA_DIR)},
        args=["-m", "ai_agent.mcp_server"],
    )

    with anyio.fail_after(30):
        async with Client(server) as client:
            result = await client.call_tool(
                "lookup_ticket",
                {"ticket_id": ticket_id},
            )

            if result.is_error:
                raise RuntimeError("MCP ticket lookup failed")

            payload = result.structured_content
            if not isinstance(payload, dict) or not payload.get("found"):
                return None

            ticket = payload.get("ticket")
            return ticket if isinstance(ticket, dict) else None



def run_agent(question: str, conversation_id: str, user: str, selected_ticket: str | None = None,
              approval: tuple[str, bool] | None = None, reviewer: str | None = None) -> dict:
    from ai_agent.graph import run
    return asyncio.run(run(question, conversation_id, user, selected_ticket, approval=approval, reviewer=reviewer,
                           offline=postgres.testing() or postgres.hosted_desk()))


def snapshot_for(thread: str):
    if postgres.enabled():
        with postgres.snapshots() as saver:
            return saver.get({'configurable': {'thread_id': thread}})
    with SqliteSaver.from_conn_string(str(CHECKPOINT_DB)) as saver:
        return saver.get({"configurable": {"thread_id": thread}})


def get_conversation(conversation_id: str) -> list[dict[str, str]]:
    snapshot = snapshot_for(conversation_id)
    return conversation_messages(snapshot["channel_values"].get("messages", []) if snapshot else [])


def conversation_messages(messages: list[AnyMessage]) -> list[dict[str, str]]:
    history: list[dict[str, str]] = []
    for message in messages[-100:]:
        if isinstance(message, HumanMessage):
            history.append({"role": "user", "content": str(message.content)})
        elif isinstance(message, AIMessage):
            item = {"role": "assistant", "content": str(message.content)}
            if trace_id := message.additional_kwargs.get("trace_id"):
                item["trace_id"] = trace_id
            history.append(item)
    return history


def list_conversations(thread_ids: list[str]) -> list[dict[str, str]]:
    conversations: list[dict[str, str]] = []
    for thread_id in thread_ids:
        snapshot = snapshot_for(thread_id)
        updated_at = snapshot["ts"] if snapshot else None
        if not updated_at:
            continue
        history = conversation_messages(snapshot["channel_values"].get("messages", []))
        first_user_message = next(
            (item["content"] for item in history if item["role"] == "user"),
            "",
        )
        if not first_user_message:
            continue

        conversations.append(
            {
                "conversation_id": thread_id,
                "title": first_user_message[:80],
                "updated_at": updated_at,
            }
        )

    conversations.sort(key=lambda item: item["updated_at"], reverse=True)
    return conversations
