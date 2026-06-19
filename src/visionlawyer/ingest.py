"""Пайплайн індексації: parse -> chunk -> embed -> Chroma.

Возобновлюваний: вже записані статті пропускаються, тому при обриві просто
запустіть знову. Throttle під ліміт TPM (config.EMBED_TPM).

Запуск:        python -m visionlawyer.ingest
Заново з нуля: python -m visionlawyer.ingest --reset
Швидко (Tier1): VL_EMBED_TPM=1000000 python -m visionlawyer.ingest
"""
from __future__ import annotations

import sys
import time

# Windows-консоль (cp1252) не виводить кирилицю в print() -> примусовий UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

from . import config
from .parsing import parse_all
from .chunking import chunk_all
from .embeddings import token_batches, embed_batch, make_limiter
from .store import get_collection, add_chunks, existing_ids


def main(reset: bool = False) -> None:
    print("1) Парсинг документів...")
    docs = parse_all(config.DATA_DIR)
    print(f"   документів: {len(docs)}")

    print("2) Чанкінг по статтях...")
    chunks = chunk_all(docs)
    by_id = {c.id: c for c in chunks}
    print(f"   чанків: {len(chunks)}")

    coll = get_collection(reset=reset)
    done = set() if reset else existing_ids(coll)
    pending = [c for c in chunks if c.id not in done]
    print(f"3) Вже у Chroma: {len(done)} | до індексації: {len(pending)}")
    if not pending:
        print(f"Готово. У колекції записів: {coll.count()}")
        return

    print(f"4) Ембединги ({config.EMBED_MODEL}), TPM={config.EMBED_TPM}...")
    client = config.get_client()
    limiter = make_limiter(config.EMBED_TPM)
    texts = [c.text for c in pending]

    total_tok = 0
    n_done = 0
    t0 = time.time()
    for idxs, batch_texts, tok in token_batches(texts):
        limiter.acquire(tok)
        vectors = embed_batch(client, batch_texts, model=config.EMBED_MODEL)
        sel = [pending[i] for i in idxs]
        add_chunks(
            coll,
            ids=[c.id for c in sel],
            documents=batch_texts,
            embeddings=vectors,
            metadatas=[c.metadata() for c in sel],
        )
        n_done += len(sel)
        total_tok += tok
        elapsed = time.time() - t0
        rate = total_tok / elapsed if elapsed else 0
        eta = (len(pending) - n_done) / (n_done / elapsed) if n_done else 0
        print(f"   {n_done}/{len(pending)} статей | {total_tok} ток | "
              f"{rate*60:.0f} ток/хв | ETA ~{eta/60:.0f} хв", flush=True)

    print(f"Готово. У колекції записів: {coll.count()}")


if __name__ == "__main__":
    main(reset="--reset" in sys.argv)
