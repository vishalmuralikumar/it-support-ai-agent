"""JSM contract checks at the HTTP boundary without contacting Atlassian."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from ai_agent import access, api, jira, memory, agent
from test_review_e2e import issue_token, serve


class JiraTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.enterContext(patch.object(access, "DB", folder/"access.sqlite"))
        self.enterContext(patch.object(memory, "STORE", folder/"support.sqlite"))
        self.enterContext(patch.object(memory, "CHECKPOINT_DB", folder/"graph.sqlite"))
        cfg = json.loads(Path("deploy/jsm.example.json").read_text(encoding="utf-8-sig"))
        for name, account in cfg["accounts"].items():
            account["token"] = "mock-jira-token-"+name
            account["account_id"] = name
        config = folder/"jsm.json"
        config.write_text(json.dumps(cfg))
        self.enterContext(patch.dict(os.environ, JSM_CONFIG_FILE=str(config), SUPPORT_AGENTS="alex",
                                     SUPPORT_ADMINS="", APP_ENV="production"))
        self.enterContext(patch.object(jira, "transport", side_effect=self.transport))
        self.agent, self.owner = issue_token("alex"), issue_token("sam")
        self.unmapped = issue_token("visitor")
        self.client = TestClient(api.app)
        self.calls = []
        self.comments = [{"author":{"displayName":"Alex"}, "body":"staff only", "public":False,
                          "created":{"iso8601":"2026-03-01T10:00:00Z"}}]
        self.ticket = {"issueKey":"IT-4","serviceDeskId":"1","requestTypeId":"12",
                       "reporter":{"accountId":"sam","displayName":"Sam"},
                       "createdDate":{"iso8601":"2026-03-01T09:00:00Z"},
                       "currentStatus":{"status":"Waiting for support"},
                       "requestFieldValues":[{"fieldId":"description","value":"No connectivity"}],
                       "summary":"Network outage"}

    def transport(self, cfg, account):
        def respond(req):
            path = req.url.path
            self.calls.append((account.account_id,req.method,path))
            if path.endswith("/myself"):
                return httpx.Response(200, json={"accountId": getattr(self, "jira_identity", account.account_id),
                                                  "active": True})
            if path.endswith("/search/jql"):
                return httpx.Response(200,json={"issues":[{"key":"IT-4","fields":{
                    "assignee":{"accountId":"alex"},"priority":{"name":"High"}}}]})
            if path.endswith("/request") and req.method=="GET":
                return httpx.Response(200,json={"values":[self.ticket,dict(self.ticket,issueKey="IT-3",
                    reporter={"accountId":"alex"})] if account.account_id=="sam" else [self.ticket]})
            if path.endswith("/request/IT-4"):
                return httpx.Response(200,json=self.ticket)
            if path.endswith("/request") and req.method=="POST":
                body=json.loads(req.content)
                self.assertEqual(body["requestTypeId"],"12")
                self.assertEqual(body["serviceDeskId"],"1")
                return httpx.Response(201,json=self.ticket)
            if path.endswith("/comment"):
                if req.method=="POST":
                    self.comments.append(dict(json.loads(req.content),author={"displayName":account.name},
                                              created={"iso8601":"2026-03-01T11:00:00Z"}))
                return httpx.Response(200,json={"values":self.comments})
            if path.endswith("/transitions"):
                if req.method=="POST":
                    self.assertEqual(json.loads(req.content)["transition"]["id"],"42")
                    self.ticket["currentStatus"]["status"]="Resolved"
                    return httpx.Response(204)
                return httpx.Response(200,json={"transitions":[{"id":"42","to":{"name":"Resolved"}}]})
            if path.endswith("/feedback"):
                return httpx.Response(200,json={})
            if path.endswith("/attachTemporaryFile"):
                return httpx.Response(201,json={"temporaryAttachments":[{"temporaryAttachmentId":"abc"}]})
            if path.endswith("/attachment"):
                self.assertEqual(json.loads(req.content)["temporaryAttachmentIds"],["abc"])
                return httpx.Response(201,json={})
            return httpx.Response(404,json={})
        return httpx.Client(base_url=cfg.site,transport=httpx.MockTransport(respond))

    def test_isolation(self):
        self.assertIn("relay-live",self.client.get("/").text)
        self.assertEqual(self.client.get("/desk").status_code,401)
        self.assertEqual(self.client.get("/desk",headers=self.unmapped).status_code,403)
        result=self.client.get("/desk",headers=self.owner)
        self.assertEqual(len(result.json()["tickets"]),1)
        self.assertNotIn("mock-jira-token",result.text)
        self.assertNotIn("example.invalid",result.text)
        self.assertEqual(self.client.get("/desk/IT-4/events",headers=self.owner).json(),[])
        self.assertEqual(self.client.get("/desk/OTHER-4/events",headers=self.agent).status_code,404)
        self.assertEqual(self.client.patch("/desk/IT-4",headers=self.owner,json={"status":"Resolved"}).status_code,403)
        note={"kind":"Internal Note","text":"Keep private"}
        self.assertEqual(self.client.post("/desk/IT-4/comments",headers=self.owner,json=note).status_code,403)
        self.client.post("/desk/IT-4/comments",headers=self.agent,json=note).raise_for_status()
        self.assertFalse(self.comments[-1]["public"])
        self.assertEqual(self.client.get("/desk/IT-4/events",headers=self.owner).json(),[])
        self.assertEqual(len(self.client.get("/desk/IT-4/events",headers=self.agent).json()),2)
        self.assertNotIn("staff only",self.client.get("/tickets",headers=self.owner).text)
        self.ticket["reporter"]["accountId"]="other"
        self.assertEqual(self.client.get("/tickets/IT-4",headers=self.owner).status_code,404)

    def test_hosted_identity_boundary(self):
        cfg = json.loads(Path(os.environ["JSM_CONFIG_FILE"]).read_text())
        cfg["cloud_id"] = "12345678-0000-0000-0000-123456789012"
        for account in cfg["accounts"].values():
            del account["token"]
        private = {"RELAY_JIRA_CONFIG": json.dumps(cfg), "RELAY_GUIDE_TOKEN": "g"*44,
                   "RELAY_LOGIN_ALEX": "a"*44, "RELAY_LOGIN_SAM": "s"*44,
                   "JIRA_TOKEN_ALEX": "private-agent-token", "JIRA_TOKEN_SAM": "private-customer-token",
                   "APP_ENV": "guide-test"}
        def fetch(token):
            return self.client.get("/desk", headers={"Authorization": "Bearer " + token})
        with patch.dict(os.environ, private), patch("ai_agent.postgres.enabled", return_value=False):
            self.assertEqual(fetch("g"*44).status_code, 401)
            self.assertEqual(self.client.get("/desk",headers=self.owner).status_code,401)
            self.assertTrue(fetch("a"*44).json()["staff"])
            result = fetch("s"*44)
            self.assertFalse(result.json()["staff"])
            self.assertNotIn("private-customer-token", result.text)
            self.jira_identity = "alex"
            self.assertEqual(fetch("s"*44).status_code, 403)
            os.environ["RELAY_LOGIN_SAM"] = "a"*44
            self.assertEqual(fetch("a"*44).status_code,401)
            os.environ["RELAY_JIRA_CONFIG"] = "bad"
            self.assertEqual(fetch("g"*44).status_code,401)

    def test_changes(self):
        new={"type":"Incident","category":"VPN & Network","subcategory":"VPN","subject":"VPN disconnected",
             "description":"Please help","priority":"High","attachments":[{"filename":"out.txt","mime_type":"text/plain",
             "url":"data:text/plain;base64,dGVzdA==","id":"file"}]}
        self.assertEqual(self.client.post("/desk",headers=self.owner,json=new).json()["key"],"IT-4")
        self.assertEqual(self.client.post("/desk",headers=self.owner,json=dict(new,requester="alex")).status_code,403)
        new["attachments"][0]["filename"]="../evil.exe"
        self.assertEqual(self.client.post("/desk",headers=self.owner,json=new).status_code,422)
        self.client.patch("/desk/IT-4",headers=self.agent,json={"status":"Resolved"}).raise_for_status()
        self.client.post("/desk/IT-4/rating",headers=self.owner,json={"score":5}).raise_for_status()

    def test_assistant_fast_paths_and_handoff(self):
        with patch.object(agent,"chat_model",side_effect=AssertionError("Unnecessary generation")) as model:
            for question,expected in [("Check IT-4","Network outage"),("VPN connectivity","Restart the VPN application")]:
                result=self.client.post("/chat",headers=self.owner,json={"message":question}).json()
                self.assertEqual(result["status"],"completed",result)
                self.assertIn(expected,result["reply"])
            result=self.client.post("/chat",headers=self.owner,json={"message":"Reset my VPN session"}).json()
            self.assertEqual(result["status"],"escalated")
            self.assertNotIn("Simulation",result["reply"])
            model.assert_not_called()

    @unittest.skipUnless(os.getenv("RUN_REVIEW_BROWSER")=="1","Optional live-mode browser test")
    def test_desk_browser(self):
        with serve() as client:
            data={"url":str(client.base_url),"owner":self.owner["Authorization"].split()[1],
                  "agent":self.agent["Authorization"].split()[1]}
            subprocess.run(["node","frontend/jira-e2e.mjs"],input=json.dumps(data),text=True,timeout=90,check=True)
