"""Векторне сховище на ChromaDB (локальний персистентний клієнт)."""
from __future__ import annotations

import chromadb

from .config import CHROMA_DIR, COLLECTION_NAME


def get_client():
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def get_collection(reset: bool = False):
    client = get_client()
    if reset:
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:  # noqa: BLE001
            pass
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def add_chunks(collection, ids, documents, embeddings, metadatas, batch: int = 1000):
    for i in range(0, len(ids), batch):
        sl = slice(i, i + batch)
        collection.upsert(
            ids=ids[sl],
            documents=documents[sl],
            embeddings=embeddings[sl],
            metadatas=metadatas[sl],
        )


def existing_ids(collection) -> set[str]:
    """Id записів, що вже є в колекції (для возобновлюваної індексації)."""
    try:
        return set(collection.get(include=[])["ids"])
    except Exception:  # noqa: BLE001
        return set()


def query(collection, query_embedding, n_results: int = 6, where: dict | None = None):
    return collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        where=where or None,
        include=["documents", "metadatas", "distances"],
    )
