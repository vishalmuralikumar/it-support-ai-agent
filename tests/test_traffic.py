"""Small concurrent loopback smoke test, deliberately independent of external providers."""
import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_agent import access
from test_review_e2e import issue_token, serve


class TrafficTest(unittest.TestCase):
    def test_concurrent_reads_and_per_identity_quota(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            access, "DB", Path(folder) / "access.sqlite"
        ), patch.object(access, "RPM", 12), serve() as client:
            accounts = [issue_token(f"reader-{i}") for i in range(4)]

            def request(index):
                response = client.get("/conversations", headers=accounts[index % 4])
                if response.status_code == 200:
                    self.assertEqual(response.json(), [])
                return response.status_code

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(request, range(64)))
            self.assertEqual(results.count(200), 48)
            self.assertEqual(results.count(429), 16)
            self.assertEqual(client.get("/health").status_code, 200)
