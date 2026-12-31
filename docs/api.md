# API

Base URL: `http://localhost:8001` in development (see README), your Render
address in production. Interactive docs: `/docs`. All bodies are JSON unless
stated. Errors are `{"detail": "plain-English message"}` (or a list of field
problems for invalid input, status 422).

## Health

`GET` or `HEAD /api/ping` → 200 `{"status": "ok"}`, without touching the database or the index (keep-alive for an uptime monitor).

`GET` or `HEAD /api/health` → 200 `{"status": "ok" | "starting" | "indexing", "database": {...}, "vector_store": {"status": "ok", "detail": "1039 chunks indexed"}}`.
`starting` means the index is being restored from Postgres after a restart
(about 90 s on Render's free server); both chat routes answer 503 "The
assistant is starting up" until it finishes, and the website shows "Waking up
the assistant" and waits for `ok`. `indexing` means documents are being
(re)indexed, for example after an admin's upload; the API works, but answers
from those documents may be missing until it finishes. 503 with
`"status": "degraded"` if the database or Chroma cannot be reached.

## Chat (no login)

Rate limit: 20 requests per minute per IP, then 429.

### `POST /api/chat/stream`

Body: `{"message": "How much is tuition per year?", "session_id": null}`
(`message`: 1–1000 characters; `session_id`: the id from an earlier answer, to
continue that conversation). Response: `text/event-stream`, events in order:

```
event: session
data: {"session_id": "..."}

event: token                     (repeated)
data: {"token": "Based on the available AUPP information, "}

event: sources
data: {"sources": [{"title": "...", "url": "...", "page_number": null, "section_title": "...", "document_type": "webpage"}]}

event: suggestions               (only after small talk or a refusal)
data: {"suggestions": ["How much is tuition per year?", "...", "..."]}

event: done
data: {"message_id": "...", "intent": null}   (intent: see below)
```

On failure a single `event: error` with `{"message": "..."}` is sent instead,
and the stream ends. Messages: assistant busy (rate limit or overload), daily
limit reached, conversation not found, or a generic error. A refusal arrives as
ordinary tokens with an empty `sources` list, followed by `suggestions` (three
start-screen questions, no LLM call). When nothing retrieved is close enough,
the text is the fixed refusal plus a link to AUPP's Contact Us page (from
`seed_sources.py`): `rag_service.HELPFUL_REFUSAL_TEXT`. It still starts with the
refusal text, so `is_refusal()`, analytics and the evaluation count it as before. The answer is saved only after
the last token.

Small talk (the whole message is a greeting, thanks or goodbye, e.g. "Hi!",
"thank you so much", "ok bye", or Khmer សួស្តី / អរគុណ / លាហើយ) gets a fixed
reply without the embedding API or the LLM: the reply as tokens, empty
`sources`, then `suggestions` with three of the six start-screen questions.
Detection: `services/intents.py`. It is saved like any answer, never a refusal.

Questions about the assistant itself (the whole message, e.g. "Who are you?",
"What can you do?", "Is this accurate?", "Where does your information come
from?", "How up to date is this?") also get a reply without the embedding API or
the LLM, built in `services/assistant_info.py` from real data: the number of
indexed documents (web pages / PDFs), the most recent `last_indexed_at`, the
latest Gemini evaluation (constant `EVAL`, with its date), and the limitations
(English only, may be wrong, check important details with AUPP). No sources, no
suggestions, never a refusal.

Everyday questions (the whole message: today's, tomorrow's or yesterday's date,
the time, "How are you?", "Can you help me?", a joke, a compliment) get a fixed
reply and three `suggestions`, no embedding and no LLM, never a refusal
(`intents.everyday_topic()`). Dates and the time come from the server's clock in
Cambodian time. Weather is still declined; sums and general knowledge get a general answer (next paragraph).

General questions (not about AUPP, e.g. "What is the capital of France?"): when
nothing retrieved is close enough, or the LLM gives one of its two fixed refusals, one more
LLM call with a separate prompt (`services/general.py`) answers simple, harmless
questions in 1 to 3 sentences. The server adds the label "General answer, not from
AUPP sources:"; no sources, three `suggestions`, `intent` = `general`, not a
refusal. Questions naming AUPP, about universities, needing live information,
long tasks and personal advice are declined as before. If the extra call hits the
provider's limit, the reply is the usual "busy" or "daily limit" error (503, or an
`error` event), not a refusal; after any other failure, the refusal is sent.

Someone in distress ("I want to give up", "I don't want to live") gets a fixed, caring
reply with emergency numbers, a helpline page and AUPP's Student Affairs
(`services/wellbeing.py`), checked before everything else: no LLM, no suggestions,
`intent` = `everyday`. Banter ("bruh", "are you gay", "you are stupid", only emoji)
gets a fixed reply like the everyday questions. "What do you mean?" does too, except
after a real answer, which the LLM then explains.

"Any way to pay less?" is searched and answered as a question about scholarships,
loans and the sibling discount (`retriever.PAY_LESS_QUESTION`), as a short overview.

Questions about a word's meaning ("What does plagiarism mean?") that AUPP's text uses
without explaining: one sentence starting "In general," defines it, without a
citation, then AUPP's rules follow with citations (`rag_service.MEANING_REMINDER`).

Questions in Khmer (more Khmer than Latin letters) get a fixed reply in Khmer and
English asking for English (`intents.KHMER_REPLY`), with three `suggestions`, no
embedding and no LLM. Counted as a refusal, so analytics show the demand.

