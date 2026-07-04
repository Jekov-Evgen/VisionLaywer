"""Розпізнавання голосових повідомлень ЛОКАЛЬНОЮ моделлю (faster-whisper, CPU).

Не потребує ключа/мережі й доступу до OpenAI-моделей. Telegram надсилає voice як
OGG/Opus — faster-whisper декодує його сам (через bundled PyAV), системний ffmpeg
не потрібен. Модель вантажиться один раз (лінива ініціалізація) і кешується.
"""
from __future__ import annotations

import os
import tempfile
import threading

from .config import STT_COMPUTE, STT_LANG, STT_LOCAL_MODEL

_model = None
_lock = threading.Lock()


def _get_model():
    """Лінива потокобезпечна ініціалізація моделі (важка, вантажимо один раз)."""
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                from faster_whisper import WhisperModel

                _model = WhisperModel(
                    STT_LOCAL_MODEL, device="cpu", compute_type=STT_COMPUTE
                )
    return _model


def transcribe(audio_bytes: bytes, filename: str = "voice.ogg") -> str:
    """Повертає розпізнаний текст голосового повідомлення."""
    model = _get_model()
    suffix = os.path.splitext(filename)[1] or ".ogg"
    with tempfile.NamedTemporaryFile(suffix=suffix) as f:
        f.write(audio_bytes)
        f.flush()
        segments, _info = model.transcribe(f.name, language=STT_LANG)
        return " ".join(s.text.strip() for s in segments).strip()