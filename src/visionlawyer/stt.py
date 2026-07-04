"""Розпізнавання голосових повідомлень (Whisper).

Telegram надсилає voice як OGG/Opus. OpenAI приймає ogg — передаємо байти
з іменем файлу, щоб визначився формат.
"""
from __future__ import annotations

import io

from .config import STT_MODEL, get_client


def transcribe(audio_bytes: bytes, filename: str = "voice.ogg", client=None) -> str:
    """Повертає розпізнаний текст голосового повідомлення (українською як є)."""
    client = client or get_client()
    buf = io.BytesIO(audio_bytes)
    buf.name = filename
    resp = client.audio.transcriptions.create(
        model=STT_MODEL,
        file=buf,
        language="uk",
    )
    return (getattr(resp, "text", "") or "").strip()