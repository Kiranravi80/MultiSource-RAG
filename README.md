# Multi-Source RAG Chatbot (Groq LLM)

A single-screen, ChatGPT-style chat app where you drop **any kind of file** (or
connect a database) directly into the chat input, and immediately ask
questions about it — grounded, cited answers, powered by **Groq** for LLM
inference and **MongoDB Atlas** for storage + vector search.

- No login, no accounts, no auth screens anywhere.
- Multiple isolated chat threads, each with its own sources + memory.
- Everything persists locally in MongoDB (Atlas free tier) across reloads.

---

## 1. Architecture at a glance

```
frontend (React + Vite)  ── SSE stream ──▶  backend (FastAPI)
                                                 │
                        ┌────────────────────────┼─────────────────────────┐
                        ▼                        ▼                         ▼
                 Groq API                MongoDB Atlas (M0)         Object storage
        (chat / vision / whisper)   chats, messages, sources,     (optional, R2/B2 —
                                     chunks + $vectorSearch,        only for large
                                     GridFS for raw files           audio/video files)
```

- **Backend:** FastAPI (Python) — `/ingest`, `/chat`, `/chats` endpoints.
- **LLM:** Groq — chat completions (Llama 3.3 70B), vision (Llama vision
  model) for images/video frames, Whisper (`whisper-large-v3`) for audio/video
  transcription.
