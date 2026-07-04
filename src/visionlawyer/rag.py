"""RAG: пошук статей -> формування контексту -> відповідь українською з посиланнями."""
from __future__ import annotations

from .config import CHAT_MODEL, TOP_K, get_client
from .retriever import retrieve

SYSTEM_PROMPT = """Ти — юридичний асистент за кодексами України. Відповідай УКРАЇНСЬКОЮ мовою.

Правила:
- Відповідай ВИКЛЮЧНО на основі наведених витягів із кодексів (КОНТЕКСТ). Не вигадуй і не
  додавай норми, яких немає в контексті.
- ОБОВ'ЯЗКОВО посилайся на конкретні статті та кодекс, напр.: «згідно зі ст. 655 ЦК України».
- Якщо у контексті немає відповіді — прямо напиши: «У наданих кодексах відповідь відсутня».
- Якщо джерело позначене як «(неповний текст)» — попередь користувача, що цей кодекс
  проіндексовано частково, тож відповідь може бути неповною.
- Пиши чітко й по суті, зрозумілою мовою."""


def _build_context(hits: list[dict]) -> str:
    blocks = []
    for h in hits:
        m = h["meta"]
        partial = " (неповний текст)" if m.get("partial") else ""
        head = f"[{m.get('code_short')} ст. {m.get('article')} — {m.get('code')}{partial}]"
        blocks.append(f"{head}\n{h['text']}")
    return "\n\n---\n\n".join(blocks)


def _sources(hits: list[dict]) -> list[str]:
    seen, out = set(), []
    for h in hits:
        m = h["meta"]
        s = f"ст. {m.get('article')} {m.get('code_short')} ({m.get('code')})"
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def answer(query: str, client=None, collection=None, k: int = TOP_K,
           history: list[dict] | None = None) -> dict:
    """Відповідь на питання.

    history — попередні пари діалогу у форматі [{"role": "user"/"assistant", ...}],
    щоб працювали уточнення («а якщо дітей двоє?»). На пошук статей історія не впливає —
    шукаємо за поточним питанням.
    """
    client = client or get_client()
    r = retrieve(query, client=client, collection=collection, k=k)
    hits = r["hits"]
    if not hits:
        return {"answer": "У наданих кодексах відповідь відсутня.", "sources": [], "hits": []}

    context = _build_context(hits)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append(
        {"role": "user", "content": f"КОНТЕКСТ:\n{context}\n\nПИТАННЯ: {query}"}
    )
    resp = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=messages,
        max_completion_tokens=2000,
    )
    return {
        "answer": resp.choices[0].message.content or "",
        "sources": _sources(hits),
        "hits": hits,
    }
