"""Verify cache reuse, redaction, invalidation and retrieval without network access."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ai_agent import knowledge


class VectorCacheTest(unittest.TestCase):
    def test_cache_survives_reload_and_invalidates_changed_guides(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            guide = root / "vpn.md"
            guide.write_text("Restart VPN. Contact service@example.org.")
            path = root / "knowledge.sqlite"
            with patch.object(knowledge, "KNOWLEDGE_DIR", root), patch.object(
                    knowledge, "VECTOR_DB", path), patch.object(knowledge, "_embeddings") as factory:
                embeddings = factory.return_value
                embeddings.embed_documents.return_value = [[1.0, 0.0]]
                embeddings.embed_query.return_value = [1.0, 0.0]
                first = knowledge.search_knowledge("VPN for alice@example.org")
                self.assertEqual(first[0].metadata["source"], "vpn.md")
                self.assertNotIn("example.org", str(embeddings.mock_calls))
                self.assertEqual(knowledge.search_knowledge("VPN"), first)
                embeddings.embed_documents.assert_called_once()
                guide.write_text("New instructions")
                self.assertEqual(knowledge.search_knowledge("VPN")[0].page_content, "New instructions")
                self.assertEqual(embeddings.embed_documents.call_count, 2)
                embeddings.embed_query.return_value = [0.0, 1.0]
                self.assertEqual(knowledge.search_knowledge("unrelated"), [])
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0], 1)
