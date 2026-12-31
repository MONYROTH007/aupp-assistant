# Architecture

AUPP Assistant answers questions about the American University of Phnom Penh
using only official AUPP web pages and PDFs, and the AUPP Student Portal
FAQ lists (used with AUPP's permission, see `docs/decisions.md`), and cites
them. It is a
retrieval-augmented generation (RAG) system: find the relevant AUPP text
first, then let a language model write an answer from that text only.

```mermaid
flowchart LR
    V[Visitor's browser<br/>React app on Cloudflare] -- "POST /api/chat/stream (SSE)" --> API
    A[Admin's browser<br/>/admin] -- "JWT: documents, analytics" --> API
    subgraph Render free web service
      API[FastAPI] --> R[Retriever]
      R --> C[(Chroma<br/>vector index)]
      API --> I[Ingestion]
      I --> C
    end
    API --> P[(PostgreSQL on Neon<br/>chats, feedback, users,<br/>documents, chunks + vectors,<br/>uploaded PDFs and FAQ CSVs, logs)]
    I --> P
    I -- fetch --> W[aupp.edu.kh pages and PDFs]
    R -- embed question --> G[Gemini API<br/>embeddings + answers]
    I -- embed chunks --> G
    API -- write answer --> G
```

## Parts

| Part | Where | What it does |
|---|---|---|
| Frontend | `frontend/` (React, Vite, TypeScript, Tailwind) | Chat page (streaming answers, source cards, feedback), About page, admin dashboard with staff login. |
| API | `backend/app/main.py`, `routers/` | FastAPI routes; see `docs/api.md`. |
| Ingestion | `services/scraper.py`, `pdf_processor.py`, `faq_processor.py`, `cleaner.py`, `chunker.py`, `ingestion.py` | Fetch or read uploads, clean, split into sections and chunks, embed, store. |
| Retrieval | `services/embedder.py`, `vector_store.py`, `retriever.py` | Embed the question, find the 5 closest chunks in Chroma. |
| Open scholarships | `services/scholarships.py` | Compares the application dates on the scholarship pages with today and writes the "which are open?" answer (no Gemini call). |
| Holidays | `services/holidays.py` | Reads the campus holidays from the academic calendars and writes "this week" and "next holidays" (no Gemini call). |
| Answering | `services/rag_service.py`, `llm.py` | Threshold check, prompt, call the LLM (streamed), detect refusals, save the turn. |
| Database | `models.py`, `alembic/` | 8 tables; migrations 0001–0007. |

## Ingestion: from AUPP pages to searchable chunks

1. **Sources.** `app/seed_sources.py` lists 112 official pages and PDFs
   (a source can name out-of-date paragraphs to skip). Admins
   can add PDFs from the dashboard; those are stored in Postgres.
2. **Fetch and clean.** Web pages: the main content is kept and split at its
   headings; each section is titled with the page title and the headings below
   `<h1>` (some AUPP pages use a slogan or a news headline as `<h1>`). PDFs: text and tables page by page (pdfplumber), running
   headers/footers and page numbers removed, broken lines rejoined, table rows
   kept on one line. In the academic calendars, a row naming only a semester
   starts a section, so each date chunk says which semester it belongs to.
3. **Chunk.** Each section is split into chunks of about 800 characters with
   150 characters of overlap, and each chunk starts with its section title
   (e.g. "Tuition Fees > Bachelor Degrees > ..."), so it makes sense on its own.
4. **Embed and store.** Each chunk is turned into a vector and added to Chroma
   with its source metadata; the chunk, its vector and the model name are also
   saved in Postgres. A document whose text has not changed is not re-embedded.
   Every run writes an ingestion log row.

### Source types

Every document has a `document_type`:

| Type | Comes from | Split into chunks |
|---|---|---|
| `webpage` | a seed source URL, fetched | sections at headings, then 800/150 chunks |
| `pdf` | a seed source URL, or an admin upload | sections per page, then 800/150 chunks |
| `faq` | an admin upload: a Student Portal FAQ list exported as CSV (added 17 Dec 2026) | one chunk per row, never split |

**FAQ lists** (`services/faq_processor.py`). The Student Portal needs an AUPP
login, so the lists can't be fetched; an admin exports each one from
SharePoint as CSV and uploads it (`POST /api/documents/upload-faq`, max 2 MB)
with a title and the portal list it comes from. Then:

1. **Read.** The Question, Answer and (optional) Topics columns are found by
   name, in any order and letter case. Rows with an empty question or answer
   are skipped and counted.
2. **Clean.** HTML tags, extra spaces and zero-width characters are removed.
   A link to a file or page on the portal ("Click the link to view - Guide.pdf")
   becomes "(step-by-step guide on the AUPP Student Portal, AUPP login
   required)", because visitors can't open it; public web addresses and
   office emails are kept.
