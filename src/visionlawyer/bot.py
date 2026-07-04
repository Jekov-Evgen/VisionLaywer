"""Telegram-бот VisionLawyer: питання -> RAG -> відповідь українською з посиланнями на статті.

Уміє:
- відповідати на текстові питання (RAG по кодексах України);
- розпізнавати ФОТО юридичних документів (протокол, повістка, штраф) і відповідати по них;
- пам'ятати контекст діалогу (уточнення), /reset — очистити;
- обмежує кількість запитів на користувача (захист ключа OpenAI).

Токен бота — у .env: TGBOT=...  (отримати у @BotFather).
Запуск:  PYTHONPATH=src python -m visionlawyer.bot
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import defaultdict, deque

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import config, rada
from .rag import answer
from .retriever import get_article_text
from .stt import transcribe
from .store import get_collection
from .vision import extract_from_image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("visionlawyer.bot")

TG_LIMIT = 4096

WELCOME = (
    "⚖️ Вітаю! Я — VisionLawyer, юридичний асистент за кодексами України.\n\n"
    "• Постав питання простими словами або вкажи статтю — відповім за текстом кодексів "
    "і дам посилання на статті.\n"
    "• 📷 Надішли ФОТО документа (протокол, повістка, штраф) — розпізнаю і поясню.\n"
    "• 🎤 Надішли ГОЛОСОВЕ — розпізнаю і відповім.\n"
    "• Під відповіддю — кнопки «повний текст статті».\n"
    "• Я пам'ятаю контекст розмови; /reset — почати заново; /status — актуальність кодексів.\n\n"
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


def _rate_limited(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    """True, якщо користувач перевищив ліміт запитів за останню хвилину."""
    limit = config.RATE_LIMIT_PER_MIN
    if limit <= 0:
        return False
    hits: dict[int, deque] = context.application.bot_data.setdefault("rate", defaultdict(deque))
    dq = hits[user_id]
    now = time.time()
    while dq and now - dq[0] > 60:
        dq.popleft()
    if len(dq) >= limit:
        return True
    dq.append(now)
    return False


def _remember(context: ContextTypes.DEFAULT_TYPE, question: str, reply: str) -> None:
    """Зберігає пару (питання, відповідь) у пам'ять чату, обрізаючи до HISTORY_TURNS."""
    hist: deque = context.chat_data.setdefault("history", deque(maxlen=config.HISTORY_TURNS * 2))
    hist.append({"role": "user", "content": question})
    hist.append({"role": "assistant", "content": reply})


async def _run_answer(context: ContextTypes.DEFAULT_TYPE, question: str) -> dict:
    client = context.application.bot_data["client"]
    coll = context.application.bot_data["collection"]
    history = list(context.chat_data.get("history", []))
    return await asyncio.to_thread(
        answer, question, client=client, collection=coll, history=history
    )


def _article_buttons(res: dict) -> InlineKeyboardMarkup | None:
    """Кнопки «повний текст статті» за унікальними (кодекс, стаття) з результатів."""
    seen, rows = set(), []
    for h in res.get("hits", []):
        m = h.get("meta", {})
        cs, art = m.get("code_short"), m.get("article")
        if not (cs and art) or art == "0" or (cs, art) in seen:
            continue
        seen.add((cs, art))
        data = f"art|{cs}|{art}"
        if len(data.encode()) <= 64:   # ліміт Telegram на callback_data
            rows.append([InlineKeyboardButton(f"📄 ст.{art} {cs}", callback_data=data)])
        if len(rows) >= 6:
            break
    return InlineKeyboardMarkup(rows) if rows else None


async def _reply(update: Update, res: dict) -> str:
    text = res["answer"] or "Не вдалося сформувати відповідь."
    if res.get("sources"):
        text += "\n\n📎 Джерела: " + "; ".join(res["sources"])
    body = text
    text += "\n\n" + config.DISCLAIMER
    chunks = _split(text)
    markup = _article_buttons(res)
    for i, chunk in enumerate(chunks):
        # клавіатуру чіпляємо лише до останнього повідомлення
        await update.message.reply_text(
            chunk, reply_markup=markup if i == len(chunks) - 1 else None
        )
    return body


