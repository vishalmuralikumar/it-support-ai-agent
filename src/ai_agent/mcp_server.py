from mcp.server import MCPServer
from typing import Any
import os

from ai_agent.tickets import get_ticket


mcp = MCPServer("IT Support Ticket Tools")


@mcp.tool()
def lookup_ticket(ticket_id: str) -> dict[str, Any]:
    """Look up a fictional support ticket by its ID."""
    ticket = get_ticket(ticket_id, os.environ.get("AGENT_TICKET_USER", ""))

    if ticket is None:
        return {
            "found": False,
            "ticket_id": ticket_id.upper(),
            "message": "No matching sample ticket was found.",
        }

    return {
        "found": True,
        "ticket": ticket,
    }


if __name__ == "__main__":
    mcp.run()