- **Embeddings:** local, free, CPU-only `sentence-transformers/all-MiniLM-L6-v2`
  (Groq doesn't serve an embeddings endpoint) — swappable via `.env`.
- **Database:** MongoDB Atlas (free M0 cluster) for *everything*: chat
  threads, messages, source metadata, chunk text + embeddings (searched via
  **Atlas Vector Search**), and raw file bytes (via **GridFS**).
- **Object storage (optional):** Cloudflare R2 / Backblaze B2 for large
  audio/video files that would otherwise eat into the 512MB Atlas free tier.
- **Frontend:** React (Vite) single-page chat UI — sidebar of chat threads,
  message list, and one input bar that supports typed text, drag-and-drop /
  paperclip file attachment, and a small "Add DB source" modal.

---

## 2. Prerequisites

| Requirement | Why | Where to get it |
|---|---|---|
| **Groq API key** | LLM chat, vision, Whisper | https://console.groq.com/keys (free tier available) |
| **MongoDB Atlas account + free M0 cluster** | Storage + Vector Search | https://www.mongodb.com/cloud/atlas/register |
| Python 3.10+ | backend runtime | |
| Node.js 18+ | frontend runtime | |
| `ffmpeg` | audio extraction from video | `apt install ffmpeg` / `brew install ffmpeg` |
| `tesseract-ocr` (optional) | OCR fallback if Groq vision call fails | `apt install tesseract-ocr` / `brew install tesseract` |

You do **not** need Docker, Postgres, Redis, or any hosted auth provider.

---

## 3. One-time setup

### 3.1 Create your Atlas cluster + Vector Search index

1. Create a free M0 cluster on Atlas, create a DB user, and allow network
   access from your IP (or `0.0.0.0/0` for local dev).
2. Copy the connection string (`mongodb+srv://...`).
3. After you've configured `.env` (next step), run once:

   ```bash
   cd backend
   python -m app.scripts.create_vector_index
   ```

   This creates the `chunks_vector_index` Atlas Vector Search index used for
   retrieval. It can take ~1 minute to finish building (check the Atlas UI →
   your cluster → **Search** tab). If this step is skipped, the app still
   works — it transparently falls back to in-Python brute-force cosine
   similarity search — but Atlas Vector Search is faster and is the intended
   production path.

### 3.2 Configure environment variables

```bash
cp .env.example .env
```

Fill in at minimum:

```
GROQ_API_KEY=...
MONGODB_URI=mongodb+srv://...
```

Everything else has sensible defaults. See [`.env.example`](./.env.example)
for the full list, including the optional object-storage variables (only
needed if you expect audio/video files bigger than `LARGE_FILE_THRESHOLD_MB`,
default 20MB).

> ⚠️ Groq model names change over time. Verify the current chat / vision /
> Whisper model names in the [Groq docs](https://console.groq.com/docs/models)
> and update `GROQ_CHAT_MODEL` / `GROQ_VISION_MODEL` / `GROQ_WHISPER_MODEL`
> in `.env` if needed.

---

## 4. Running it

### Option A — one command (no Docker)

```bash
./run.sh          # macOS/Linux
run.bat           # Windows
```

This sets up a Python virtualenv, installs backend deps, installs frontend
deps, and starts both:
- Backend: http://localhost:8000
- Frontend: http://localhost:5173 ← open this

### Option B — Docker Compose

```bash
docker compose up --build
```

(MongoDB itself is **not** containerized — the project is built around Atlas
Vector Search, which isn't available on a local/self-hosted `mongod`. Point
`MONGODB_URI` in `.env` at your Atlas cluster either way.)

---

## 5. Using the app

1. Open the frontend. A first chat thread is created automatically.
2. Drop a file into the message box (paperclip icon or drag-and-drop), or
   click the 🗄️ icon to paste a Postgres/MySQL/SQLite connection string.
3. Watch the inline system message: `✅ Added "quarterly_report.pdf" (42 chunks indexed)`.
4. Ask a question in the same chat — answers cite the exact
   file/page/sheet/timestamp/table they came from.
5. Add more sources over time — retrieval automatically searches across
   everything added to that chat.
6. Use the sidebar to create additional isolated chat threads, rename, or
   delete them. Each thread's messages + sources persist across reloads.

---

## 6. Supported source types

| Type | Formats | How it's handled |
|---|---|---|
| Documents | PDF, DOCX, PPTX | Text + table extraction, chunked per page/slide, embedded |
| Spreadsheets | XLSX, CSV | Row-batch chunking for semantic search **and** a text-to-pandas fallback for aggregate/statistical questions (sum, avg, group-by, etc.) run against the real dataframe |
| Databases | SQLite, Postgres, MySQL | Schema + sample rows introspected and embedded; natural-language questions routed through a Groq-generated **read-only** SQL query, executed live against your DB (data itself is never copied into Mongo) |
| Images | JPG, PNG, etc. | Groq vision model produces a rich text description (OCR text included); falls back to local Tesseract OCR if the vision call fails |
| Audio | MP3, WAV, M4A | Transcribed via Groq Whisper (`whisper-large-v3`), chunked with timestamp ranges |
| Video | MP4, MOV | Audio track extracted (ffmpeg) → transcribed via Whisper; a few sampled frames are also described via the vision model and merged into the same knowledge base |

Every chunk stores rich metadata (filename, type, page/slide/sheet/row/
timestamp/table) so every answer can cite an exact location.

---

## 7. RAG pipeline details

- **Chunking:** recursive/paragraph-aware chunking (~500–800 tokens, ~100
  token overlap) for free text; row-batch chunking for tabular data;
  schema+sample-row chunking for DB sources.
- **Retrieval:** hybrid — Atlas `$vectorSearch` (top-k, filtered by
  `chat_id`) plus a lightweight keyword/regex boost for exact-term matches.
- **Routing:** a small Groq call classifies each question as `sql` (needs a
  connected DB), `pandas` (needs an aggregate computation over a
  spreadsheet), or `semantic` (needs vector search over the chunk store) —
  and runs the appropriate path (or both, merged into one context).
- **Prompting:** the system prompt instructs the model to answer only from
  retrieved context + conversation memory, cite `[filename, location]` for
  every claim, and say "I don't have that information in the uploaded
  sources" when nothing relevant is retrieved.
- **Memory:** full history is persisted in Mongo; each `/chat` call feeds the
  model a rolling window of the last ~8 raw turns plus an LLM-generated
  running summary of everything older, keeping long conversations within the
  context window.

---

## 8. Data model (MongoDB collections)

- `chats` — `chat_id`, `title`, `created_at`, `updated_at`, rolling memory summary
- `messages` — `chat_id`, `role`, `content`, `timestamp`, `cited_sources`
- `sources` — `chat_id`, `filename`, `type`, `status`, `chunk_count`, `file_ref` (GridFS id or object-store key), `extra` (schema/connection info for DB sources, sheet cache path for spreadsheets)
- `chunks` — `chat_id`, `source_id`, `chunk_text`, `metadata`, `embedding` (vector field indexed by Atlas Vector Search)
- `sql_query_log` — audit log of generated SQL against connected external databases

No `users` collection, no session/auth tokens exist anywhere in the schema.

---

## 9. Extending to a new source type

The ingestion pipeline is intentionally modular (`backend/app/ingestion/`).
To add a new type — say, EPUB files:

1. **Write a parser** in a new file, e.g. `backend/app/ingestion/epub.py`,
   that takes raw `bytes` and returns a list of
   `{"text": ..., "metadata": {...}}` blocks (metadata should carry whatever
   "location" concept makes sense for citations — e.g. chapter number).
2. **Register the extension** in `backend/app/ingestion/pipeline.py`:
   - add the extension to a new `EPUB_EXT = {".epub": "epub"}` mapping and
     include it in `detect_type()`
   - add a branch in `ingest_file()` that calls your parser, then feeds each
     block's text through `recursive_chunk_text()` (reuse the existing
     chunker for free text) and appends to `chunk_dicts`
3. That's it — chunking → embedding (`embeddings.py`) → storage
   (`vector_store.insert_chunks`) → retrieval (`rag.py`) → citation
   formatting (`_location_str` in `rag.py`, add an `elif "chapter" in meta`
   branch) all already work generically once you're producing
   `{"text", "metadata"}` chunks.
4. If the new type needs **structured** queries (like spreadsheets/DBs
   instead of pure semantic search), add a classifier branch in
   `rag.classify_question()` and a corresponding handler in
   `rag.build_structured_context()`.
5. Update the frontend's `TYPE_ICON` map in
   `frontend/src/components/SourceChips.jsx` for a nicer icon (optional —
   falls back to a generic 📎).

No other part of the app needs to change — the chat endpoint, memory, vector
search, and UI are all source-type-agnostic.

---

## 10. Notes, limits & safety

- File size limit: `MAX_UPLOAD_MB` (default 200MB) — files above this are
  rejected with a clear inline chat error instead of failing silently.
- Large audio/video files (> `LARGE_FILE_THRESHOLD_MB`, default 20MB) are
  routed to the configured object store (R2/B2) if set; otherwise they're
  rejected with an explanatory error rather than silently overflowing the
  Atlas free tier.
- All generated SQL against connected external databases is verified
  read-only (`SELECT`/`WITH` only, blocklist on `INSERT/UPDATE/DELETE/DROP/
  ALTER/...`) before execution.
- This is designed as a self-hosted single-user local tool: there is no
  authentication, no per-user isolation beyond `chat_id`, and it should not
  be exposed directly to the public internet without adding your own network
  boundary (e.g. keep it behind localhost / a private VPN).
