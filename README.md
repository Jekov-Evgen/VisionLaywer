# VisionLawyer

A legal RAG assistant over the codes (codices) of Ukraine. It answers **in Ukrainian** with
citations to specific articles, grounded strictly in the source code texts in `data_laywer/codex`.

## Stack
- Parsing: PyMuPDF (PDF), BeautifulSoup4 (HTM)
- Chunking: per article (`Стаття N`) + metadata (code, law number, article, edition date)
- Embeddings: OpenAI `text-embedding-3-large`
- Vector store: ChromaDB (local, `./chroma_db`)
- Answer LLM: OpenAI `gpt-5.5`
- App: FastAPI backend + JS chat UI, wrapped in Electron for a single-user desktop app

## Setup
The OpenAI key lives in `.env` (note the non-standard variable name `OPENAIAPI`, not `OPENAI_API_KEY`):
```
OPENAIAPI=sk-...
```

```bash
.venv/bin/pip install -r requirements.txt
```

## Indexing
```bash
PYTHONPATH=src python -m visionlawyer.ingest            # incremental (skips already indexed)
PYTHONPATH=src python -m visionlawyer.ingest --reset    # from scratch
# fast, if your tier allows a high TPM:
PYTHONPATH=src VL_EMBED_TPM=1000000 python -m visionlawyer.ingest
```

## Run

### CLI (debug)
```bash
PYTHONPATH=src python -m visionlawyer.cli
```

### Web app (FastAPI + chat UI)
```bash
PYTHONPATH=src .venv/bin/python -m app.server      # then open http://127.0.0.1:8000
```

### Desktop app (Electron)
```bash
cd desktop
npm install
npm start            # launches the Python backend and opens the window
npm run build:win    # package a Windows .exe (electron-builder + PyInstaller)
```

## Known data limitations
Three codes in the folder are partial downloads (only the first zakon.rada page) — flagged with
`partial=true` in metadata; the assistant warns about incompleteness:
- КУпАП (up to art. 211), Митний (up to art. 590), Податковий (up to art. 346).
To fix: drop the full versions into `data_laywer/codex` and re-run the ingest.

## Project layout
```
src/visionlawyer/   # RAG core: parsing, chunking, embeddings, store, retriever, rag, cli
app/                # FastAPI backend + web chat UI (static)
desktop/            # Electron wrapper for the single-user desktop app / .exe
data_laywer/codex/  # source code texts (PDF/HTM)
chroma_db/          # persisted vector index (gitignored)
```