3. **Check for personal details.** If any row names a person (Mr./Ms./Mrs./Dr.
   and a name) or gives a mobile number, the whole upload is refused with a
   list of the rows, and nothing is changed automatically. Official contacts
   named in AUPP's answers can be allowed with `FAQ_APPROVED_NAMES`.
4. **Chunk.** Each row becomes one chunk, `Q: <question>` / `A: <answer>`,
   with the section title `<title> > <topic> > <question>`, so an answer is
   never cut in half. Embedding, storing and the cold-start restore are the
   same as for other documents.
5. **Cite.** The document's `source_url` is the portal list (each list can
   be the source of only one document), so source cards link there and add
   "AUPP Student Portal (AUPP login required)". The CSV is stored in
   `document_files` for re-indexing, but not served to visitors.

Uploading again with the same title replaces that FAQ list; unchanged rows are
not re-embedded.

## Answering a question

1. The question is saved. If it is the first question of a conversation and
   the same question was answered today, the cached answer and its sources
   are sent again with no Gemini call (`services/answer_cache.py`).
   Otherwise the question is embedded (Gemini in production; a local model in
   development), and the 5 closest chunks are found by cosine distance.
   For "next/current semester" questions, only chunks labelled with the
   current or next semester are searched (worked out from today's date).
   "Which scholarships are open now?" is not searched (30 Dec 2026): the server
   takes each scholarship's dates from the index, compares them with today and
   writes the list itself: open, no closing date, not open yet, dates unclear,
   closed. Other questions about several scholarships go to the LLM with these
   statuses already worked out. The dates come from the indexed pages, so the
   scholarship pages must be refreshed when AUPP changes them.
2. **Threshold refusal.** If even the closest chunk is further than
   `RETRIEVAL_MAX_DISTANCE`, the bot sends the fixed refusal text without
   calling the LLM.
3. Otherwise the prompt is: the system rules, today's date in Cambodia, the 5
   chunks numbered [1]–[5] with their sources, the last 6 messages of the
   conversation, and the question.
4. The answer streams to the browser token by token (server-sent events).
   If it starts with the refusal text or the fixed off-topic reply ("I only
   answer questions about ... AUPP"), or cites nothing, it counts as a refusal
   and gets no sources. The answer is saved only when it is complete.
5. Source cards show the sources the answer cites, with their [n] numbers;
   PDF links open at the cited page.

## Accounts

Visitors never log in (the chatbot is meant for the public AUPP website).
The conversation is kept in the browser tab (`sessionStorage`) and linked on
the server by a random session id. Staff log in with a JWT to reach the admin
dashboard; admin accounts are created only with `create_admin`, and only
admin accounts can log in.

## Running on free tiers

- **Render wipes its disk** on restart and wake-up, which deletes Chroma. On
  startup, an empty index is refilled from the vectors saved in Postgres, in a
  background thread, with no embedding calls (a few seconds locally, about
  90 s on Render's 0.1 CPU). Meanwhile `/api/health` reports `starting` and
  chat answers 503 "starting up", so no answer comes from a half-filled index
  (it could be wrong, and would be cached).
- **Render sleeps** after about 15 idle minutes and takes about a minute to
  wake. The chat page calls `/api/health` as soon as it opens, so the server
  wakes while the visitor is still typing; if that is slow, or the status is
  `starting`, it shows "Waking up the assistant…" and checks again every 3 s.
  A question sent meanwhile waits and is then sent by itself
  (`frontend/src/services/wakeUp.ts`). The check is repeated before a question
  only if the server hasn't answered for 5 minutes. No keep-alive ping: it
  would use most of Render's free monthly hours and can't stop Render's own
  restarts.
- **Gemini's free quota** (1000 embeddings a day) is protected by embedding
  only new or changed documents, embedding in small batches with pauses, and
  retrying 429 and 503 errors with backoff. A used-up daily quota gives a clear
  "daily limit" message instead of a generic error.
- **Repeated questions are free.** The answer cache reuses today's answer to
  the same first question without embedding it or calling the LLM, so popular
  questions (the suggested ones especially) don't use the daily quotas. It is
  kept in memory, emptied when documents change, and lost on restart.
- **Only one ingestion job runs at a time** (a lock in `ingestion.py`), so two
  admin actions never write the same document's chunks at once.
- **Rate limit:** 20 chat requests per minute per visitor IP (slowapi).

## Decisions made during the project

| Date | Decision | Why |
|---|---|---|
| 11 Dec 2026 | Local embedding model for development only | Work could continue when Gemini's daily embedding quota ran out; production stays on Gemini (512 MB limit). |
| 11 Dec 2026 | Semester labels on calendar chunks, semester filter, today's date in the prompt | Date questions were answered with the wrong semester, or past dates described as upcoming. |
| 11 Dec 2026 | Visitors don't log in; staff-only login | The chatbot sits on a public website; visitor accounts would add risk and little value. |
| 11 Dec 2026 | Chunk vectors saved in Postgres | Render's wiped disk would otherwise need ~1050 embeddings on every wake-up, more than a day's quota. |
| 11 Dec 2026 | Gemini 503 overload retried like 429 | Found by the evaluation: users got "something went wrong" during Gemini demand spikes. |
| 14 Dec 2026 | Fixed off-topic reply (prompt rule 4), recognised as a refusal | Found by the evaluation: a polite "I can only answer AUPP questions [4]" was shown with sources. |
| 14 Dec 2026 | Out-of-date degree lists left out (one page removed, three paragraphs skipped) | Found by the evaluation: old AUPP degree lists without cybersecurity outranked the program pages, so the bot refused or listed old programs. |
| 14 Dec 2026 | Web section titles start with the page title, not the `<h1>` | The Contact Us page's `<h1>` is a form slogan, so its address was filed under "Sending a message…". Helps Gemini a little; the campus question still misses locally (see `docs/evaluation.md`). |
| 14 Dec 2026 | Old FAQ majors list and an empty "- AUPP Scholarships" line skipped | Both outranked the current program lists, so "What programs does AUPP offer?" listed only the MBA among master's degrees. |
| 14 Dec 2026 | In-memory answer cache for repeated first questions (same Cambodian day) | The free tier allows about 500 answers a day; reusing answers to popular questions stretches it at no cost. In memory rather than a table: simplest, and a restart (e.g. a deploy with a new prompt) can never serve old answers. |
| 15 Dec 2026 | Chat waits for the index restore ("starting", 503); website shows "Waking up" | On Render the restore takes about 90 s; questions in that time were searched in a half-filled index, and a wrong answer could be cached for the day. Visitors also saw only typing dots during the one-minute wake-up. |
| 17 Dec 2026 | Student Portal FAQ lists imported from CSV uploads (`faq` type), with AUPP's permission | Students ask about portal tasks (Rean, IDs, advising) that the public site doesn't cover; the permission is recorded in `docs/decisions.md`. |
| 17 Dec 2026 | One chunk per FAQ row | Each answer is short and complete; splitting would separate it from its question. |
| 17 Dec 2026 | Rows naming a person or a mobile number reject the upload; `FAQ_APPROVED_NAMES` for official contacts | Personal details shouldn't be republished by a public chatbot, but quietly editing AUPP's answers would change their meaning; the admin fixes the source instead. |
| 17 Dec 2026 | FAQ answers cite the portal list, not the uploaded CSV | The CSV is an internal export (it contains portal file paths); visitors are pointed at the official list, with a note that it needs an AUPP login. |
| 30 Dec 2026 | The server works out which scholarships are open and writes that list | Live, the LLM answered "No scholarships are currently open" although one has no closing date: comparing dates from many pages was unreliable. |
| 30 Dec 2026 | Self-hosted design considered, not adopted (Ollama `gemma3:4b` + pgvector on a free 2-CPU server, behind Cloudflare) | It would keep questions on our own machine and remove Gemini's quota, but answers were estimated (not measured) to take minutes instead of seconds without a GPU, and one machine would need maintaining. Worth another look if AUPP provides a GPU server. |
| 30 Dec 2026 | Website moved from Vercel to Cloudflare Workers (static files only) | My choice of host; still free. It only serves the built React app, so the API, database and answers are unchanged. |
| 15 Dec 2026 | pdfplumber pages closed after reading | The 11 MB handbook took the process from about 130 MB to 345 MB and crashed Render's 512 MB server once; with each page freed the peak is 197 MB. |
