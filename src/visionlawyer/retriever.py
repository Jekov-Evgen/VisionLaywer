"""Пошук релевантних статей: семантичний + прямий lookup за номером статті/кодексом."""
from __future__ import annotations

import re

from .config import (
    CHAT_MODEL,
    NEIGHBORS,
    QUERY_EXPANSION,
    RERANK,
    RERANK_CANDIDATES,
    TOP_K,
)
from .embeddings import embed_query
from .store import get_collection, query as chroma_query

_EXPAND_PROMPT = (
    "Ти помічник юридичного пошуку по кодексах України. Переформулюй запит користувача "
    "юридичною мовою та додай 3-5 ключових термінів/синонімів, які ймовірно є в тексті "
    "кодексу. Відповідай ОДНИМ рядком, без пояснень."
)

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


def expand_query(query: str, client) -> str:
    """Переформульовує запит юридичною мовою для кращого пошуку (HyDE-стиль).

    Помилки не критичні — при будь-якому збої повертаємо оригінальний запит.
    """
    if not (QUERY_EXPANSION and client):
        return query
    try:
        resp = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": _EXPAND_PROMPT},
                {"role": "user", "content": query},
            ],
            max_completion_tokens=200,
        )
        extra = (resp.choices[0].message.content or "").strip()
        return f"{query}\n{extra}" if extra else query
    except Exception:  # noqa: BLE001
        return query


def _format_hits(res) -> list[dict]:
    out = []
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[None]])[0]
    for doc, meta, dist in zip(docs, metas, dists):
        out.append({"text": doc, "meta": meta, "distance": dist})
    return out


def get_article_text(collection, code_short: str, article: str) -> dict | None:
    """Повертає ДОСЛІВНИЙ повний текст статті (усі під-чанки, впорядковані) + meta."""
    collection = collection or get_collection()
    where = {"$and": [{"article": article}, {"code_short": code_short}]}
    got = collection.get(where=where, include=["documents", "metadatas"])
    docs, metas = got.get("documents", []), got.get("metadatas", [])
    if not docs:
        return None
    pairs = sorted(zip(docs, metas), key=lambda p: p[1].get("part_idx", 0))
    text = "\n".join(d for d, _ in pairs)
    return {"text": text, "meta": pairs[0][1]}


def _neighbor_articles(article: str) -> list[str]:
    """Сусідні номери статей (N-1, N+1) — лише для простих числових (не «212-21»)."""
    if not article.isdigit():
        return []
    n = int(article)
    return [str(n - 1)] + ([str(n + 1)] if n >= 1 else []) if n > 1 else [str(n + 1)]


def _fetch_neighbors(collection, code: str | None, article: str) -> list[dict]:
    if not (NEIGHBORS and code and article):
        return []
    out = []
    for na in _neighbor_articles(article):
        art = get_article_text(collection, code, na)
        if art:
            out.append({"text": art["text"], "meta": art["meta"], "distance": 0.01})
    return out


_RERANK_PROMPT = (
    "Оцени релевантність кожного витягу до ПИТАННЯ. Поверни номери витягів від "
    "найрелевантнішого до найменш релевантного, через кому (напр. «3,1,5»). Лише номери."
)


def rerank(query: str, hits: list[dict], client, top_k: int) -> list[dict]:
    """LLM-переранжування кандидатів. При будь-якому збої — повертаємо як є (truncate)."""
    if not (RERANK and client and len(hits) > top_k):
        return hits[:top_k]
    try:
        listing = "\n\n".join(
            f"[{i}] {h['meta'].get('code_short')} ст.{h['meta'].get('article')}: "
            f"{h['text'][:500]}"
            for i, h in enumerate(hits)
        )
        resp = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": _RERANK_PROMPT},
                {"role": "user", "content": f"ПИТАННЯ: {query}\n\nВИТЯГИ:\n{listing}"},
            ],
            max_completion_tokens=300,
        )
        raw = (resp.choices[0].message.content or "")
        order = [int(x) for x in re.findall(r"\d+", raw) if int(x) < len(hits)]
        seen, ranked = set(), []
        for i in order:
            if i not in seen:
                seen.add(i)
                ranked.append(hits[i])
        # додати ті, що LLM не згадав, зберігаючи вихідний порядок
        ranked += [h for i, h in enumerate(hits) if i not in seen]
        return ranked[:top_k]
    except Exception:  # noqa: BLE001
        return hits[:top_k]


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
        # + сусідні статті (N-1, N+1) для контексту
        direct += _fetch_neighbors(collection, code, article)

    # 2) Семантичний пошук (з фільтром по кодексу, якщо названо).
    #    Пошуковий текст можемо розширити юридичними термінами (HyDE), але детекцію
    #    статті/кодексу робимо по ОРИГІНАЛЬНОМУ запиту (вище).
    #    Для реранкера тягнемо більше кандидатів (RERANK_CANDIDATES).
    search_text = expand_query(query, client)
    qvec = embed_query(search_text, client=client)
    where = {"code_short": code} if code else None
    n_cand = RERANK_CANDIDATES if RERANK else k
    res = chroma_query(collection, qvec, n_results=n_cand, where=where)
    semantic = _format_hits(res)

    # Реранкуємо ТІЛЬКИ семантичні кандидати (прямі/сусідні лишаємо закріпленими).
    semantic = rerank(query, semantic, client, top_k=max(k, RERANK_CANDIDATES // 2))

    # об'єднати, прибравши дублі за (code_short, article, part_idx); закріплені — попереду
    seen, merged = set(), []
    for h in direct + semantic:
        m = h["meta"]
        key = (m.get("code_short"), m.get("article"), m.get("part_idx"))
        if key in seen:
            continue
        seen.add(key)
        merged.append(h)
    # лишаємо TOP_K, але закріплені (direct+сусіди) не ріжемо
    limit = max(k, len(direct))
    return {"hits": merged[:limit], "code": code, "article": article}
