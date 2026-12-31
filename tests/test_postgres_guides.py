"""Use only with a disposable PostgreSQL instance on loopback."""
import os
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient


@unittest.skipUnless(os.getenv("RUN_PG_TESTS") == "1", "Requires disposable PostgreSQL")
class GuideTest(unittest.TestCase):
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
