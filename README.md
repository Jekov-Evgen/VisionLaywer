# VisionLawyer
 
A Telegram bot that answers legal questions over the codes (codices) of Ukraine. It replies
**in Ukrainian** with citations to specific articles, grounded strictly in the source code texts.

## Features
- **Text Q&A** over the codes (RAG: hybrid article-lookup + semantic search).
- **LLM reranker** — pulls extra candidates then reranks them to the top-K (`VL_RERANK`).
- **Verbatim article + neighbours** — a direct article lookup returns the exact text and pulls
  the adjacent articles (N-1, N+1) into context.
- **📄 Inline “повний текст статті” buttons** under each answer — tap to get the exact article text.
- **📷 Photo understanding** — send a photo of a legal document (protocol, summons, fine); the
  bot transcribes the relevant text / article numbers and answers over the codes.
- **🎤 Voice messages** — transcribed via Whisper, then answered.
- **`/status` edition check** — compares each indexed code against the current edition on
  zakon.rada.gov.ua and flags outdated ones.
- **Dialog memory** — follow-up questions keep context; `/reset` clears it.
- **Per-user rate limit** protects the OpenAI key.
- **Legal disclaimer** appended to every answer.
- Optional **query expansion** (HyDE-style) for better recall — `VL_QUERY_EXPANSION=1`.

### Commands
`/start` — intro · `/reset` — clear dialog memory · `/status` — check code editions vs rada.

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
Then open the bot in Telegram and ask a question (or send a photo of a document).

## Run in Docker
The 269 MB `chroma_db` index and `.env` are **not** baked into the image — the index is mounted as
a volume and secrets come from `.env` via `env_file`. Build the index first (see above), then:
```bash
docker compose up -d --build      # start
docker compose logs -f            # watch logs
docker compose down               # stop
```

### Tunables (env vars, all optional)
| Var | Default | Meaning |
|-----|---------|---------|
| `VL_RERANK` | `1` | `0` = disable LLM reranking of search candidates |
| `VL_RERANK_CANDIDATES` | `14` | how many candidates to pull before reranking |
| `VL_NEIGHBORS` | `1` | `0` = don't pull adjacent articles on direct lookup |
| `VL_QUERY_EXPANSION` | `0` | `1` = expand the query with legal terms before search (extra LLM call) |
| `VL_HISTORY_TURNS` | `4` | how many past Q/A pairs to remember per chat |
| `VL_RATE_LIMIT_PER_MIN` | `8` | max requests per user per minute (`0` = off) |
| `VL_VISION_MODEL` | `=CHAT_MODEL` | model used to read photos |
| `VL_STT_MODEL` | `whisper-1` | model used to transcribe voice messages |

## Known data limitations
Three codes are partial downloads (first zakon.rada page only), flagged `partial=true`; the bot
warns about incompleteness: КУпАП (to art. 211), Митний (to art. 590), Податковий (to art. 346).
