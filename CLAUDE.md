# AUPP Assistant — notes for Claude Code

Final-year project by a solo student. A RAG chatbot for the American University of Phnom Penh that answers only from official AUPP web pages and PDFs, with citations.

**The full spec is in `docs/BRIEF.md`. Read it before starting any stage, and follow it. If the brief is ambiguous or conflicts with existing code, ask me before guessing.**

## Free-tier rule

**This project must run for $0.** Use the Google Gemini API free tier (`GOOGLE_API_KEY`) for embeddings and answers by default, with OpenAI as an optional provider. Deploy to Vercel Hobby, Neon free and Render free. Never add anything that needs a paid plan, a persistent disk or a local ML model. See "Models" and "Deploy" in `docs/BRIEF.md`.

**One agreed exception (11 December 2026):** a `local` embedding provider (`BAAI/bge-small-en-v1.5` via sentence-transformers) for **local development only**, so I can work when the Gemini embedding quota (1000/day) runs out. Its packages (PyTorch included) live only in `backend/requirements-local.txt`, never in `requirements.txt`; deployment keeps Gemini embeddings. Don't extend this exception to anything else without asking.

### Done at the start of Stage 2 (Stage 1 was written for OpenAI)

1. `requirements.txt`: added `langchain-google-genai==4.6.0`.
2. `config.py` and `.env.example`: `GOOGLE_API_KEY`, `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` (default `gemini` / `gemini-embedding-001`), `LLM_PROVIDER` / `LLM_MODEL` (default `gemini` / `gemini-3.5-flash-lite`); `OPENAI_API_KEY` optional.
3. `models.py`: `document_files` table, migration `0002`.
4. `vector_store.py`: embedding model name stored in the collection metadata, with a warning when it doesn't match.

## Progress