Follow-ups: when the conversation already has a real question and the new one
looks dependent (5 words or fewer, or contains it / that / this / they / there /
those / what about…), one extra LLM call rewrites it into a standalone question
(`services/followup.py`), used for the search and in the answer prompt. The chat
and the saved message (analytics) keep the visitor's wording. If the rewrite
fails (busy, daily limit, odd output), the original is used.

Faculties and majors ("What majors does AUPP offer?", "Tell me about the Faculty
of Law", "What dual degree programs are there?") are not searched for: the server
writes the full list of degrees, with citations, from a checked table
(`services/programs.py`). For several faculties there is no embedding and no LLM
call; for one faculty the LLM writes a short introduction from the faculty's page.

Overview questions (the whole message, e.g. "Tell me about AUPP", "What is
AUPP?", "overview", "everything about AUPP") are answered by the LLM from fixed
topic searches instead of a search for the question (`services/overview.py`):
Admissions, Programs, Tuition, Scholarships and financial aid, Campus and
contact, 2 chunks each (chunks above `RETRIEVAL_MAX_DISTANCE` and empty topics
left out). One section per topic with citations, then the fixed line "Ask me
more about any of these." and `suggestions`. All overview wordings share one
answer-cache entry.

These fixed replies (small talk, about the assistant, everyday questions) are saved with `chat_messages.intent` set (`greeting`,
`thanks`, `goodbye`, `about_assistant` or `everyday`; general answers are `general`; NULL for ordinary answers and for
questions), so analytics can count them, e.g.
`SELECT intent, count(*) FROM chat_messages WHERE intent IS NOT NULL GROUP BY intent`.

### `POST /api/chat`

Same body; returns the whole answer at once (used by the evaluation script):
`{"session_id", "message_id", "answer", "sources", "was_refusal", "suggestions", "intent"}`
(`suggestions` is empty except after small talk or a refusal; `intent` is set only
for replies that don't come from AUPP sources). Errors:
404 unknown session, 503 busy, daily limit or starting up (see Health), 500 other.
`POST /api/chat/stream` also answers 503 "starting up" (a plain JSON error,
before any event) while the index is being restored.

## Feedback (no login)

`POST /api/feedback` with `{"chat_message_id", "rating": "helpful" | "not_helpful", "reason": "incorrect" | "missing" | "unclear" | "other" | null, "comment": ""}`.
One rating per answer: rating again updates it. 404 if the id is not an assistant answer.

## Staff login

`POST /api/auth/login` with `{"email", "password"}` → `{"access_token", "token_type": "bearer", "user": {"id", "email", "full_name", "role"}}`.
401 wrong email or password (same message for both); 403 if the account is not
an admin. The token expires after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 24 h).
Rate limit: `LOGIN_RATE_LIMIT` (default 5 per minute per IP, every attempt counted), then
429 `"Too many login attempts. Please wait a minute and try again."`.
Send it as `Authorization: Bearer <token>`.

`GET /api/auth/me` → the logged-in user; 401 without a valid token.

## Documents (admin)

All need an admin token: 401 without a valid token, 403 for a non-admin.

| Route | Result |
|---|---|
| `GET /api/documents` | Every document: `id, title, source_url, document_type, status (pending/indexed/failed), version, last_indexed_at, created_at, chunk_count, is_upload, last_message` |
| `POST /api/documents/upload` | Multipart: `file` (PDF, max `MAX_UPLOAD_MB`, default 20) and optional `title`. 202 `{"message", "document_ids"}`; indexing runs in the background. 400 not a PDF, 413 too big, 409 another job is running. A file with the same name as an earlier upload replaces it. |
| `POST /api/documents/upload-faq` | Multipart: `file` (a Student Portal FAQ list exported as CSV, max 2 MB), `title` (required) and `source_url` (the portal list, starting with `https://aupp.sharepoint.com/`). 202 `{"message", "document_ids"}`; the message gives the number of questions, rows skipped and approved names kept. 400 not a CSV, no title, not a portal address, unreadable CSV, missing Question/Answer column, or rows naming a person or a mobile number (each row listed); 409 the portal list is already another FAQ's source, or another job is running; 413 too big. The same title (any letter case) replaces that FAQ. |
| `POST /api/documents/refresh` | `{"document_ids": [...]}` or `{}` for every seed source. 202; 404 unknown id; 409 busy. |
| `DELETE /api/documents/{id}` | 204; removes the document, its chunks and vectors. 404; 409 busy. |
| `GET /api/documents/{id}/chunks` | The document's chunks in order: `chunk_index, section_title, page_number, content`. |
| `GET /api/documents/logs` | The latest 50 ingestion runs, newest first. |
| `GET /api/documents/{id}/file` | **No login.** The uploaded PDF, shown inline (source cards link here). 404 for seed documents and FAQ lists (their CSV is never served; their sources link to the portal). |

## Admin analytics

| Route | Result |
|---|---|
| `GET /api/admin/analytics` | `total_questions, total_answers, refusals, refusal_rate, helpful, not_helpful, helpful_ratio` (null without ratings), `questions_per_day` (the last 30 days, Cambodian time, oldest first), `top_questions` (20, lower-cased and trimmed). |
| `GET /api/admin/feedback` | The latest 100 ratings, each with the question and the answer it rated. |
