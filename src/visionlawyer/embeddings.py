"""Обгортка над OpenAI Embeddings API.

Особливості тарифу: ліміт TPM (tokens-per-minute). Тому:
- батчі формуються за БЮДЖЕТОМ ТОКЕНІВ (не за кількістю елементів);
- є rolling-window throttle, щоб не перевищувати TPM;
- 429 (rate_limit) -> backoff; insufficient_quota -> одразу зрозуміла помилка.
"""
from __future__ import annotations

import time
from collections import deque

import tiktoken

from .config import EMBED_MODEL, EMBED_TPM, MAX_REQUEST_TOKENS, get_client

_enc = tiktoken.get_encoding("cl100k_base")


def n_tokens(text: str) -> int:
    return len(_enc.encode(text))


def token_batches(texts: list[str], max_tokens: int = MAX_REQUEST_TOKENS,
                  max_items: int = 2048):
    """Розбиває тексти на батчі під бюджет токенів. Yield (indices, texts, tok)."""
    idx, batch, tok = [], [], 0
    counts = [n_tokens(t) for t in texts]
    for i, (t, c) in enumerate(zip(texts, counts)):
        if batch and (tok + c > max_tokens or len(batch) >= max_items):
            yield idx, batch, tok
            idx, batch, tok = [], [], 0
        idx.append(i)
        batch.append(t)
        tok += c
    if batch:
        yield idx, batch, tok


class _TPMLimiter:
    """Rolling 60s вікно: не дає сумі токенів за хвилину перевищити ліміт."""

    def __init__(self, tpm: int):
        self.tpm = max(1000, int(tpm * 0.95))  # запас 5%
        self.events: deque[tuple[float, int]] = deque()

    def acquire(self, tokens: int):
        now = time.time()
        while self.events and now - self.events[0][0] > 60:
            self.events.popleft()
        used = sum(t for _, t in self.events)
        if used + tokens > self.tpm and self.events:
            sleep = 60 - (now - self.events[0][0]) + 0.1
            if sleep > 0:
                time.sleep(sleep)
        self.events.append((time.time(), tokens))


def embed_batch(client, texts: list[str], model: str = EMBED_MODEL,
                max_attempts: int = 12) -> list[list[float]]:
    for attempt in range(max_attempts):
        try:
            resp = client.embeddings.create(model=model, input=texts)
            return [d.embedding for d in resp.data]
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "insufficient_quota" in msg:
                raise RuntimeError(
                    "OpenAI: недостатньо квоти/балансу за цим ключем (insufficient_quota). "
                    "Поповніть рахунок або вкажіть інший ключ у .env (OPENAIAPI)."
                ) from e
            if attempt == max_attempts - 1:
                raise
            wait = min(30, 2 ** min(attempt, 5))
            print(f"    retry ({e.__class__.__name__}), wait {wait}s...", flush=True)
            time.sleep(wait)
    return []


def make_limiter(tpm: int = EMBED_TPM) -> _TPMLimiter:
    return _TPMLimiter(tpm)


def embed_query(text: str, client=None, model: str = EMBED_MODEL) -> list[float]:
    client = client or get_client()
    return embed_batch(client, [text], model=model)[0]
