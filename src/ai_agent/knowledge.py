from ai_agent.provider import provider_options
import hashlib
import os
import threading
from pathlib import Path

import math
import sqlite3
import struct
from contextlib import closing
from dataclasses import dataclass

from ai_agent.settings import DATA_DIR
from ai_agent.security import redact
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


PROJECT_DIR = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = Path(
    os.getenv("KNOWLEDGE_DIR", str(PROJECT_DIR / "data" / "knowledge"))
).resolve()
VECTOR_DB = DATA_DIR / "knowledge.sqlite"

EMBEDDING_MODEL = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=900,
    chunk_overlap=150,
    add_start_index=True,
)
_index_lock = threading.RLock()



def _knowledge_files() -> list[Path]:
    if not KNOWLEDGE_DIR.exists():
        return []
    return sorted(KNOWLEDGE_DIR.rglob("*.md"))


def _make_documents(files: list[Path]) -> list[Document]:
    documents: list[Document] = []

    for path in files:
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            continue

        source = path.relative_to(KNOWLEDGE_DIR).as_posix()
        parent = Document(
            page_content=redact(content)[0],
            metadata={"source": source},
        )

        for chunk in _splitter.split_documents([parent]):
            start_index = int(chunk.metadata.get("start_index", 0))
            chunk.metadata["source"] = source
            chunk.metadata["start_index"] = start_index
            documents.append(chunk)

    return documents


def _embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=EMBEDDING_MODEL,
        **provider_options(),
    )


def _pack(vector: list[float]) -> bytes:
    if not vector or not all(math.isfinite(x) for x in vector):
        raise ValueError("Invalid embedding")
    return struct.pack(f"<{len(vector)}f", *vector)


@dataclass
class GuideIndex:
    documents: list[Document]
    vectors: list[bytes]
    embeddings: OllamaEmbeddings

    def similarity_search_with_score(self, query: str, k: int) -> list[tuple[Document, float]]:
        if not self.documents:
            return []
        target = self.embeddings.embed_query(redact(query)[0])
        _pack(target)
        ranked = []
        for doc, packed in zip(self.documents, self.vectors, strict=True):
            vector = struct.unpack(f"<{len(target)}f", packed)
            # Preserve the squared Euclidean distance used to tune the existing cutoff.
            ranked.append((doc, math.dist(target, vector) ** 2))
        return sorted(ranked, key=lambda pair: pair[1])[:k]


def _get_vector_store() -> GuideIndex:
    """Cache only vectors, keyed by model and content. Never deserialize executable data."""
    with _index_lock:
        documents = _make_documents(_knowledge_files())
        client = _embeddings()
        model = provider_options()["base_url"] + "/" + EMBEDDING_MODEL
        keys = [hashlib.sha256((model + chr(0) + doc.page_content).encode()).hexdigest()
                for doc in documents]
        VECTOR_DB.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(VECTOR_DB, timeout=10)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS embeddings (digest TEXT PRIMARY KEY, vector BLOB NOT NULL)")
            cache = dict(db.execute("SELECT digest, vector FROM embeddings"))
            missing = {key: doc.page_content for key, doc in zip(keys, documents, strict=True) if key not in cache}
            if missing:
                vectors = client.embed_documents(list(missing.values()))
                entries = [(key, _pack(vector)) for key, vector in zip(missing, vectors, strict=True)]
                db.executemany("INSERT OR REPLACE INTO embeddings VALUES (?,?)", entries)
                cache.update(entries)
            db.executemany("DELETE FROM embeddings WHERE digest=?", [(key,) for key in cache.keys() - set(keys)])
        return GuideIndex(documents, [cache[key] for key in keys], client)


def search_knowledge(question: str, limit: int = 4) -> list[Document]:
    if not question.strip() or limit < 1:
        return []

    store = _get_vector_store()
    # Squared L2 distance is lower for stronger matches. Calibrated against
    # the shipped VPN guide and nomic-embed-text. Retune when replacing either.
    return [doc for doc, distance in store.similarity_search_with_score(question, k=limit)
            if distance <= 0.85]
