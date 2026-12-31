# AUPP Assistant

A retrieval-augmented (RAG) chatbot that answers questions about the American University of Phnom Penh using only official AUPP web pages and PDFs, and the AUPP Student Portal FAQ lists (with AUPP's permission), with source citations.

**Status:** all 7 stages complete (15 December 2026). Live (deployed 14 December 2026; website on Cloudflare since 30 December 2026): chat at https://aupp-assistant.monyrothnguon.workers.dev, API at https://aupp-assistant-api.onrender.com (staff login at `/admin`). Documentation: [architecture](docs/architecture.md), [API](docs/api.md), [evaluation](docs/evaluation.md), [deployment](docs/deployment.md).

## Prerequisites

- Python 3.11 or newer
- Docker Desktop (to run PostgreSQL locally)
- Node.js 20.19+ or 22.12+ (for the frontend; Vite 8 needs one of these)

## Local setup

All commands run from the project root unless stated otherwise.

```bash
# 1. Start PostgreSQL
docker compose up -d

# 2. Create a Python virtual environment and install dependencies
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# Optional, local development only: see "Local embeddings" below
# pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0
# pip install -r requirements-local.txt

# 3. Create your .env from the template, then set JWT_SECRET_KEY and GOOGLE_API_KEY
#    (free key: https://aistudio.google.com/apikey)
cp .env.example .env               # Windows: copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"

# 4. Create the database tables
alembic upgrade head

# 5. Create the first admin account
python -m app.scripts.create_admin --email you@example.com --password "choose-a-password" --name "Your Name"

# 6. Fetch, chunk, embed and index the official AUPP sources (app/seed_sources.py)
python -m app.scripts.ingest_seed

# 7. Start the API
uvicorn app.main:app --reload
```

Open http://localhost:8000/api/health, or the interactive API docs at http://localhost:8000/docs.

If port 8000 is already used by another program, start the API with
`uvicorn app.main:app --reload --port 8001` and use port 8001 in the URLs.
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001

On Windows, `--reload` sometimes fails to finish reloading after a code change,
and the old code keeps answering. If a change seems to have no effect, stop the
server (Ctrl+C) and start it again.

## Running the chat website

In a second terminal, with the API running:

```bash
cd frontend
npm install
cp .env.example .env.local         # Windows: copy .env.example .env.local
# If the API runs on port 8001, set VITE_API_URL=http://localhost:8001 in .env.local
npm run dev
```

Open http://localhost:5173. The website must run on port 5173, the origin the
API allows in `CORS_ORIGINS`. `npm run build` type-checks the code and writes the
production build to `frontend/dist/`.

The website has:

- **Chat:** suggested questions, streaming answers with a typing indicator,
  source cards for the sources each answer cites (a PDF opens at the right page),
  thumbs up/down with an optional reason, "Try again" after an error, and New chat.
- **About:** where answers come from, that they can be wrong, and that
  questions go to Google Gemini, so users shouldn't enter personal information.
- **No visitor accounts.** The chatbot is meant for the public AUPP website, so
  anyone can use it without logging in. The current conversation is kept in the
  browser tab: it survives a reload and is cleared when the tab closes or on
  New chat (good for shared campus computers).
- **Admin dashboard** (`/admin`, with a "Staff login" form in front of it; not
  linked from the site, so staff open it by its address; admins only):
  - *Analytics & feedback:* questions asked, refusal rate, helpful ratio,
    questions per day for the last 30 days, the top 20 questions, and the latest
    ratings with their question and answer.
  - *Documents:* every document with its status, version, chunk count and last
    indexed time; upload a PDF, re-index one document or all seed sources, view
    a document's chunks, delete a document, and the ingestion log. The list
    reloads every few seconds while something is being indexed.
- Light and dark mode (follows the system setting until you use the toggle).
- **Answer cache:** when someone asks the same first question that was already
  answered today, the saved answer is sent again without calling Gemini, so
  popular questions don't use the free-tier quota. Follow-up questions and
  refusals are never cached; the cache is emptied when documents change and
  on restart. `ANSWER_CACHE_SIZE` in `backend/.env` (default 500; 0 turns it off).
  Restart the API before running the evaluation (see `docs/evaluation.md`).

Staff accounts are created only with `python -m app.scripts.create_admin`
(step 5 of the local setup). There is no sign-up page.

## Asking a question

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How much is tuition per year?"}'
```

The reply has `answer`, `sources`, `was_refusal` and a `session_id`. Send the
`session_id` back with the next question to continue the same conversation.
`sources[0]` is the chunk the answer cites as [1], `sources[1]` is [2], and so on.

### Streaming

`POST /api/chat/stream` takes the same body and sends the answer as server-sent
events while the model writes it (`-N` stops curl from buffering):

```bash
curl -N -X POST http://localhost:8000/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message": "What scholarships does AUPP offer?"}'
```

```
event: session
data: {"session_id": "..."}

event: token
data: {"token": "Based on the available AUPP information, "}

...more token events...

event: sources
data: {"sources": [{"title": "...", "url": "...", "page_number": null, "section_title": "..."}]}

event: done
data: {"message_id": "..."}
```

If something goes wrong, a single `event: error` with a plain-English `message`
is sent instead, and the stream ends. A refusal arrives as ordinary tokens with
an empty `sources` list. The answer is saved only after the last token; if the
client disconnects early, nothing is saved.

## Staff login and admin API

Staff log in with `POST /api/auth/login` (`{"email", "password"}`). Only admin
accounts can log in (others get 403). It returns `access_token`, a JWT that
expires after `ACCESS_TOKEN_EXPIRE_MINUTES`. Send it as
`Authorization: Bearer <token>`. The website keeps it in the browser's
localStorage.

| Route | Who | What |
|---|---|---|
| `GET /api/auth/me` | admin | the logged-in staff member |
| `POST /api/chat`, `/api/chat/stream` | anyone | ask a question (no login) |
| `POST /api/feedback` | anyone | rate an answer (no login) |
| `GET /api/documents` | admin | documents with status, version, chunk count |
| `POST /api/documents/upload` | admin | multipart `file` (PDF, max `MAX_UPLOAD_MB`) and optional `title`; indexed in the background |
| `POST /api/documents/refresh` | admin | `{"document_ids": [...]}`, or `{}` for every seed source |
| `DELETE /api/documents/{id}` | admin | removes the document and its chunks |
| `GET /api/documents/{id}/chunks` | admin | the document's chunks |
| `GET /api/documents/logs` | admin | the latest 50 ingestion runs |
| `GET /api/documents/{id}/file` | anyone | an uploaded PDF (source cards link here) |
| `GET /api/admin/analytics` | admin | the dashboard numbers |
| `GET /api/admin/feedback` | admin | the latest 100 ratings with question and answer |

Upload, refresh and delete answer at once (202 / 204) while indexing runs in the
background. Only one indexing job runs at a time: a second request while one runs
gets 409 "busy". Uploaded PDFs are stored in the database (`document_files`), so
they survive restarts of the free Render server; uploading a file with the same
name as an earlier upload replaces it.

## Project layout

```
aupp-assistant/
├── docker-compose.yml      Local PostgreSQL
├── frontend/               React + Vite + TypeScript + Tailwind chat website
│   └── src/
│       ├── components/     Header, chat input, message bubble, source cards,
│       │                   feedback buttons, suggested questions, typing indicator
│       │   └── admin/      Analytics panel (stat tiles, per-day chart),
│       │                   documents panel, feedback list
│       ├── pages/          ChatPage, AboutPage, AdminPage, LoginPage (staff)
│       ├── services/api.ts Calls to the API, including the streaming reader
│       ├── context/        Light/dark theme, staff login state (AuthContext)
│       └── types/          Shared TypeScript types
├── backend/
│   ├── app/
│   │   ├── main.py         FastAPI app, CORS, routers
│   │   ├── config.py       Settings from environment variables
│   │   ├── database.py     SQLAlchemy engine and session
│   │   ├── models.py       All database tables
│   │   ├── schemas.py      Request/response models
│   │   ├── dependencies.py get_db, limiter, current user, require_admin
│   │   ├── security.py     Password hashing, JWT tokens
│   │   ├── routers/        API routes: health, auth, chat, feedback,
│   │   │                   documents, admin
│   │   ├── seed_sources.py The official AUPP URLs to ingest
│   │   ├── services/       Scraper, PDF processor, cleaner, chunker,
│   │   │                   embedder, vector store, ingestion pipeline,
│   │   │                   retriever, LLM, RAG chat pipeline
│   │   └── scripts/        create_admin, ingest_seed
│   ├── tests/              pytest tests
│   ├── eval/               questions.json, run_eval.py, results/
│   ├── alembic/            Database migrations (0001–0007)
│   ├── requirements.txt
│   ├── requirements-local.txt  Extra packages for local embeddings (dev only)
│   └── .env.example
├── render.yaml             Render Blueprint for the API
├── data/chroma/            Local vector index (not committed)
└── docs/                   Brief, architecture, API, evaluation, deployment
```

## Tests and evaluation

From `backend/` with the venv active and PostgreSQL running:

```bash
pytest                       # 551 tests: cleaner, chunker, threshold refusal, answer cache,
                             # retries, admin auth guard (no AI API calls)
python -m eval.run_eval      # 47 questions against the running API (about 4 minutes)
```

The evaluation reports retrieval hit rate, answer keyword match, refusal
accuracy and latency, and writes a CSV to `backend/eval/results/`. Results and
how to tune `RETRIEVAL_MAX_DISTANCE` are in `docs/evaluation.md`.

## Deployment

Free tiers only: Cloudflare Workers (frontend), Neon (PostgreSQL), Render (API, from
`render.yaml`). Step-by-step instructions, including how the AUPP web team can
add the chatbot to the AUPP website, are in `docs/deployment.md`.

## Changing the database later

After editing `app/models.py`:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Always read the generated file in `alembic/versions/` before applying it.

## Re-indexing

`python -m app.scripts.ingest_seed` embeds once. If the vector index already has
chunks and every source is indexed, it does nothing. If some sources are still
pending or failed, it goes over all of them again: a source whose text has not
changed is skipped without calling the embedding API, and a changed source has its
old chunks replaced (never duplicated) and its version goes up.

To rebuild the whole index, for example after changing `EMBEDDING_PROVIDER` or
`EMBEDDING_MODEL` (old and new vectors can't be compared, and the API logs a
warning on startup), run:

```bash
python -m app.scripts.ingest_seed --reindex     # --rebuild does the same
```

Every chunk's vector is also saved in PostgreSQL. If the vector index is empty
when the API starts (for example after Render wiped its disk), the API refills it
from those saved vectors in the background, in a few seconds and without any
embedding calls; `/api/health` shows `"status": "indexing"` meanwhile. A
`--reindex` with the same model also reuses the saved vectors for unchanged
documents.

The Gemini free tier allows **1000 embeddings per day** (one per chunk, and one per
chat question), reset at midnight Pacific time. The full index is about 1050 chunks,
so a first full ingestion (or a `--reindex` after changing model) needs a little more than a day's quota. If the
daily quota runs out, the script stops and the rest of the sources stay pending:
run it again after the reset, and the sources already indexed are skipped.
Short per-minute limits are handled by waiting and retrying. Chat then answers
"The assistant has reached its daily limit" until the reset.

## Local embeddings (development only)

To develop without using the Gemini embedding quota, the embeddings can run on
your own computer with `BAAI/bge-small-en-v1.5`. Gemini still writes the answers.
This is for local development only: it needs PyTorch, which does not fit in
Render's free 512 MB, so the deployed app keeps using Gemini embeddings.

```bash
# from backend/, with the venv active
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0
pip install -r requirements-local.txt
```

Then set these in `backend/.env`:

```
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
CHROMA_COLLECTION=aupp_docs_bge_small
EMBED_BATCH_SIZE=64
EMBED_BATCH_PAUSE_SECONDS=0
```

and build the index with `python -m app.scripts.ingest_seed --reindex` (about 940
chunks, a few minutes; the model, about 130 MB, downloads on first use). Each
embedding model has its own Chroma collection, so you can switch back to Gemini
by restoring the old values without rebuilding the Gemini index. The first
question after a server start takes a few seconds while the model loads.

`RETRIEVAL_MAX_DISTANCE` depends on the model. Tuned with the evaluation script, it
is 0.40 for this local model and 0.40 for Gemini (15 December 2026). Re-check it with
`python -m eval.run_eval` whenever you change model (see `docs/evaluation.md`).
