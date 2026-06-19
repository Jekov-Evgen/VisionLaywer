"""Сегментація тексту кодексу на чанки рівня СТАТТІ + метадані для цитат.

Кожна стаття — окрема одиниця пошуку. Дуже довгі статті ріжуться на під-чанки
з перекриттям, але зберігають прив'язку до номера статті.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

import tiktoken

from .config import MAX_ARTICLE_TOKENS, SUBCHUNK_OVERLAP_TOKENS
from .parsing import Document

# Заголовок статті на початку рядка: "Стаття 125." / "Стаття 212-21." / "Стаття 80 ."
ARTICLE_RE = re.compile(r"(?m)^[ \t]*(Статт[яі])\s+(\d+(?:[-–]\d+)?)\s*\.?\s*")

_enc = tiktoken.get_encoding("cl100k_base")


@dataclass
class Chunk:
    id: str
    text: str
    code: str
    code_short: str
    law_no: str
    doc_id: str
    edition: str
    partial: bool
    article: str        # "125" або "212-21"; "0" для преамбули
    article_title: str
    part_idx: int       # індекс під-чанка в межах статті (0,1,2,...)

    def metadata(self) -> dict:
        d = asdict(self)
        d.pop("text")
        d.pop("id")
        return d


def _n_tokens(text: str) -> int:
    return len(_enc.encode(text))


def _split_long(text: str, max_tok: int, overlap: int) -> list[str]:
    toks = _enc.encode(text)
    if len(toks) <= max_tok:
        return [text]
    parts, start = [], 0
    while start < len(toks):
        end = start + max_tok
        parts.append(_enc.decode(toks[start:end]))
        if end >= len(toks):
            break
        start = end - overlap
    return parts


def _title_from(segment: str) -> str:
    """Перший рядок статті після заголовка — це її назва."""
    first_line = segment.strip().splitlines()[0] if segment.strip() else ""
    return first_line.strip()[:200]


def chunk_document(doc: Document) -> list[Chunk]:
    matches = list(ARTICLE_RE.finditer(doc.text))
    chunks: list[Chunk] = []
    base = doc.doc_id or doc.code_short

    if not matches:
        return chunks

    for i, m in enumerate(matches):
        art = m.group(2)
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(doc.text)
        segment = doc.text[start:end].strip()
        body = doc.text[m.end():end].strip()   # текст без рядка-заголовка
        title = _title_from(body)
        for j, part in enumerate(_split_long(segment, MAX_ARTICLE_TOKENS, SUBCHUNK_OVERLAP_TOKENS)):
            chunks.append(Chunk(
                # i — порядковий індекс заголовка статті в документі (гарантує унікальність
                # навіть якщо номер статті повторюється); j — індекс під-чанка.
                id=f"{base}_st{art}_i{i}p{j}",
                text=part,
                code=doc.code,
                code_short=doc.code_short,
                law_no=doc.law_no,
                doc_id=doc.doc_id,
                edition=doc.edition,
                partial=doc.partial,
                article=art,
                article_title=title,
                part_idx=j,
            ))
    return chunks


def chunk_all(docs: list[Document]) -> list[Chunk]:
    out: list[Chunk] = []
    for d in docs:
        out.extend(chunk_document(d))
    return out
