# VisionLawyer

A Telegram bot that answers legal questions over the codes (codices) of Ukraine. It replies
**in Ukrainian** with citations to specific articles, grounded strictly in the source code texts.

## Stack
- Parsing: PyMuPDF (PDF), BeautifulSoup4 (HTM)
- Chunking: per article (`Стаття N`) + metadata (code, law number, article, edition)
- Embeddings: OpenAI `text-embedding-3-large`
- Vector store: ChromaDB (local, `./chroma_db`)
- Answer LLM: OpenAI `gpt-5.5`
- Interface: Telegram bot (`python-telegram-bot`)

## Setup
`.env` in the project root:
```
OPENAIAPI=sk-...            # OpenAI key (note: non-standard name OPENAIAPI)
TGBOT=...                   # Telegram bot token from @BotFather
```

```bash
.venv/bin/pip install -r requirements.txt
```

## Build the index (once)
```bash
PYTHONPATH=src python -m visionlawyer.ingest          # incremental
PYTHONPATH=src python -m visionlawyer.ingest --reset  # from scratch
```

## Run the bot
```bash
PYTHONPATH=src python -m visionlawyer.bot
```
Then open the bot in Telegram and ask a question.

## Known data limitations
Three codes are partial downloads (first zakon.rada page only), flagged `partial=true`; the bot
warns about incompleteness: КУпАП (to art. 211), Митний (to art. 590), Податковий (to art. 346).