async def on_article_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Callback кнопки: показати ДОСЛІВНИЙ повний текст статті."""
    q = update.callback_query
    await q.answer()
    try:
        _, cs, art = q.data.split("|", 2)
    except ValueError:
        return
    coll = context.application.bot_data["collection"]
    got = await asyncio.to_thread(get_article_text, coll, cs, art)
    if not got:
        await q.message.reply_text(f"Не знайшов повний текст ст.{art} {cs}.")
        return
    head = f"📄 Повний текст — ст. {art} {cs}:\n\n"
    for chunk in _split(head + got["text"]):
        await q.message.reply_text(chunk)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(WELCOME)


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.chat_data.pop("history", None)
    await update.message.reply_text("🧹 Контекст розмови очищено. Постав нове питання.")


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    question = (update.message.text or "").strip()
    if not question:
        return
    if _rate_limited(context, update.effective_user.id):
        await update.message.reply_text("⏳ Забагато запитів. Спробуйте за хвилину.")
        return
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        res = await _run_answer(context, question)
    except Exception as e:  # noqa: BLE001
        log.exception("answer failed")
        await update.message.reply_text(f"Помилка обробки запиту: {type(e).__name__}: {e}")
        return
    reply = await _reply(update, res)
    _remember(context, question, reply)


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if _rate_limited(context, update.effective_user.id):
        await update.message.reply_text("⏳ Забагато запитів. Спробуйте за хвилину.")
        return
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        photo = update.message.photo[-1]  # найбільша версія
        tg_file = await photo.get_file()
        image_bytes = bytes(await tg_file.download_as_bytearray())
        client = context.application.bot_data["client"]
        extracted = await asyncio.to_thread(extract_from_image, image_bytes, "image/jpeg", client)
    except Exception as e:  # noqa: BLE001
        log.exception("photo processing failed")
        await update.message.reply_text(f"Не вдалося обробити фото: {type(e).__name__}: {e}")
        return

    await update.message.reply_text("📄 Розпізнано на фото:\n" + extracted)

    caption = (update.message.caption or "").strip()
    question = (
        f"Документ (розпізнано з фото): {extracted}\n\n"
        f"Питання користувача: {caption}" if caption
        else f"Поясни юридичну ситуацію за цим документом і які статті застосовні:\n{extracted}"
    )
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        res = await _run_answer(context, question)
    except Exception as e:  # noqa: BLE001
        log.exception("answer failed")
        await update.message.reply_text(f"Помилка обробки запиту: {type(e).__name__}: {e}")
        return
    reply = await _reply(update, res)
    _remember(context, question, reply)


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if _rate_limited(context, update.effective_user.id):
        await update.message.reply_text("⏳ Забагато запитів. Спробуйте за хвилину.")
        return
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    voice = update.message.voice or update.message.audio
    try:
        tg_file = await voice.get_file()
        audio_bytes = bytes(await tg_file.download_as_bytearray())
        client = context.application.bot_data["client"]
        question = await asyncio.to_thread(transcribe, audio_bytes, "voice.ogg", client)
    except Exception as e:  # noqa: BLE001
        log.exception("voice processing failed")
        await update.message.reply_text(f"Не вдалося розпізнати голос: {type(e).__name__}: {e}")
        return
    if not question:
        await update.message.reply_text("Не розчув питання. Спробуйте ще раз.")
        return
    await update.message.reply_text(f"🎤 Розпізнано: {question}")
    try:
        res = await _run_answer(context, question)
    except Exception as e:  # noqa: BLE001
        log.exception("answer failed")
        await update.message.reply_text(f"Помилка обробки запиту: {type(e).__name__}: {e}")
        return
    reply = await _reply(update, res)
    _remember(context, question, reply)


def _indexed_codes(collection) -> list[dict]:
    """Унікальні кодекси в індексі: (code, code_short, law_no, edition, partial)."""
    got = collection.get(include=["metadatas"])
    seen, out = set(), []
    for m in got.get("metadatas", []):
        key = m.get("code_short")
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "code": m.get("code"), "code_short": key, "law_no": m.get("law_no"),
            "edition": m.get("edition"), "partial": m.get("partial"),
        })
    return sorted(out, key=lambda d: d["code_short"] or "")


def _status_report(collection) -> str:
    lines = ["📚 Стан кодексів (проіндексована vs поточна редакція на rada):\n"]
    for c in _indexed_codes(collection):
        r = rada.check(c["law_no"], c["edition"])
        if not r["ok"]:
            mark = "❔ не вдалося перевірити"
        elif r["outdated"]:
            mark = f"⚠️ є новіша: {r['latest']}"
        else:
            mark = "✅ актуально"
        partial = " (неповний текст)" if c["partial"] else ""
        lines.append(f"• {c['code_short']}{partial}: {c['edition']} — {mark}")
    return "\n".join(lines)


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    coll = context.application.bot_data["collection"]
    try:
        text = await asyncio.to_thread(_status_report, coll)
    except Exception as e:  # noqa: BLE001
        log.exception("status failed")
        text = f"Не вдалося отримати статус: {type(e).__name__}: {e}"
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
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CallbackQueryHandler(on_article_button, pattern=r"^art\|"))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    log.info("VisionLawyer bot started (indexed=%s)", app.bot_data["collection"].count())
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()