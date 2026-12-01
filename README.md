<div align="center">

# ⚖️ VisionLawyer

**A Telegram bot that answers legal questions over the codes of Ukraine and cites the exact articles.**

Ask in plain words, send a photo of a document, or record a voice message. The bot answers in Ukrainian, using only the text of the codes it has indexed.

<p>
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/OpenAI-gpt--5.5%20%7C%20embeddings--3--large-412991?style=for-the-badge&logo=openai&logoColor=white" alt="OpenAI">
  <img src="https://img.shields.io/badge/ChromaDB-vector%20store-FF6F61?style=for-the-badge" alt="ChromaDB">
  <img src="https://img.shields.io/badge/faster--whisper-local%20STT-2E7D32?style=for-the-badge" alt="faster-whisper">
  <img src="https://img.shields.io/badge/Telegram-bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram">
  <img src="https://img.shields.io/badge/Docker-ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
</p>

</div>

---

## Contents

- [Why](#why)
- [What it can do](#what-it-can-do)
- [How it works](#how-it-works)
- [Indexed codes](#indexed-codes)
- [Quick start](#quick-start)
- [Run in Docker](#run-in-docker)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Design decisions](#design-decisions)
- [Limitations](#limitations)

## Why

A general-purpose chatbot will cheerfully make up article numbers. VisionLawyer is built to avoid that:

- **Answers come from the source.** The model only sees passages retrieved from the code texts and is told to reply *"У наданих кодексах відповідь відсутня"* when the answer isn't there.
- **Every answer is traceable.** Each reply lists its sources (`ст. 655 ЦК (Цивільний кодекс України)`) and has buttons that open the **verbatim** article text.
- **It's honest about staleness.** `/status` checks every indexed code against its current edition on [zakon.rada.gov.ua](https://zakon.rada.gov.ua) and marks the ones that are out of date.

## What it can do

| | Feature | Details |
|---|---|---|
| 💬 | **Text Q&A** | Hybrid retrieval: direct article lookup plus semantic search, merged and deduplicated |
| 🎯 | **LLM reranker** | Pulls 14 semantic candidates, and the LLM reorders them before they go into the context |
| 📄 | **Verbatim articles** | Inline “📄 ст. N КОД” buttons return the exact article text, with all sub-chunks stitched back in order |
| 🧭 | **Neighbour articles** | When you name an article directly, articles N−1 and N+1 are added to the context |
| 📷 | **Photo understanding** | Send a photo of a protocol, summons or fine. A multimodal model pulls out the document type, the cited articles and a short summary, then the usual RAG pipeline answers from that |
| 🎤 | **Voice messages** | Transcribed locally with **faster-whisper** on CPU, with no API key or network needed |
| 🔍 | **`/status`** | Compares each code's indexed edition with the live edition on rada |
| 🧠 | **Dialog memory** | Remembers the last 4 Q/A pairs per chat for follow-ups; `/reset` clears it |
| 🛡️ | **Rate limit** | Limits requests per user per minute to protect the OpenAI key |
| ⚠️ | **Disclaimer** | Every answer ends with a note that it is reference information, not legal advice |
| 🔁 | **Query expansion** *(optional)* | A HyDE-style rewrite into legal language for better recall |

### Commands

| Command | Action |
|---|---|
| `/start` | Intro and examples |
| `/reset` | Clear the conversation memory |
| `/status` | Check each indexed code against its current edition on rada |

**Example questions:** *«Які підстави для розірвання шлюбу?»*, *«Що каже стаття 655 ЦК?»*, *«Яка відповідальність за ст. 130 КУпАП?»*

## How it works

### Indexing (one-off)

```mermaid
flowchart LR
    A["📁 data_laywer/codex<br/>HTM + PDF"] --> B["parsing.py<br/>BeautifulSoup · PyMuPDF<br/>+ metadata from filename"]
    B --> C["chunking.py<br/>1 chunk = 1 article<br/>long ones split at 1500 tok, 150 overlap"]
    C --> D["embeddings.py<br/>text-embedding-3-large<br/>token-budget batches · TPM throttle"]
    D --> E[("ChromaDB<br/>collection ukr_codex")]
```

- **Metadata comes from the official file names**, e.g.
  `Цивільний кодекс України - Кодекс України № 435-IV від 16.01.2003 - d119580-20260525.htm`
  → `code`, `code_short=ЦК`, `law_no=435-IV`, `doc_id`, `edition=2026-05-25`.
- **Article-level chunking** on `Стаття N` / `Стаття 212-21` headers, so every hit maps to a real article you can cite.
- **Resumable ingestion.** IDs already in Chroma are skipped, so if a run is interrupted you just start it again.
- **Rate-limit aware.** A rolling-window TPM limiter, backoff on HTTP 429, and a clear error when quota runs out.

### Answering

```mermaid
flowchart TD
    U["👤 User"] -->|text| Q
    U -->|photo| V["vision.py<br/>gpt-5.5 multimodal<br/>→ doc type, articles, summary"] --> Q
    U -->|voice| S["stt.py<br/>faster-whisper (local)"] --> Q
    Q["Question"] --> R["retriever.py"]
    R --> R1["Detect code + article<br/>«ст. 655 ЦК»"]
    R1 -->|found| D["Direct lookup<br/>+ neighbours N±1<br/>(pinned)"]
    R --> X["Optional HyDE expansion"] --> E["Semantic search<br/>14 candidates,<br/>filtered by code"]
    E --> RR["LLM rerank"]
    D --> M["Merge + dedupe"]
    RR --> M
    M --> G["rag.py<br/>gpt-5.5, strict grounding prompt<br/>+ dialog history"]
    G --> A["Answer + 📎 sources<br/>+ 📄 article buttons + disclaimer"]
```

## Indexed codes

15 documents, with `code_short` labels used for filtering and citations:

| Short | Code | Short | Code |
|---|---|---|---|
| Конституція | Конституція України | ЗК | Земельний кодекс |
| ЦК | Цивільний кодекс | ВК | Водний кодекс |
| ЦПК | Цивільний процесуальний кодекс | ЛК | Лісовий кодекс |
| КК | Кримінальний кодекс | БК | Бюджетний кодекс |
| КПК | Кримінальний процесуальний кодекс | ПК | Податковий кодекс ⚠️ |
| СК | Сімейний кодекс | МК | Митний кодекс ⚠️ |
| КЗпП | Кодекс законів про працю | КУпАП | Кодекс про адмінправопорушення ⚠️ |
| КАС | Кодекс адміністративного судочинства | | |

⚠️ These are partial texts. See [Limitations](#limitations).

## Quick start

**Requirements:** Python 3.11+ (the Docker image uses 3.13), an OpenAI API key, and a Telegram bot token from [@BotFather](https://t.me/BotFather).

```bash
git clone https://github.com/Jekov-Evgen/VisionLaywer.git
cd VisionLaywer

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```env
OPENAIAPI=sk-...        # OpenAI key (non-standard name; OPENAI_API_KEY also works)
TGBOT=123456:ABC...     # Telegram bot token
```

Build the index once, then start the bot:

```bash
PYTHONPATH=src python -m visionlawyer.ingest           # incremental
PYTHONPATH=src python -m visionlawyer.ingest --reset   # rebuild from scratch
VL_EMBED_TPM=1000000 PYTHONPATH=src python -m visionlawyer.ingest   # faster on higher API tiers

PYTHONPATH=src python -m visionlawyer.bot
```

To try out retrieval quality without Telegram, there's a terminal chat:

```bash
PYTHONPATH=src python -m visionlawyer.cli
```

## Run in Docker

The image bakes in the faster-whisper model so voice recognition works offline. The **269 MB Chroma index and `.env` are not baked in**: the index is mounted as a volume and secrets come from `env_file`.

```bash
# build the index on the host first (see above), then:
docker compose up -d --build
docker compose logs -f
docker compose down
```

Pick a different STT model size at build time:

```bash
docker compose build --build-arg STT_MODEL=small
```

## Configuration

All variables are optional and can go in `.env` or the `environment:` block of `docker-compose.yml`.

| Variable | Default | Meaning |
|---|---|---|
| `VL_CHAT_MODEL` | `gpt-5.5` | Model that writes the answers |
| `VL_VISION_MODEL` | same as chat model | Model that reads photos |
| `VL_RERANK` | `1` | `0` turns off LLM reranking |
| `VL_RERANK_CANDIDATES` | `14` | Semantic candidates pulled before reranking |
| `VL_NEIGHBORS` | `1` | `0` stops adding adjacent articles on direct lookup |
| `VL_QUERY_EXPANSION` | `0` | `1` turns on HyDE-style expansion (one extra LLM call) |
| `VL_HISTORY_TURNS` | `4` | Q/A pairs remembered per chat |
| `VL_RATE_LIMIT_PER_MIN` | `8` | Requests per user per minute (`0` = no limit) |
| `VL_STT_MODEL` | `base` | faster-whisper size: `tiny` / `base` / `small` / `medium` |
| `VL_STT_COMPUTE` | `int8` | Compute type for CPU inference |
| `VL_STT_LANG` | *(auto)* | Force the STT language, e.g. `uk` |
| `VL_EMBED_TPM` | `40000` | Embeddings tokens-per-minute budget during ingestion |
| `VL_CHROMA_DIR` | `./chroma_db` | Location of the vector store |

## Project structure

```text
VisionLaywer/
├── src/visionlawyer/
│   ├── bot.py          # Telegram handlers: text, photo, voice, buttons, /status, rate limit
│   ├── rag.py          # Grounded answer generation + source list
│   ├── retriever.py    # Code/article detection, direct lookup, neighbours, semantic search, rerank
│   ├── ingest.py       # parse → chunk → embed → Chroma (resumable)
│   ├── parsing.py      # HTM/PDF → clean text + metadata from filename
│   ├── chunking.py     # Article-level chunking with token-based sub-chunks
│   ├── embeddings.py   # Token-budget batching, TPM limiter, retry/backoff
│   ├── store.py        # ChromaDB persistent client helpers
│   ├── vision.py       # Photo → structured document summary
│   ├── stt.py          # Local faster-whisper transcription (lazy, thread-safe)
│   ├── rada.py         # Current-edition check on zakon.rada.gov.ua (stdlib only)
│   ├── cli.py          # Terminal chat for debugging retrieval
│   └── config.py       # Paths, models, tunables, .env loading
├── data_laywer/codex/  # Source code texts (HTM / PDF)
├── chroma_db/          # Prebuilt vector index (mounted into the container)
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## Design decisions

- **One chunk per article** instead of fixed-size windows. Legal answers are cited by article, so the unit you search is the unit you cite.
- **Direct hits stay pinned.** If you name *ст. 655 ЦК*, that article and its neighbours always reach the context, and only the semantic candidates are reranked.
- **Photos are summarised, not answered directly.** The vision model only extracts facts from the image, and the answer still comes from the code texts. This keeps the model from guessing from the picture.
- **Local STT.** Voice runs on faster-whisper on CPU (int8), so it doesn't depend on access to OpenAI's audio models and works offline in the container.
- **Failures degrade gracefully.** If the reranker, query expansion or the rada check fails, the bot falls back to the plain path instead of breaking the answer.

## Limitations

- **Partial texts.** Three codes contain only the first page from zakon.rada and are flagged `partial=true`. The bot warns about this in its answers:
  КУпАП (up to art. 211), Митний (up to art. 590), Податковий (up to art. 346).
- **Editions drift.** The index is a snapshot. Run `/status` and re-ingest when it flags a newer edition.
- **Not legal advice.** VisionLawyer is a reference tool. For decisions that matter, consult a lawyer.
