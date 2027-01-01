"""Use only with a disposable PostgreSQL instance on loopback."""
import os
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient


@unittest.skipUnless(os.getenv("RUN_PG_TESTS") == "1", "Requires disposable PostgreSQL")
class GuideTest(unittest.TestCase):
    def test_hosted_login_and_quota(self):
        import json
        import concurrent.futures
        from pathlib import Path
        from ai_agent import api, postgres, access
        opts = postgres.options()
        self.assertIn(urlsplit(opts["conninfo"]).hostname, ("127.0.0.1", "localhost"))
        cfg = json.loads(Path("deploy/jsm.example.json").read_text(encoding="utf-8-sig"))
        cfg["cloud_id"] = "12345678-0000-0000-0000-123456789012"
        for account in cfg["accounts"].values():
            del account["token"]
        logins = [secrets.token_urlsafe(32) for _ in range(2)]
        env = dict(APP_ENV="guide-test", RELAY_JIRA_CONFIG=json.dumps(cfg),
                   RELAY_LOGIN_ALEX=logins[0], RELAY_LOGIN_SAM=logins[1],
                   RELAY_GUIDE_TOKEN=secrets.token_urlsafe(32))
        with patch.dict(os.environ, env), patch.object(postgres, "options", return_value=opts), \
                patch.object(access, "RPM", 12), TestClient(api.app) as client:
            self.assertEqual(client.get("/ready").status_code, 503)
            os.environ.update(JIRA_TOKEN_ALEX="mock-agent-token", JIRA_TOKEN_SAM="mock-owner-token")
            self.assertEqual(client.get("/ready").json()["mode"], "jira-guides")
            def read(token):
                return client.get("/auth/status",headers={"Authorization":"Bearer "+token}).status_code
            self.assertEqual(read(env["RELAY_GUIDE_TOKEN"]), 401)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(read, logins*16))
            for group in (results[::2], results[1::2]):
                self.assertEqual(group.count(200), 12)
                self.assertEqual(group.count(429), 4)

    def test_reconnect(self):
        from ai_agent import api, postgres
        opts = postgres.options()
        self.assertIn(urlsplit(opts["conninfo"]).hostname, ("127.0.0.1", "localhost"))
        token = secrets.token_urlsafe(32)
        with patch.dict(os.environ, APP_ENV="guide-test", RELAY_GUIDE_TOKEN=token):
            self.assertEqual(postgres.options()["sslmode"], "require")
            # The disposable local Postgres container has no TLS endpoint.
            with patch.object(postgres, "options", return_value=opts):
                headers = {"Authorization": "Bearer " + token}
                with TestClient(api.app) as client:
                    self.assertEqual(client.get("/ready").status_code, 200)
                    self.assertIn("guide-test", client.get("/").text)
                    self.assertEqual(client.get("/conversations").status_code, 401)
                    response = client.post("/chat", headers=headers, json={"message": "My VPN is not connecting"})
                    self.assertEqual(response.status_code, 200, response.text)
                    chat = response.json()
                    self.assertTrue(chat["sources"], chat)
                    self.assertIsNone(chat["approval_required"])
                with TestClient(api.app) as client:
                    ids = [row["conversation_id"] for row in client.get("/conversations", headers=headers).json()]
                    self.assertIn(chat["conversation_id"], ids)
                    messages = client.get("/conversations/" + chat["conversation_id"], headers=headers).json()["messages"]
                    self.assertEqual(messages[-1]["content"], chat["reply"])
