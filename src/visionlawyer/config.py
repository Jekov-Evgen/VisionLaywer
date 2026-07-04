"""Конфігурація VisionLawyer: шляхи, моделі, ключ OpenAI.

Ключ зберігається в .env під НЕстандартним ім'ям `OPENAIAPI` (не OPENAI_API_KEY),
тому читаємо саме його.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# --- Шляхи ---
# У запакованому застосунку (PyInstaller) ресурси лежать у sys._MEIPASS.
FROZEN = getattr(sys, "frozen", False)
MEIPASS = Path(getattr(sys, "_MEIPASS", "")) if FROZEN else None
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data_laywer" / "codex"
# CHROMA_DIR можна перевизначити через env (потрібно у запакованому desktop-застосунку).
CHROMA_DIR = Path(os.getenv("VL_CHROMA_DIR", str(PROJECT_ROOT / "chroma_db")))
COLLECTION_NAME = "ukr_codex"

# --- Моделі OpenAI ---
EMBED_MODEL = "text-embedding-3-large"
# Проект OpenAI дозволяє лише gpt-5.5 (reasoning-модель). Вона ж мультимодальна —
# використовуємо її і для розпізнавання фото (VISION_MODEL).
CHAT_MODEL = os.getenv("VL_CHAT_MODEL", "gpt-5.5")
VISION_MODEL = os.getenv("VL_VISION_MODEL", CHAT_MODEL)

# --- Розпізнавання голосу: ЛОКАЛЬНА модель (faster-whisper, CPU) ---
# Проект OpenAI не має доступу до whisper-1, тому STT робимо локально — без мережі й ключа.
# Розмір моделі: tiny/base/small/medium (base — компроміс якість/швидкість/розмір).
# Модель запікається в Docker-образ під час build (див. Dockerfile), тож працює офлайн.
STT_LOCAL_MODEL = os.getenv("VL_STT_MODEL", "base")
STT_COMPUTE = os.getenv("VL_STT_COMPUTE", "int8")   # int8 — швидко на CPU
STT_LANG = os.getenv("VL_STT_LANG", "") or None      # порожньо = автовизначення (uk/ru)

# --- Параметри RAG ---
TOP_K = 6
MAX_ARTICLE_TOKENS = 1500      # статті довші — ріжемо на під-чанки
SUBCHUNK_OVERLAP_TOKENS = 150

# Реранкер: беремо більше кандидатів семантично, LLM переранжовує до TOP_K.
RERANK = os.getenv("VL_RERANK", "1") == "1"
RERANK_CANDIDATES = int(os.getenv("VL_RERANK_CANDIDATES", "14"))

# Підтягувати сусідні статті (N-1, N+1) при прямому lookup за номером — для контексту.
NEIGHBORS = os.getenv("VL_NEIGHBORS", "1") == "1"

# Розширення запиту (HyDE-стиль): додатковий виклик LLM переформульовує питання
# юридичною мовою для кращого пошуку. Підвищує recall, але додає латентність
# (ще один виклик reasoning-моделі), тому вимикається за замовчуванням.
QUERY_EXPANSION = os.getenv("VL_QUERY_EXPANSION", "0") == "1"

# --- Діалог ---
# Скільки останніх пар (питання, відповідь) тримати в пам'яті на один чат.
HISTORY_TURNS = int(os.getenv("VL_HISTORY_TURNS", "4"))

# --- Захист ключа: простий rate limit на користувача ---
RATE_LIMIT_PER_MIN = int(os.getenv("VL_RATE_LIMIT_PER_MIN", "8"))

# --- Дисклеймер (юридична пересторога) ---
DISCLAIMER = (
    "ℹ️ Це довідкова інформація за текстами кодексів, а не юридична консультація. "
    "Для важливих рішень зверніться до адвоката."
)

# Ліміти embeddings API (Tier 0 = 40000 TPM). Можна підняти через env при апгрейді тарифу:
#   VL_EMBED_TPM=1000000 python -m visionlawyer.ingest
EMBED_TPM = int(os.getenv("VL_EMBED_TPM", "40000"))
MAX_REQUEST_TOKENS = 30000     # бюджет токенів на один запит (< TPM)

# Завантажуємо .env: у dev — з кореня проєкту; у запакованому — з ресурсів/поряд із exe.
# encoding="utf-8-sig" прибирає BOM, якщо .env записаний у Windows (інакше ключ "ламається").
for _envp in [PROJECT_ROOT / ".env", MEIPASS / ".env" if MEIPASS else None,
              Path(sys.executable).parent / ".env" if FROZEN else None]:
    if _envp and _envp.exists():
        load_dotenv(_envp, encoding="utf-8-sig")


def get_api_key() -> str:
    """Повертає ключ OpenAI з .env (`OPENAIAPI`)."""
    key = os.getenv("OPENAIAPI") or os.getenv("OPENAI_API_KEY")
    # прибираємо можливий BOM/пробіли/лапки навколо значення
    key = (key or "").lstrip("﻿").strip().strip('"').strip("'")
    if not key:
        raise RuntimeError(
            "Не знайдено ключ OpenAI. Додайте OPENAIAPI=<ключ> у файл .env."
        )
    return key


def get_client():
    """Створює клієнт OpenAI з ключем із .env."""
    from openai import OpenAI

    return OpenAI(api_key=get_api_key())
