"""Парсинг вихідних файлів кодексів (PDF/HTM) у чистий текст + метадані документа.

Метадані витягуються з імені файлу, напр.:
  "Цивільний кодекс України - Кодекс України № 435-IV від 16.01.2003 - d119580-20260525.htm"
  -> code="Цивільний кодекс України", law_no="435-IV", doc_id="d119580", edition="2026-05-25"
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF
from bs4 import BeautifulSoup

# Doc-id кодексів, де в папці лежить лише 1-ша сторінка (текст неповний).
PARTIAL_DOC_IDS = {"d23499", "d377274", "d338198"}

# Короткі позначення кодексів за ключовим словом у назві.
_SHORT_MAP = [
    ("Конституц", "Конституція"),
    ("Цивільний процесуальний", "ЦПК"),
    ("Цивільний", "ЦК"),
    ("Кримінальний процесуальний", "КПК"),
    ("Кримінальний", "КК"),
    ("Сімейний", "СК"),
    ("Земельний", "ЗК"),
    ("Водний", "ВК"),
    ("Лісовий", "ЛК"),
    ("Бюджетний", "БК"),
    ("Податковий", "ПК"),
    ("Митний", "МК"),
    ("адміністративного судочинства", "КАС"),
    ("про адміністративні правопорушення", "КУпАП"),
    ("про працю", "КЗпП"),
]


@dataclass
class Document:
    path: Path
    text: str
    code: str          # повна назва кодексу
    code_short: str    # коротке позначення (ЦК, КК, ...)
    law_no: str        # № закону, напр. 435-IV
    doc_id: str        # dXXXXX
    edition: str       # YYYY-MM-DD
    partial: bool      # текст у папці неповний


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def parse_filename(path: Path) -> dict:
    name = _norm(path.stem)
    # назва кодексу — до " - " або до " № "
    head = name.split(" - ")[0]
    code = re.split(r"\s+№\s+", head)[0].strip()
    law_no = ""
    m = re.search(r"№\s*([0-9A-Za-zА-Яа-яІіЇїЄєҐґ_\-/]+)", name)
    if m:
        law_no = m.group(1)
    doc_id = ""
    m = re.search(r"\b(d\d+)\b", name)
    if m:
        doc_id = m.group(1)
    edition = ""
    m = re.search(r"(\d{4})(\d{2})(\d{2})", name.split(" - ")[-1])
    if m:
        edition = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    short = ""
    low = code.lower()
    for kw, sh in _SHORT_MAP:
        if kw.lower() in low:
            short = sh
            break
    return dict(code=code, code_short=short or code, law_no=law_no,
               doc_id=doc_id, edition=edition, partial=doc_id in PARTIAL_DOC_IDS)


def _extract_pdf(path: Path) -> str:
    with fitz.open(path) as doc:
        return "\n".join(page.get_text() for page in doc)


def _extract_htm(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    return BeautifulSoup(raw, "lxml").get_text("\n")


def _strip_footer(text: str) -> str:
    """Прибирає службовий футер zakon.rada ("Публікації документа ...") в кінці."""
    idx = text.rfind("Публікації документа")
    if idx > len(text) * 0.5:   # тільки якщо це справді хвіст документа
        text = text[:idx]
    return text


def clean_text(text: str) -> str:
    text = _norm(text)
    text = _strip_footer(text)
    # прибрати надлишкові порожні рядки/пробіли
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_document(path: Path) -> Document:
    raw = _extract_pdf(path) if path.suffix.lower() == ".pdf" else _extract_htm(path)
    text = clean_text(raw)
    meta = parse_filename(path)
    return Document(path=path, text=text, **meta)


def parse_all(data_dir: Path) -> list[Document]:
    docs = []
    for p in sorted(data_dir.glob("*")):
        if p.suffix.lower() in (".pdf", ".htm", ".html"):
            docs.append(parse_document(p))
    return docs
