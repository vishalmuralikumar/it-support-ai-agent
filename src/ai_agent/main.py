"""Run deterministic examples without Ollama or changes to the deployment."""
import asyncio
import json
from uuid import uuid4

from ai_agent.graph import run


async def main() -> None:
    user = "example-" + uuid4().hex
    thread = str(uuid4())
    for query in ("Help troubleshoot VPN", "Check device health for test@example.org at 192.0.2.1",
                  "Printer fuser is making a grinding sound"):
        result = await run(query, thread, user, offline=True)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
