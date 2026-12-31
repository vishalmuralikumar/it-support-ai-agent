import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import sys

# Configure before importing the graph, which opens its checkpoint database.
workspace = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["AGENT_DATA_DIR"] = workspace.name
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from ai_agent import access, agent, api, tickets


def admin(module, *args):
    output = StringIO()
    with patch.object(sys, "argv", ["admin", *args]), redirect_stdout(output):
        module.main()
    return output.getvalue().strip()


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(api.app, raise_server_exceptions=False)
        cls.alice = {"Authorization": "Bearer " + admin(access, "create", "alice")}
        cls.bob = {"Authorization": "Bearer " + admin(access, "create", "bob")}
        admin(tickets, "grant", "alice", "INC-1001")

    def test_api_authorization(self):
        for headers, status in [({}, 401), ({"Authorization":"Bearer invalid"},401),
                                (self.bob,404), (self.alice,200)]:
            with self.subTest(status=status):
                self.assertEqual(self.client.get("/tickets/INC-1001", headers=headers).status_code,status)
        self.assertEqual(self.client.get("/tickets/INC-9999",headers=self.alice).status_code,404)

    def test_ticket_workspace(self):
        for path in ("/", "/app.js", "/app.css", "/assistant", "/assistant.js", "/assistant.css"):
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get("/tickets").status_code, 401)
        self.assertEqual(self.client.get("/tickets", headers=self.bob).json(), [])
        payload = {"ticket_id": "INC-1001", "message": "Who is handling this?"}
        self.assertEqual(self.client.post("/chat", headers=self.bob, json=payload).status_code, 404)
        with patch.object(agent, "call_ticket_mcp", return_value=tickets.get_ticket("INC-1001", "alice")) as lookup, patch.object(
            agent.ChatOllama, "ainvoke", return_value=AIMessage(content="Service Desk")
        ):
            for _ in range(2):
                reply = self.client.post("/chat", headers=self.alice, json=payload)
                self.assertEqual(reply.status_code, 200)
                lookup.assert_awaited_with("INC-1001", "alice")
        rows = self.client.get("/tickets", headers=self.alice).json()
        self.assertEqual([row["ticket_id"] for row in rows], ["INC-1001"])
        cid = rows[0]["conversation_id"]
        self.assertEqual(cid, reply.json()["conversation_id"])
        path = f"/conversations/{cid}"
        self.assertEqual(len(self.client.get(path, headers=self.alice).json()["messages"]), 4)
        self.assertEqual(self.client.get(path, headers=self.bob).status_code, 404)

    def test_graph_ticket_and_grounding(self):
        evidence = Document(page_content="Restart the VPN application.", metadata={"source":"vpn.md"})
        with patch.object(agent, "search_knowledge", return_value=[evidence]), patch.object(
            agent.ChatOllama,"ainvoke",return_value=AIMessage(content="Restart the VPN application.")
        ) as model:
            for headers, expected in [(self.alice,True),(self.bob,False)]:
                r=self.client.post("/chat",headers=headers,json={"message":"Check INC-1001 and troubleshoot VPN"})
                self.assertEqual(r.status_code,200)
                body=r.json()
                self.assertEqual(bool(body["ticket"]),expected)
                self.assertEqual(body["sources"],["vpn.md"])
                system=model.call_args.args[0][0].content
                self.assertIn(evidence.page_content,system)
                self.assertEqual("Finance app access request" in system,expected)
                other=self.bob if expected else self.alice
                cid=body["conversation_id"]
                self.assertEqual(self.client.get("/conversations/"+cid,headers=other).status_code,404)
                self.assertEqual(self.client.post("/chat",headers=other,json={"message":"continue","conversation_id":cid}).status_code,404)
        with patch.object(agent,"search_knowledge",return_value=[]):
            r=self.client.post("/chat",headers=self.bob,json={"message":"How do I replace a printer fuser?"})
            self.assertEqual(r.json()["sources"],[])
            self.assertIn("Service Desk",r.json()["reply"])

    def test_limits_and_revocation(self):
        token={"Authorization":"Bearer "+admin(access,"create","limited")}
        with patch.object(access,"RPM",1):
            self.assertEqual(self.client.get("/auth/status",headers=token).status_code,200)
            self.assertEqual(self.client.get("/auth/status",headers=token).status_code,429)
        admin(access,"revoke","limited")
        self.assertEqual(self.client.get("/auth/status",headers=token).status_code,401)
        self.assertEqual(self.client.post("/chat",headers=self.alice,content=b"X"*17000).status_code,413)
        self.assertEqual(self.client.post("/chat",headers=self.alice,json={"message":" "}).status_code,422)

    def test_missing_ticket_and_guide_filter(self):
        import anyio
        from ai_agent import knowledge
        self.assertIsNone(anyio.run(agent.call_ticket_mcp, "INC-9999", "alice"))
        guide = Document(page_content="VPN guide", metadata={"source": "vpn.md"})
        with patch.object(knowledge, "_get_vector_store") as store:
            store.return_value.similarity_search_with_score.return_value = [(guide, 0.32)]
            self.assertEqual(knowledge.search_knowledge("VPN"), [guide])
            store.return_value.similarity_search_with_score.return_value = [(guide, 1.07)]
            self.assertEqual(knowledge.search_knowledge("Printer fuser"), [])

    def test_sanitized_failure(self):
        with patch.object(api, "run_agent", side_effect=RuntimeError("private diagnostic")):
            r = self.client.post("/chat", headers=self.alice, json={"message": "Check ticket"})
            self.assertEqual(r.status_code, 503)
            self.assertNotIn("private diagnostic", r.text)

    def test_deadline_and_capacity(self):
        from threading import BoundedSemaphore, Event
        entered, release = Event(), Event()
        def slow(*args):
            entered.set()
            release.wait(5)
        with patch.object(api,"capacity",BoundedSemaphore(1)), patch.object(api,"CHAT_TIMEOUT",0.15), patch.object(api,"perform_chat",slow):
            try:
                r=self.client.post("/chat",headers=self.alice,json={"message":"test"})
                self.assertTrue(entered.is_set())
                self.assertEqual(r.status_code,504)
                self.assertEqual(self.client.post("/chat",headers=self.bob,json={"message":"test"}).status_code,429)
            finally:
                release.set()
                self.assertTrue(api.capacity.acquire(timeout=3))
                api.capacity.release()

    def test_unavailable_dependencies(self):
        with patch.object(api.httpx,"get",side_effect=RuntimeError("private diagnostic")):
            r=self.client.get("/ready")
            self.assertEqual(r.status_code,503)
            self.assertNotIn("private diagnostic",r.text)
        self.assertEqual(self.client.get("/health").status_code,200)
