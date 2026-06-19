"""Пошук релевантних статей: семантичний + прямий lookup за номером статті/кодексом."""
from __future__ import annotations

import re

from .config import TOP_K
from .embeddings import embed_query
from .store import get_collection, query as chroma_query

# Підказки кодексу в тексті запиту -> code_short
CODE_HINTS = {
    "конституц": "Конституція",
    "цивільн процесуальн": "ЦПК", "цпк": "ЦПК",
    "цивільн": "ЦК", "цк ": "ЦК",
    "кримінальн процесуальн": "КПК", "кпк": "КПК",
    "кримінальн": "КК", "кк ": "КК",
    "сімейн": "СК", "ск ": "СК",
    "земельн": "ЗК", "зк ": "ЗК",
    "водн": "ВК",
    "лісов": "ЛК",
    "бюджетн": "БК",
    "податков": "ПК", "пк ": "ПК",
    "митн": "МК", "мк ": "МК",
    "адміністративн судочинств": "КАС", "кас ": "КАС",
    "адміністративн правопорушенн": "КУпАП", "купап": "КУпАП",
    "прац": "КЗпП", "кзпп": "КЗпП",
}

ART_IN_QUERY = re.compile(r"\bст(?:аття|\.)?\s*(\d+(?:[-–]\d+)?)", re.IGNORECASE)


def detect_code(query: str) -> str | None:
    q = " " + query.lower() + " "
    for hint, short in CODE_HINTS.items():
        if hint in q:
            return short
    return None


def detect_article(query: str) -> str | None:
    m = ART_IN_QUERY.search(query)
    return m.group(1).replace("–", "-") if m else None


def _format_hits(res) -> list[dict]:
    out = []
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[None]])[0]
    for doc, meta, dist in zip(docs, metas, dists):
        out.append({"text": doc, "meta": meta, "distance": dist})
    return out


def retrieve(query: str, client=None, collection=None, k: int = TOP_K) -> dict:
    collection = collection or get_collection()
    code = detect_code(query)
    article = detect_article(query)

    direct: list[dict] = []
    # 1) Прямий lookup за номером статті (+ кодекс, якщо названо)
    if article:
        where = {"article": article}
        if code:
            where = {"$and": [{"article": article}, {"code_short": code}]}
        got = collection.get(where=where, include=["documents", "metadatas"])
        for doc, meta in zip(got.get("documents", []), got.get("metadatas", [])):
            direct.append({"text": doc, "meta": meta, "distance": 0.0})

    # 2) Семантичний пошук (з фільтром по кодексу, якщо названо)
    qvec = embed_query(query, client=client)
    where = {"code_short": code} if code else None
    res = chroma_query(collection, qvec, n_results=k, where=where)
    semantic = _format_hits(res)

    # об'єднати, прибравши дублі за (code_short, article, part_idx)
    seen, merged = set(), []
    for h in direct + semantic:
        m = h["meta"]
        key = (m.get("code_short"), m.get("article"), m.get("part_idx"))
        if key in seen:
            continue
        seen.add(key)
        merged.append(h)
    return {"hits": merged, "code": code, "article": article}
