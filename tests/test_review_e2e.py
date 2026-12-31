"""Real HTTP, bearer authentication, SQLite checkpoints and simulated IT tools."""
import json
import os
import subprocess
import socket
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn

from ai_agent import access, agent, api, memory, tickets


@contextmanager
def serve():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(api.app, log_config=None, access_log=False,
                                               loop="asyncio", lifespan="off"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not worker.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("Test server failed to start")
                time.sleep(.02)
            with httpx.Client(base_url=f"http://127.0.0.1:{sock.getsockname()[1]}",
                              trust_env=False, timeout=30) as client:
                yield client
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            if worker.is_alive():
                raise RuntimeError("Test server failed to stop")


def issue_token(user):
    output = StringIO()
    with patch("sys.argv", ["access", "create", user]), redirect_stdout(output):
        access.main()
    return {"Authorization": "Bearer " + output.getvalue().strip()}


class ReviewerJourney(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.enterContext(patch.object(access, "DB", folder / "access.sqlite"))
        self.enterContext(patch.object(memory, "STORE", folder / "support.sqlite"))
        self.enterContext(patch.object(memory, "CHECKPOINT_DB", folder / "checkpoints.sqlite"))
        self.enterContext(patch.object(agent, "CHECKPOINT_DB", memory.CHECKPOINT_DB))
        self.enterContext(patch.object(tickets, "DB_PATH", folder / "tickets.db"))
        self.enterContext(patch.dict(os.environ, SUPPORT_ADMINS="initiator,reviewer,other",
                                     SUPPORT_REVIEWERS="initiator,reviewer"))
        self.owner = issue_token("initiator")
        self.reviewer = issue_token("reviewer")
        self.other = issue_token("other")

    @unittest.skipUnless(os.getenv("RUN_REVIEW_BROWSER") == "1", "Optional Playwright browser journey")
    def test_browser_handoff(self):
        with serve() as client:
            data = {"url": str(client.base_url.join("/assistant")),
                    "owner": self.owner["Authorization"].removeprefix("Bearer "),
                    "reviewer": self.reviewer["Authorization"].removeprefix("Bearer ")}
            script = Path(__file__).resolve().parents[1] / "frontend" / "review-e2e.mjs"
            subprocess.run(["node", str(script)], input=json.dumps(data), text=True, check=True, timeout=90)

    def test_receive_and_record_decisions(self):
        cases = [("Wipe device LT-123 for demo@example.org", "wipe_device", True),
                 ("Disable account for demo@example.org", "disable_account", False)]
        traces = []
        with serve() as client:
            for question, action, approved in cases:
                response = client.post("/chat", json={"message": question}, headers=self.owner)
                response.raise_for_status()
                paused = response.json()
                self.assertEqual(paused["status"], "running")
                self.assertEqual(paused["approval_required"]["action"], action)
                traces.append(paused["trace_id"])
            self.assertEqual(client.get("/reviews").status_code, 401)
            self.assertEqual(client.get("/reviews", headers=self.other).status_code, 403)
            self.assertEqual(client.get("/reviews", headers=self.owner).json(), [])

        # The reviewer discovers pending work from their own inbox, without receiving
        # a conversation ID, trace ID or token from the requesting client.
        with serve() as client:
            inbox = client.get("/reviews", headers=self.reviewer)
            inbox.raise_for_status()
            self.assertNotIn("demo@example.org", inbox.text)
            self.assertIn("[REDACTED_EMAIL_1]", inbox.text)
            self.assertEqual([x["trace_id"] for x in inbox.json()], traces)
            for item, (_, action, approved) in zip(inbox.json(), cases, strict=True):
                self.assertEqual(item["action"], action)
                self.assertIsNone(item["decided_at"])
                chat = "/conversations/" + item["conversation_id"]
                self.assertEqual(client.get(chat, headers=self.reviewer).status_code, 404)
                self.assertEqual(len(client.get(chat, headers=self.owner).json()["messages"]), 1)
                path = chat + "/approval"
                payload = {"trace_id": item["trace_id"], "approved": approved}
                for unauthorized in (self.owner, self.other):
                    self.assertEqual(client.post(path, headers=unauthorized, json=payload).status_code, 403)
                decision = client.post(path, headers=self.reviewer, json=payload)
                decision.raise_for_status()
                self.assertEqual(decision.json()["status"], "completed" if approved else "blocked")
                self.assertEqual(decision.json()["trace_id"], item["trace_id"])
                payload["approved"] = not approved
                self.assertEqual(client.post(path, headers=self.reviewer, json=payload).status_code, 409)
            self.assertEqual(client.get("/reviews", headers=self.reviewer).json(), [])

        with serve() as client:
            for trace, (_, action, approved) in zip(traces, cases, strict=True):
                path = "/reviews/" + trace
                record = client.get(path, headers=self.owner).json()
                self.assertEqual(record, client.get(path, headers=self.reviewer).json())
                self.assertEqual(client.get(path, headers=self.other).status_code, 404)
                self.assertEqual(record["reviewer"], "reviewer")
                self.assertEqual(record["requester"], "initiator")
                self.assertEqual(record["action"], action)
                self.assertIs(record["approved"], approved)
                self.assertTrue(record["decided_at"])
                chat = client.get("/conversations/" + record["conversation_id"], headers=self.owner).json()
                self.assertIsNone(chat["approval_required"])
                self.assertEqual(len(chat["messages"]), 2)
                reply = chat["messages"][-1]
                self.assertEqual(reply["trace_id"], trace)
                self.assertIn("device wipe approved" if approved else "No action was taken", reply["content"])