- [x] **Stage 1 — Backend foundation and database** (done, tested)
- [x] **Stage 2 — Ingestion pipeline + `app/scripts/ingest_seed.py`** (done, tested: 113 sources / 940 chunks with local embeddings)
- [x] **Stage 3 — Retrieval and non-streaming `POST /api/chat`** (done, tested; partial answers keep their sources)
- [x] **Stage 4 — SSE streaming endpoint `POST /api/chat/stream`** (done, tested: event order, refusal, errors, nothing saved on disconnect)
- [x] **Stage 5 — React chat UI (streaming, sources, feedback)** (done, accepted in the browser)
- [x] **Stage 6 — Staff login and admin dashboard** (done, tested, accepted in the browser; visitors don't log in, chat kept in the browser tab)
- [x] **Stage 7 — Tests, evaluation script, deployment docs** (done, accepted on the live site 15 Dec 2026: Gemini eval 97/97/100%, threshold 0.40, cold-start handling)

When a stage is finished and I confirm it works, tick it here.

## How to work with me

- Do one stage at a time. At the end of each stage, stop and tell me: what you created or changed, the exact commands to run it, and what I should test. Wait for me to say "continue".
- Write complete files. No snippets or "rest unchanged" placeholders.
- Keep code simple enough for me to explain in a viva. No features beyond the brief.
- Run things to check them (migrations, the server, curl, pytest) before saying a stage is done.
- Don't commit, push, or delete files unless I ask.

## What already exists (Stages 1–6)

Stage 1:

- `docker-compose.yml` — local PostgreSQL 16 (user/password/db: `aupp` / `aupp` / `aupp_assistant`).
- `backend/app/config.py` — all settings from `backend/.env` via pydantic-settings (`get_settings()`). `chroma_path` resolves relative to the project root. Embedding providers: `gemini` | `openai` | `local`; LLM providers: `gemini` | `openai`.
- `backend/app/database.py` — **synchronous** SQLAlchemy 2.0 (`psycopg` driver), `SessionLocal`, `Base`.
- `backend/app/dependencies.py` — `get_db()`, the slowapi `limiter`, and (Stage 6) `get_optional_user`, `get_current_user`, `require_admin`.
- `backend/app/models.py` — all 8 tables: users, chat_sessions, chat_messages, feedback, documents, document_files, document_chunks, ingestion_logs.
- `backend/app/security.py` — bcrypt password hashing; (Stage 6) `create_access_token()` / `read_access_token()` (python-jose, HS256).
- `backend/app/schemas.py` — Pydantic models; add per stage.
- `backend/app/routers/health.py` — `GET /api/health` (DB + Chroma, 503 if either fails).
- `backend/app/scripts/create_admin.py` — CLI to create or promote an admin.
- `backend/alembic/` — migrations `0001_initial_schema`, `0002_add_document_files`, `0003_store_chunk_embeddings`, `0004_mark_replies_made_without_the_llm` (16 Dec 2026: `chat_messages.intent`; applied locally, **not yet on Neon**: run it there before pushing).
- `backend/requirements.txt` — pinned deps for all stages; avoid adding new ones unless needed. `backend/requirements-local.txt` adds the local-embedding packages (dev only).

Stage 2 (ingestion):

- `services/scraper.py`, `pdf_processor.py`, `cleaner.py`, `chunker.py` — fetch, clean and split into sections, then 800/150 chunks prefixed with the section title. In the calendar PDFs, a table row naming only a semester (`SPRING 2027 | - | -`) starts a section `<document title> > Spring 2027 Semester`, so every calendar chunk says which semester its dates are in (agreed 11 Dec 2026; without it the 2027–2028 calendar was mistaken for Spring 2027).
- `services/embedder.py` — `get_embedder()` (one function for ingestion and retrieval, so models never mix), `embed_in_batches()` for ingestion, `embed_question()` (lru-cached) for chat. The `local` provider adds the BGE search prefix to questions only.
- `services/vector_store.py` — Chroma collection from `CHROMA_COLLECTION` (one collection per embedding model, e.g. `aupp_docs` for Gemini, `aupp_docs_bge_small` for local), cosine; add/delete/reset functions and the model-mismatch check.
- `services/retry.py` — 429 retry with backoff; `DailyQuotaError` is a subclass of `RateLimitError`, so catch it first.
- `services/ingestion.py` — `ingest_document()` (one ingestion log per run, skips unchanged documents, replaces chunks without duplicates), `start_rebuild()`.
- `scripts/ingest_seed.py` — embed once (does nothing if the index is complete); `--reindex` (alias `--rebuild`) empties the collection and re-indexes every document.

Stage 3 (chat):

- `services/retriever.py` — top-k chunks with cosine distances. For "next/current/this/upcoming semester" questions (agreed 11 Dec 2026), it searches only chunks whose text contains the current or next semester's label (`where_document` `$contains` "Spring 2027 Semester"), falling back to the normal search if none match.
- `services/dates.py` — `today_in_cambodia()` (UTC+7) and `current_and_next_semester()`; the season boundaries (Summer from 16 May, Fall from 1 August) are constants to update if AUPP changes its terms.
- `services/llm.py` — `get_llm()` (Gemini or OpenAI).
- `services/rag_service.py` — `answer_question()`, split into `start_turn()` / `finish_turn()` so Stage 4 streaming can reuse them; threshold refusal; prompt from `build_prompt()`. The prompt is the brief's system prompt plus agreed changes: `date_line()` (11 Dec 2026), today's date in Cambodia (UTC+7) with an instruction to compare dates against it; and rule 4's fixed off-topic reply (14 Dec 2026, see Stage 7).
- **Small talk (agreed 16 Dec 2026):** `services/intents.py` — `small_talk_intent()` (greeting / thanks / goodbye) by word matching on the WHOLE message: normalised (lower case, punctuation and emoji removed, Khmer kept, zero-width spaces dropped), leading words like "ok"/"great" and trailing words like "there"/"so much"/"for the help" stripped, then looked up in `PHRASES`; over 8 words is never small talk, so "Hi, how much is tuition?" gets a real answer. `detect_small_talk()` adds the fixed reply (`REPLIES`) and 3 random questions from `SUGGESTED_QUESTIONS` (same six as the frontend's `SuggestedQuestions.tsx`: keep in step). `rag_service.start_turn()` checks it right after saving the question, before the cache and retrieval: no embedding, no LLM; `PreparedTurn.small_talk`; never a refusal, never cached, saved like any answer (analytics count it). Small talk earlier in the session doesn't stop the next question counting as the first (answer cache). `ChatResponse.suggestions` and an SSE `suggestions` event (between sources and done); the frontend shows them as buttons under the reply instead of feedback buttons. `tests/test_intents.py`.
- **Questions about the assistant (agreed 16 Dec 2026):** `intents.about_topic()` ("about" / "accuracy" / "sources" / "freshness"): regexes in `ABOUT_PATTERNS` that must match the WHOLE normalised message (contractions expanded, a few leading/trailing filler words stripped, max 14 words), so "What can you tell me about tuition?" and "How old is it?" (AUPP's age) are not caught. `services/assistant_info.py` builds the reply from real data: `index_stats()` (indexed documents by type, most recent `last_indexed_at` in Cambodian time), `EVAL` (the 15 Dec 2026 Gemini eval from `docs/evaluation.md`, the one place for these numbers: update after a new run) and `LIMITATIONS` (English only, may be wrong, check with AUPP). No embedding, no LLM, no sources, not cached, never a refusal. `PreparedTurn` now has `fixed_reply`, `intent` and `suggestions` (small talk uses them too). **`chat_messages.intent`** (`MessageIntent`: greeting / thanks / goodbye / about_assistant; NULL for ordinary answers and questions; migration `0004`) marks these replies for analytics. `intents.answered_without_llm()`: neither kind counts as an earlier question for the answer cache. `tests/test_assistant_info.py`.
- **Helpful refusal, no LLM (agreed 16 Dec 2026; the LLM fallback prompt was discussed and declined for now: it would cost one Gemini call per refusal):** below the threshold the reply is `HELPFUL_REFUSAL_TEXT` = `REFUSAL_TEXT` + a Contact Us link (`CONTACT_URL`, read from `SEED_SOURCES`). `rag_service.suggestions_for()` adds 3 random `SUGGESTED_QUESTIONS` (`intents.pick_suggestions()`) after small talk and after ANY refusal (also the LLM's refusal or off-topic reply, whose text is unchanged). Still refusals everywhere (`was_refused()`, `is_refusal()`: the text starts with `REFUSAL_TEXT`). `ChatResponse.intent` and the SSE `done` event's `intent` tell the frontend which replies are fixed: it shows suggestion buttons whenever sent, and hides 👍/👎 only for fixed replies (refusals keep feedback so staff see what's missing). `tests/test_helpful_refusal.py`.
- `routers/chat.py` — `POST /api/chat`: 503 with "busy" for per-minute limits, 503 with "reached its daily limit" for the daily quota, both logged with the provider's message.

Stage 4 (streaming):

- `routers/chat.py` — `POST /api/chat/stream` (plain `def` + sync generator; FastAPI runs it in a thread). The generator opens its own `SessionLocal()`. Events: session, token…, sources, done; one `error` event on failure. Saves only after the last token, so nothing is saved if the client disconnects. `_describe_failure()` maps errors to messages for both chat routes.
- `services/llm.py` — `stream()`: retries only the start of the stream.
- `services/rag_service.py` — `stream_answer()` (refusal sent word by word), `answer_sources()`, `was_refused()`.

Stage 5 (frontend + feedback):

- `frontend/` — React 18.3 + Vite 8 + TypeScript 6 + Tailwind 4, React Router **7** (8 needs React 19). Run with `npm run dev` on port 5173 (`strictPort`, matches `CORS_ORIGINS`); `frontend/.env.local` sets `VITE_API_URL=http://localhost:8001` on this PC.
- `src/services/api.ts` — `streamChat()` (fetch POST + `TextDecoder`, events split on blank lines; no `done` → "cut off" error), `sendFeedback()`, `ApiError` for messages safe to show.
- `src/pages/ChatPage.tsx` (conversation state, retry, New chat with abort), `AboutPage.tsx`; `src/components/` (Header, ChatInput, MessageBubble, SourceCards, FeedbackButtons, SuggestedQuestions, TypingIndicator); `src/context/ThemeContext.tsx` (light/dark, saved in localStorage).
- Source cards show only the sources the answer cites, keeping their [n] numbers; PDF links end in `#page=N`.
- Question actions (agreed 16 Dec 2026): `components/UserMessageBubble.tsx` shows a row left of each question (level with its last line) on hover (tap on phones) or keyboard focus: send time (`UserMessage.sentAt`, ISO, set in `ChatPage.send()`, saved in sessionStorage; missing in older saved chats, then not shown; date added if not today), Copy and Edit as inline SVG icon buttons (no icon package; `aria-label` + `title` tooltip; Copy turns into a check, or a cross if the clipboard is blocked, for 2 s, announced to screen readers). Edit is only for the latest question and not while an answer arrives: `ChatPage.editQuestion()` drops that question and its answer from the screen and asks the edited text. The server still remembers the old version in the session history (`_recent_messages`), so editing the first question starts a new session (`ask(question, null)`); a later question keeps the session. Old versions stay in the database, so analytics count them.
- `backend/app/routers/feedback.py` — `POST /api/feedback`: one rating per answer (a second rating updates the row); anonymous, `user_id` stays empty.
- Suggested questions match the brief (updated 11 Dec 2026: "When does the next semester start?" replaced the out-of-date "When does the Fall 2026 semester begin?").

Stage 6 (staff login + admin dashboard): **Agreed 11 Dec 2026: visitors never log in** (the chatbot sits on the public AUPP website); login is for admins only. Brief updated with dated notes.

- `routers/auth.py` — `POST /api/auth/login` (admins only: 401 wrong login, 403 other roles; **rate limit agreed 16 Dec 2026:** `LOGIN_RATE_LIMIT` default `5/minute` per IP, every attempt counted, 429 `TOO_MANY_LOGINS`; `main.py`'s 429 handler picks the login or chat message by path, and the Staff login page shows it as is; `conftest.py` resets the limiter before each test; `tests/test_rate_limits.py`) and `GET /api/auth/me`. No register route; accounts come only from `create_admin`. Bearer JWT with `sub`, `role`, `exp`.
- Chat and feedback are anonymous (no user dependency). `chat_sessions.user_id` / `feedback.user_id` stay NULL; columns kept. No session-list routes.
- `routers/documents.py` (admin) — list, upload (PDF magic bytes, `MAX_UPLOAD_MB`), refresh (ids or all seed sources), delete, chunks, `logs` (latest 50); `GET /api/documents/{id}/file` is public so source cards can open uploaded PDFs. Upload/refresh/delete return at once; `services/ingestion.py` runs **one background job at a time** (`threading.Lock`; a second request gets 409). Re-uploading a file with the same name replaces that upload (title kept unless a new one is given).
- `routers/admin.py` (admin) — `analytics` (totals, refusal rate, helpful ratio, questions per day for 30 days in Asia/Phnom_Penh, top 20 questions lower-cased and trimmed) and `feedback` (latest 100 with question and answer).
- Frontend: `context/AuthContext.tsx` (staff token in localStorage, checked with `/me` on start); `pages/AdminPage.tsx` shows `LoginPage` ("Staff login") when nobody is logged in, then tabs Analytics & feedback / Documents; `components/admin/` (AnalyticsPanel, DocumentsPanel, FeedbackList). Header shows Admin + Log out only for a logged-in admin; About no longer links to it (removed 16 Dec 2026: staff open `/admin` by its address). `ChatPage` keeps the conversation in `sessionStorage` (key `aupp-chat`): survives reload, cleared on tab close or New chat; an answer cut off by a reload shows "Try again". `SourceCards` turns relative `/api/...` URLs (uploads) into API URLs.
- The per-day chart is plain HTML/CSS (no chart library), one blue (`#257de0`, dark `#338ced`), checked with the dataviz palette validator; hover/focus shows each day, and "Show as table" lists every value.

Stage 7 (tests, evaluation, deployment) — done, accepted 15 Dec 2026:

- **Vectors in Postgres (agreed 11 Dec 2026):** `document_chunks.embedding` (REAL[]) + `embedding_model`, migration `0003`. `ingestion.start_restore_if_empty()` runs at startup (lifespan): empty Chroma → background thread copies saved vectors back (~5 s for 1047 chunks, no embedding calls), then ingests documents without vectors for the current model. `/api/health` returns 200 with `"status": "indexing"` while any ingestion job runs. `_is_unchanged` also restores from Postgres instead of re-embedding.
- `services/retry.py` retries Gemini `503 UNAVAILABLE` (overload) like 429 → "busy" message (found by the eval).
- Production refuses to start with `JWT_SECRET_KEY=change-me`.
- **Off-topic reply (agreed 14 Dec 2026):** prompt rule 4 now says to reply exactly `OFF_TOPIC_TEXT` ("I only answer questions about the American University of Phnom Penh (AUPP).") with no citation; `is_refusal()` treats an answer starting with it as a refusal even if a [n] follows. Fixed the eval's weather miss (shown with sources). Re-run: refusal accuracy 95% (39/41), other numbers unchanged.
- **Out-of-date AUPP text left out (agreed 14 Dec 2026):** removed the seed source "Bachelor of Arts Degree and Bachelor of Science Degrees" (whole page out of date; 112 sources now) and its document. `SeedSource.skip_paragraphs` lists paragraph starts to skip (`ingestion.skip_paragraphs()` → `cleaner.drop_skipped_paragraphs()`), first used for three old degree lists on the policies page (more below). These lists (no cybersecurity/AI) outranked the program pages with both bge-small and Gemini, so the cybersecurity question was refused. Re-run: retrieval 94%, keyword match 94%, refusal 98%, 0.89 s (113 documents / 1041 chunks). Remaining misses: placement test, campus address. When filling Neon, the removed page is never created (seed sync only adds).
- **Web section titles (agreed 14 Dec 2026):** `scraper._build_sections()` titles each section with the page `<title>` + the headings below `<h1>` (the `<h1>` is left out: on some pages it's a slogan or news headline). Contact page: "Contact Us > Campus Location" (was "Sending a message and we'll get back to you soon. > …"). 32 web pages re-indexed locally. The campus question **still misses locally** (the address is only a bare line; 0.432 vs a top-5 cut-off of about 0.21) and is borderline with Gemini (0.237, about 5th): check it after deploying. Re-run: retrieval 91%, keyword match 91%, refusal 98%; courses-per-semester is a coin flip (its FAQ chunk ties with the 5th chunk). Keyword search (BM25) was offered and declined as beyond the brief.
- **More skipped text (agreed 14 Dec 2026):** `skip_paragraphs` also used for the FAQ answer "What majors can I study at AUPP?" (old 7-program list; all 10 lines, so the entry is gone) and the bare link label "- AUPP Scholarships" (Scholarships page). They pushed the master's lists out of the top 5, so "What programs does AUPP offer?" named only the MBA. With Gemini retrieval the answer is now complete (all bachelor's + 6 master's); **with local bge-small it still names only the MBA** (master's lists 0.34–0.50 away). Top-k 8 didn't help with either model, so it stays 5. 1039 chunks; eval unchanged (91/91/98%).
- **Answer cache (agreed 14 Dec 2026, to stretch the free tier; unlimited use isn't possible at $0):** `services/answer_cache.py`, an in-memory `OrderedDict` (LRU, `threading.Lock`) keyed by (today in Cambodia, question lower-cased / spaces collapsed / final "?" removed). `rag_service.start_turn()` checks it **only for the first question of a conversation** (no history) before retrieval, so a hit skips the embedding and the LLM; `PreparedTurn.cached_answer` / `question_to_cache`; `finish_turn()` stores non-refusal answers with the full prompt-order source list (keeps [n] citations right). Chats are still saved, so analytics count hits. Cleared in `ingestion` after chunks are replaced, on `delete_document` and `start_rebuild`; empty after restart (so prompt/model changes never serve old answers). `ANSWER_CACHE_SIZE` (default 500; 0 = off). Tests clear it via an autouse fixture in `conftest.py`. **Restart the API before an eval run**, or a second run the same day gets cached answers. Checked: repeat answer 0.02 s (vs 10 s first), streamed repeat 0.05 s with normal events, follow-up still calls Gemini. A separate `ingest_seed` run doesn't clear a running server's cache (restart it, as for the stale Chroma index).
- **Neon filled (14 Dec 2026):** git repo created and pushed (GitHub `MONYROTH007/aupp-assistant`, branch `main`). Neon migrated (0001–0003), admin created, `ingest_seed` with Gemini: 112 sources / 931 chunks in one day (no uploaded PDFs: re-upload the handbook after deploying). `EMBED_BATCH_PAUSE_SECONDS` 2 → 15 (default in `config.py`, `.env.example`, `deployment.md`): 2 s hit Gemini's ~100/min embedding limit (429 retries). First Gemini check, API run locally against Neon: "What programs", "What master's degrees" and "Where is the campus" all answered correctly (they miss with local bge-small). **Next:** full eval with Gemini after the quota reset (restart the 8002 server first) → set Gemini `RETRIEVAL_MAX_DISTANCE` in `render.yaml` → Render → Vercel. First full Gemini eval attempt stopped at question 31 on the daily quota (each question uses 2 embeddings: script + API, ~82 in all); `run_eval.py` now stops cleanly on `DailyQuotaError` or the API's daily-limit 503 and still prints and saves finished questions. **Deployed (14 Dec 2026):** Render `https://aupp-assistant-api.onrender.com` (restored 931 chunks from Neon, no embedding), Vercel `https://aupp-assistant.vercel.app`, `CORS_ORIGINS` set, admin login works, 112 documents listed. Vercel's clean build caught leftover `listSessions`/`getSessionMessages` in `api.ts` (removed; the local build passed only on a stale `tsbuildinfo`, now gitignored). **Done 15 Dec 2026:** handbook PDF re-uploaded on Render (108 chunks, 1039 in all; the first try crashed Render, see below) and the Gemini eval run against Render → threshold 0.40 (see the eval bullet). The user works in PowerShell and MSYS2 (UCRT64) and calls `.venv/Scripts/python.exe` directly (the outer `C:\dev\assist_bot\.venv` has no packages).
- `backend/tests/` (145 tests, `pytest.ini`): cleaner, chunker, scraper section titles, threshold refusal (fake LLM), answer cache, retry, admin auth guard, skipped out-of-date text, cold start. DB tests use a rolled-back transaction (`conftest.py`).
- `backend/eval/` — `questions.json` (34 answerable + 7 should-refuse), `run_eval.py` (retrieval in-process, answers via `/api/chat`, CSV to `eval/results/`). Local results: retrieval 91%, keyword match 88%, refusal 93%, 1.1 s on 11 Dec; 94% / 94% / 98%, 0.89 s on 14 Dec after the first two fixes above; 91% / 91% / 98%, 1.06 s after the section-title change. `RETRIEVAL_MAX_DISTANCE=0.40` in my local `.env` (bge-small); Gemini to be tuned after deploy. Gemini eval against Render (15 Dec 2026): `bash eval/run_gemini_eval.sh` from `backend/` (Neon URL in gitignored `backend/neon.env`); `eval/restore_local_index.py` copies Neon's saved vectors into `data/chroma-eval/` (no embeddings; refuses local DB, non-Gemini, or `data/chroma`/`chroma-neon`), and the script stops if its chunk count differs from Render's `/api/health`. First run (113 documents / 1039 chunks, threshold 0.5): retrieval 97%, keyword match 97%, refusal 100%, 4.61 s; only miss courses-per-semester. Distances: answerable 0.154–0.326, should-refuse 0.266–0.418 → **Gemini `RETRIEVAL_MAX_DISTANCE=0.40`** (agreed 15 Dec 2026; margin 0.074, 2 of 7 off-topic refused without an LLM call; 0.35 rejected as too thin a margin). Set in `render.yaml`, `.env.example`, `run_gemini_eval.sh`; **must also be set in the Render dashboard.**
- **Render out of memory on a big PDF (15 Dec 2026):** the 11 MB handbook crashed Render's 512 MB server once (502, ingestion log left "running"); it indexed on the next try after restart. Locally, parsing it took the process from 129 MB to 345 MB because pdfplumber kept every page's layout. Fix in `pdf_processor.extract_pdf_sections()`: `page.close()` after reading each page → peak 197 MB, extracted text identical, 63 tests pass. Committed and pushed 15 Dec 2026.
- **Cold start (agreed 15 Dec 2026):** `ingestion._restoring` (`threading.Event`, `is_restoring()`) is set in `start_restore_if_empty()` and cleared in `_restore_then_ingest()`'s `finally` once saved vectors are back (before missing documents are embedded; admin jobs never set it). `/api/health` → `"starting"`; `chat._check_ready()` makes both chat routes return 503 `STARTING_MESSAGE` (stream: before the stream starts). Frontend: `api.getHealthStatus()` (10 s timeout; 502/no answer → null), `services/wakeUp.ts` `waitUntilAwake()` (retry every 3 s, notice after 2 s, gives up after 3 min); `ChatPage` calls `ensureAwake()` on open and before each question unless the server answered in the last 5 min, shows an amber "Waking up the assistant. This can take a minute or two…" notice; a question waits, then sends. Keep-alive (16 Dec 2026): `GET`/`HEAD /api/ping` in `routers/health.py` (no DB, so Neon can still pause), for an uptime monitor every 5 min; `/api/health` also accepts HEAD (free monitors may send it); `tests/test_ping.py`. `tests/test_cold_start.py` (6 tests; 69 in all). Checked with a real local cold start (port 8003, empty Chroma dir): `starting` + 503 on both chat routes, then `ok` with 1039 chunks after ~8 s and 200. Committed and pushed 15 Dec 2026.
- Deploy: `render.yaml` (free plan, `--proxy-headers` so the rate limit is per visitor), `frontend/vercel.json` (SPA rewrite). Docs: `docs/architecture.md`, `api.md`, `evaluation.md`, `deployment.md` (incl. filling Neon with Gemini vectors from my PC, and adding the chatbot to the AUPP site).

## Conventions (keep these)

- Sync SQLAlchemy and plain `def` routes for DB work. Use `async def` only where streaming needs it (Stage 4).
- UUID primary keys everywhere.
- Enum columns use `native_enum=False` (VARCHAR + CHECK) via the `_enum()` helper in `models.py`.
- Any model change → `alembic revision --autogenerate -m "..."`, read the file, then `alembic upgrade head`.
- `bcrypt` is pinned to 4.0.1 because passlib breaks with newer versions. Don't upgrade it.
- Settings come only from env vars; never hard-code keys. `.env` is gitignored.
- Chat and feedback are always anonymous (agreed 11 Dec 2026); `chat_sessions.user_id` and `feedback.user_id` are nullable and unused.
- `RETRIEVAL_MAX_DISTANCE`: 0.40 for local bge-small and 0.40 for Gemini (both tuned in Stage 7, see `docs/evaluation.md`); `config.py`'s default stays 0.5 as in the brief.

## Commands (run from `backend/` with the venv active)

```bash
docker compose up -d                          # from project root
uvicorn app.main:app --reload --port 8001     # port 8000 is taken by another project on this PC; docs at /docs
alembic upgrade head
python -m app.scripts.create_admin --email ... --password ... --name ...
python -m app.scripts.ingest_seed             # embed once; add --reindex to rebuild
pytest
```

On Windows, `--reload` sometimes doesn't finish reloading and the old code keeps answering. If a change seems to have no effect, restart the server.
