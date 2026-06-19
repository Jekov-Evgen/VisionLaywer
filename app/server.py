"""FastAPI backend for VisionLawyer.

Exposes POST /api/ask (wraps the RAG core) and serves the static chat UI at /.

Run:  PYTHONPATH=src python -m app.server
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# дозволяє запуск як `python -m app.server` без встановлення пакета
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import logging
import tempfile
import traceback

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from visionlawyer import config
from visionlawyer.rag import answer
from visionlawyer.store import get_collection

# Маркер версії збірки — щоб бачити у застосунку, що запущено саме новий білд.
BUILD = "0.2.0"

# Лог-файл у системному TEMP (на Windows: %TEMP%\visionlawyer.log) — туди пишемо реальні помилки.
LOG_PATH = Path(tempfile.gettempdir()) / "visionlawyer.log"
logging.basicConfig(
    filename=str(LOG_PATH), level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8",
)
log = logging.getLogger("visionlawyer")
try:
    _key = config.get_api_key()
    _keyinfo = f"present(len={len(_key)})"
except Exception as _e:  # noqa: BLE001
    _keyinfo = f"MISSING ({_e})"
log.info("START build=%s frozen=%s key=%s chroma=%s", BUILD, config.FROZEN, _keyinfo, config.CHROMA_DIR)

# У запакованому застосунку (PyInstaller) статика лежить у sys._MEIPASS/web.
WEB_DIR = (config.MEIPASS / "web") if config.FROZEN else (Path(__file__).resolve().parent / "web")

app = FastAPI(title="VisionLawyer")

_state: dict = {}


def _ensure_ready():
    if "client" not in _state:
        _state["client"] = config.get_client()
        _state["collection"] = get_collection()
    return _state["client"], _state["collection"]


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str
    sources: list[str]


@app.exception_handler(Exception)
async def all_errors(request: Request, exc: Exception):
    # Жодного голого "Internal Server Error" — завжди JSON із текстом помилки.
    log.error("UNHANDLED %s\n%s", exc, traceback.format_exc())
    return JSONResponse(
        status_code=200,
        content={"answer": f"Помилка сервера: {type(exc).__name__}: {exc}", "sources": []},
    )


@app.get("/api/health")
def health():
    try:
        coll = get_collection()
        return {"ok": True, "indexed": coll.count(), "model": config.CHAT_MODEL,
                "build": BUILD, "log": str(LOG_PATH)}
    except Exception as e:  # noqa: BLE001
        log.error("HEALTH FAIL %s\n%s", e, traceback.format_exc())
        return {"ok": False, "error": str(e), "build": BUILD, "log": str(LOG_PATH)}


@app.post("/api/ask", response_model=AskResponse)
def ask(req: AskRequest):
    question = (req.question or "").strip()
    if not question:
        return AskResponse(answer="Введіть, будь ласка, питання.", sources=[])
    try:
        client, collection = _ensure_ready()
        if collection.count() == 0:
            return AskResponse(
                answer="Індекс порожній. Спочатку виконайте індексацію (python -m visionlawyer.ingest).",
                sources=[],
            )
        res = answer(question, client=client, collection=collection)
        return AskResponse(answer=res["answer"], sources=res["sources"])
    except Exception as e:  # noqa: BLE001 — повертаємо помилку як JSON, а не голий 500
        log.error("ASK FAIL %s\n%s", e, traceback.format_exc())
        return AskResponse(answer=f"Помилка обробки запиту: {type(e).__name__}: {e}", sources=[])


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/", StaticFiles(directory=WEB_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("VL_HOST", "127.0.0.1")
    port = int(os.getenv("VL_PORT", "8000"))
    uvicorn.run(app, host=host, port=port, log_level="info")
