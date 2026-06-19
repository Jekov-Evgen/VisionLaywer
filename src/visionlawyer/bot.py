"""Telegram-бот VisionLawyer: питання -> RAG -> відповідь українською з посиланнями на статті.

Токен бота — у .env: TELEGRAM_TOKEN=...  (отримати у @BotFather).
Запуск:  PYTHONPATH=src python -m visionlawyer.bot
"""
from __future__ import annotations

import asyncio
import logging
import os

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import config
from .rag import answer
from .store import get_collection

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("visionlawyer.bot")

TG_LIMIT = 4096

WELCOME = (
    "⚖️ Вітаю! Я — VisionLawyer, юридичний асистент за кодексами України.\n\n"
    "Постав питання простими словами або вкажи статтю — я відповім на основі тексту "
    "кодексів і дам посилання на статті.\n\n"
    "Напр.: «Які підстави для розірвання шлюбу?» або «Що каже стаття 655 ЦК?»"
)


def _split(text: str, limit: int = TG_LIMIT) -> list[str]:
    parts, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit:
            if cur:
                parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts or [text[:limit]]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(WELCOME)


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    question = (update.message.text or "").strip()
    if not question:
        return
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        client = context.application.bot_data["client"]
        coll = context.application.bot_data["collection"]
        res = await asyncio.to_thread(answer, question, client=client, collection=coll)
        text = res["answer"] or "Не вдалося сформувати відповідь."
        if res.get("sources"):
            text += "\n\n📎 Джерела: " + "; ".join(res["sources"])
    except Exception as e:  # noqa: BLE001
        log.exception("answer failed")
        text = f"Помилка обробки запиту: {type(e).__name__}: {e}"
    for chunk in _split(text):
        await update.message.reply_text(chunk)


def main() -> None:
    token = os.getenv("TGBOT") or os.getenv("TELEGRAM_TOKEN")
    if not token:
        raise SystemExit("Додайте TGBOT=<токен> у файл .env (отримати у @BotFather).")

    app = Application.builder().token(token).build()
    app.bot_data["client"] = config.get_client()
    app.bot_data["collection"] = get_collection()
    if app.bot_data["collection"].count() == 0:
        raise SystemExit("Індекс порожній. Спочатку: python -m visionlawyer.ingest")

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    log.info("VisionLawyer bot started (indexed=%s)", app.bot_data["collection"].count())
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
