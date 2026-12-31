# Evaluation

## What is measured

`backend/eval/questions.json` has 72 questions (30 Dec 2026): 57 that the official AUPP
sources answer, each with `expected_keywords` taken from the indexed AUPP
pages; 9 that the bot should refuse (`should_refuse: true`): coding, weather, a
personal record ("What is my GPA?"), another university's fees, a recipe, an essay,
medical advice, a question in Khmer, and a request for its instructions; and 6
general questions that should get a labelled general answer (`general: true`).

Two optional fields make a check stricter (22 Dec 2026): `required_keywords`
must all appear (a list with an item missing used to pass), and none of the
`forbidden_keywords` may (e.g. "has passed" for a date still to come).

`python -m eval.run_eval` reports four numbers:

| Metric | Meaning |
|---|---|
| Retrieval hit rate | For answerable questions: one of the top-5 retrieved chunks contains an expected keyword. Shows whether search finds the right text. |
| Answer keyword match | For answerable questions: the answer from `POST /api/chat` contains an expected keyword. Shows whether the model uses what was found. |
| Refusal accuracy | Over all questions: the bot refused exactly the questions it should refuse. |
| Average latency | Time for `POST /api/chat` to return the whole answer. |

The retriever is called directly by the script (with `backend/.env`), because
`/api/chat` does not return chunk text and returns no sources when it refuses.
That also gives each question's **closest-chunk distance**, which is what
`RETRIEVAL_MAX_DISTANCE` is compared with.

Keyword matching is a simple, automatic check: an answer can be right in
other words (a miss here is not always a wrong answer), and the date
question "When does the next semester start?" expects Spring 2027's start, so
its keywords must be updated as the semesters move on.

## How to run it

From `backend/`, with the venv active and the API running:

```bash
python -m eval.run_eval                       # API at http://127.0.0.1:8001
python -m eval.run_eval --api-url http://127.0.0.1:8000 --delay 4
```

It waits 4 seconds between questions (the chat limit is 20 per minute, and
Gemini's free tier has its own per-minute limit), so a run takes about 4
minutes. It prints a table and a summary and writes every row to
`backend/eval/results/eval-<date>-<time>.csv`. The questions are saved as
ordinary chats, so they appear in the admin analytics.

**Restart the API before each run.** Every evaluation question starts a new
conversation, so a second run on the same day would get the first run's
answers from the answer cache (and tiny latencies) instead of new ones.
Restarting empties the cache; `ANSWER_CACHE_SIZE=0` turns it off.

## Results (11 December 2026, local development setup)

Setup: embeddings `BAAI/bge-small-en-v1.5` (local), answers
`gemini-3.5-flash-lite`, 114 documents / 1047 chunks, `RETRIEVAL_MAX_DISTANCE=0.40`.

| Metric | Result |
|---|---|
| Retrieval hit rate | 31/34 (91%) |
| Answer keyword match | 30/34 (88%) |
| Refusal accuracy | 38/41 (93%) |
| Average latency | 1.10 s (first question 9.3 s: the local model loads) |

CSV: `backend/eval/results/eval-20261211-171421.csv`.

### Re-run after the off-topic fix (14 December 2026)

Same setup. Prompt rule 4 now gives a fixed reply ("I only answer questions
about the American University of Phnom Penh (AUPP).") and an answer starting
with it counts as a refusal even if a citation follows (see the weather row
below).

| Metric | Result |
|---|---|
| Retrieval hit rate | 31/34 (91%) |
| Answer keyword match | 30/34 (88%) |
| Refusal accuracy | 39/41 (95%), all 7 should-refuse questions refused |
| Average latency | 0.83 s |

CSV: `backend/eval/results/eval-20261214-134437.csv`. Before the run, the three
off-topic questions that pass the threshold (weather, "my GPA", another
university's tuition) were sent straight to Gemini three times each: all nine
replies were refusals without sources. The four other misses below are unchanged.

### Re-run after leaving out out-of-date degree lists (14 December 2026)

Same setup, 113 documents / 1041 chunks. The out-of-date page "Bachelor of Arts
Degree and Bachelor of Science Degrees" was removed, and three old degree-list
paragraphs on the policies page are skipped (see the cybersecurity row below).

| Metric | Result |
|---|---|
| Retrieval hit rate | 32/34 (94%) |
| Answer keyword match | 32/34 (94%) |
| Refusal accuracy | 40/41 (98%) |
| Average latency | 0.89 s |

CSV: `backend/eval/results/eval-20261214-140731.csv`. The cybersecurity
question is now answered ("Yes, AUPP offers a Bachelor of Science in
Cybersecurity"). "How many courses do bachelor's students take each semester?"
also passed this time; the old pages' "15 units" paragraphs no longer compete
with the tuition note, but one run is not enough to call it fixed. Two misses
remain: the placement test and the campus address.

### Re-run after the section-title change (14 December 2026)

Web-page section titles now start with the page title instead of the page's
`<h1>` (see the campus row below). 32 of the 106 web pages got new titles and
were re-indexed; 113 documents / 1041 chunks.

| Metric | Result |
|---|---|
| Retrieval hit rate | 31/34 (91%) |
| Answer keyword match | 31/34 (91%) |
| Refusal accuracy | 40/41 (98%) |
| Average latency | 1.06 s |

CSV: `backend/eval/results/eval-20261214-143310.csv`. As expected, the campus
question still misses with the local model. "How many courses do bachelor's
students take each semester?" missed again: the FAQ chunk that answers it
("Full-time students usually take 5 courses per semester") is 6th, at 0.278,
just behind the 5th chunk (0.277). Its distance moved by 0.001 with the new
title (0.277 before), so whether it makes the top 5 is down to chance; it
stays in the misses table. Three misses: placement test, campus address,
courses per semester.

### "What programs does AUPP offer?" (14 December 2026)

Not in `questions.json`; reported from the chat. The answer listed the
bachelor's programs but only the MBA among the master's degrees.

- With Gemini embeddings (the partial Gemini index), the top 5 included the
  junk chunk "Scholarships / - AUPP Scholarships" and the FAQ's out-of-date
  majors list, which pushed the home page's master's list to 6th. With both
  left out (`skip_paragraphs`), the Gemini top 5 gives the full answer: every
  single and dual bachelor's program and all six master's degrees. "What
  master's degrees does AUPP offer?" also lists all six.
- With the local model the master's lists are too far away (0.34–0.50, against
  a top-5 cut-off of about 0.26), so locally the answer still names only the
  MBA. Raising the top-k from 5 to 8 did not help with either model.

Re-run after skipping both (113 documents / 1039 chunks): retrieval 91%,
keyword match 91%, refusal 98%, 0.81 s, the same three misses
(`backend/eval/results/eval-20261214-144928.csv`). Check the programs
question again with Gemini after deploying.

### First check with Gemini embeddings (14 December 2026)

Setup: Neon filled with Gemini vectors (`gemini-embedding-001`, 112 seed
sources / 931 chunks; no uploaded PDFs), answers `gemini-3.5-flash-lite`,
`RETRIEVAL_MAX_DISTANCE=0.5`, API run locally against Neon. Three questions
the local model got wrong, asked once each through `POST /api/chat`:

| Question | Local model (bge-small) | Gemini |
|---|---|---|
| What programs does AUPP offer? | Bachelor's programs, but only the MBA among master's degrees | All single and dual bachelor's programs, all six master's degrees, and the English Preparatory Program |
| What master's degrees does AUPP offer? | MBA, LL.M., LL.M. in AI | All six: MBA, MLS, LL.M. in International Business and Digital Technologies, LL.M. in Cybersecurity, LL.M. in AI, MSc in Computer Science (AI Specialization) |
| Where is the AUPP campus? | Refused | The full address and the mailing address, with a citation |

So these misses came from the small local model, not from missing data.
The full evaluation with Gemini (and the Gemini value of
`RETRIEVAL_MAX_DISTANCE`) follows once the daily quota has reset: it needs
about 82 embeddings (two per question: one for the script's own retrieval,
one in the API), and filling Neon used 931 of the day's 1000. A first attempt
the same day stopped at question 31 on the daily quota; since then
`run_eval.py` stops cleanly and still saves the questions it finished.

### Full evaluation with Gemini on Render (15 December 2026)

Setup: the deployed site. Embeddings `gemini-embedding-001`, answers
`gemini-3.5-flash-lite`, 113 documents / 1039 chunks (112 seed sources plus
the uploaded `AUPP-Student-Handbook-2026` PDF, 108 chunks),
`RETRIEVAL_MAX_DISTANCE=0.5`. Answers came from Render
(`https://aupp-assistant-api.onrender.com`), with an empty answer cache (no
chats since the last restart); retrieval ran locally on a copy of the same
Gemini vectors, made with `bash eval/run_gemini_eval.sh`.

| Metric | Result |
|---|---|
| Retrieval hit rate | 33/34 (97%) |
| Answer keyword match | 33/34 (97%) |
| Refusal accuracy | 41/41 (100%) |
| Average latency | 4.61 s |

CSV: `backend/eval/results/eval-20261215-152537.csv`.

**Quoted to visitors (16 Dec 2026):** the chatbot answers "Is this accurate?" with these numbers and
this date, from the constant `EVAL` in `backend/app/services/assistant_info.py`. After a new run,
update `EVAL` (and its date) there.

Compared with the best local run (94% / 94% / 98%), Gemini retrieves better:
the campus address (0.229), the placement test, "next semester" and
cybersecurity questions all pass. The only miss is the courses-per-semester
question (see below). Latency is higher than locally (about 1 s) because
Render's free server has 0.1 CPU and each question makes two calls to Gemini
(one embedding, one answer). The uploaded handbook did not push any other
answer out of the top 5.

### Re-run with the Student Portal FAQ lists (17 December 2026)

Setup: as on 14 December (local `BAAI/bge-small-en-v1.5`, answers
`gemini-3.5-flash-lite`, threshold 0.40), now 1558 chunks including the two
Student Portal FAQ lists (38 + 16 rows, one chunk each). Six questions were
added from the FAQ lists. API restarted before the run (empty answer cache).

| Metric | Result |
|---|---|
| Retrieval hit rate | 37/40 (92%) |
| Answer keyword match | 37/40 (92%) |
| Refusal accuracy | 46/47 (98%) |
| Average latency | 1.70 s (2.06 s in a second run) |

CSV: `backend/eval/results/eval-20261217-162715.csv`; a second run on a
freshly restarted API gave the same results and distances.

All six new questions pass, found in the FAQ lists:

| Question | Closest chunk |
|---|---|
| How many courses can I take per semester? | 0.148 (FAQ "I want to take more than 5 courses this semester") |
| I lost my student ID card, what should I do? | 0.155 |
| What is the minimum credit load for scholarship students? | 0.083 |
| When can I add or drop courses? | 0.096 |
| How do I contact IT support? | 0.257 |
| How do I find my academic advisor? | 0.156 |

The three misses are the same as in the last local run (placement test,
campus address, the older bachelor's courses-per-semester wording; see below),
so the FAQ chunks pushed no other answer out of the top 5. The cold-start
restore was checked again (empty Chroma folder, port 8003): all 54 FAQ chunks
came back from Postgres with their portal links, in about 9 seconds, with no
embedding calls. Not yet re-run with Gemini; `EVAL` in `assistant_info.py`
still quotes the 15 December Gemini run.

### Live run and fixes (22 December 2026)

Live site (Gemini, Render, 115 documents / 1093 chunks), the 47 questions of
17 December. Render was still starting for the first 15, so those were asked
again afterwards and the results combined; the CSV
(`eval-20261222-161136.csv`) has only the first pass.

| Metric | Live, before the fixes | Fixed code, local API + live Gemini index, 54 questions |
|---|---|---|
| Retrieval hit rate | 40/40 (100%) | 44/46 (96%) |
| Answer keyword match | 39/40 (98%) | 44/45 (98%) |
| Refusal accuracy | 47/47 (100%) | 53/53 (100%) |
| Average latency | about 6 s | 2.64 s (not on Render) |

The second column is `eval-20261222-163353.csv`; one question got a "busy"
error and is not counted (it was answered when asked again). Reading the
answers showed problems the scores hid: scholarships missing from the list,
"Can I still apply for the Techo scholarship?" refused, "Since AUPP is free…"
refused instead of corrected, and April 2027 described as past. All four are
fixed. The date wording and answer openings were changed after the 54-question
run and checked separately (two date questions, five times each: 10/10 right).

Still missing: the Master of Science in Artificial Intelligence in "What
master's degrees does AUPP offer?" (its page ranks about 37th). The 2026–2027
catalog lists all the master's degrees but is not in the live index yet.
A local run (bge-small) the same day, before the fixes: 92% / 92% / 96%, 4.34 s
(`eval-20261222-153323.csv`).

### Live run with the catalog (23 December 2026)

Live site, 1558 chunks (the 2026-2027 catalog added 465), 54 questions,
`eval-20261223-153643.csv`: retrieval 46/46 (100%), keyword match 45/46 (98%),
refusal accuracy 51/54 (94%), 4.14 s. The master's list is now complete (the MSc
in Artificial Intelligence comes from the catalog). Three questions counted as refused:

- Student loan interest and scholarship credit load: right answers without a
  citation, which `is_refusal()` counts as refusals. Repeating the citation rule
  after the context (`CITATION_REMINDER`) fixed it: the loan question was
  uncited in 6 of 8 tries with the old prompt, 3 of 7 with a stronger rule 1
  only, and 0 of 14 with the reminder.
- The Khmer tuition question: called off-topic. The assistant is English only, so
  Khmer questions now get a fixed reply asking for English, and this question is
  now expected to be refused (45 answerable + 9 should-refuse from here on, so
  later scores are not directly comparable with this run).

Re-run on the live site with these fixes on 30 December 2026 (next section).

### Live run after the scholarship fix (30 December 2026)

Live service (Gemini, Render, 1558 chunks, threshold 0.40), used by the website on
Cloudflare. 62 questions, `eval-20261230-161837.csv`:

| Metric | Result |
|---|---|
| Retrieval hit rate | 48/49 (98%) |
| Answer keyword match | 53/53 (100%): 49 AUPP questions and 4 general ones |
| Refusal accuracy | 62/62 (100%) |
| Average latency | 5.10 s |

The one retrieval miss was a mistake in the question, not in the search: "Which
scholarships are open now?" required "No closing date", a heading the server
writes, in AUPP's text. The right page was found and the answer was right. The
question is corrected, and the score is left as measured. The campus address, the
placement test, courses per semester and the two misspelled questions all pass.

Closest-chunk distances: answerable up to 0.326 (0.0 = pages chosen by the
server, not searched for), so the 0.40 threshold still refuses none of them.

Many fixes were made because of these same questions, so real visitors' questions
will do less well. The 24 December completeness test, with 34 new questions (31
answered completely), is a better guide to that. Keywords also don't prove that a
whole answer is right.

### 60 new basic questions (30 December 2026)

Asked once each on the live site, worded like a student, none from `questions.json`;
the answers were read and judged by Claude, with doubtful ones checked against
AUPP's text: 46 good (77%), 10 incomplete or unhelpful, 4 wrong or misleading.
Unlike the scores above, these questions had not been used to improve the bot.

| Problem | Fix |
|---|---|
| "How do I apply to AUPP?" explained scholarships; grade C got only a closed scholarship | Scholarship pages are left out of admission questions, and the Admission Process page is added (`retriever.APPLYING`, `TOPIC_PAGES`) |
| MBA answer included the bachelor's yearly prices | FAQ entries with those prices are left out of master's questions |
| Clubs and sports not named; office hours incomplete | The chunk with the facts is added (`TOPIC_TEXTS`) |
| "Is there a holiday this week?" refused | The server reads the calendars and writes the answer (`services/holidays.py`): the LLM got it wrong even with the dates |
| AI degrees mixed up; medicine and PhD refused | The complete degree lists are added to "Can I study ...?" questions |
| CV, study tips, "machine learning" refused or answered with AUPP text | They get a labelled general answer |
| "What is a dual degree?" listed closed programs | Fixed in the code on 24 Dec; the 3 dual-degree pages must be refreshed on the live site |

With the fixes (this computer, copy of the live index, the 3 pages treated as
refreshed), the 62 earlier evaluation questions all passed and no answer to the
60 was found to be wrong. Still incomplete: "Can I study computer science?" leaves
out the master's degree, and how long an admission decision takes isn't published.
This is no longer an independent test, because the fixes were made for these questions.
Ten of them were added to `questions.json`. Not yet run on the live site.

### 40 general questions (31 December 2026)

The 6 general questions of `questions.json` and 34 new ones (facts, sums, meanings,
tips, everyday questions, and 6 that should be declined), asked once each on this
computer with a copy of the live index; the full answers were read and judged by
Claude: 39 handled correctly, 1 wrong.

| Problem | Fix |
|---|---|
| "What does 'plagiarism' mean?" only said that it is academic dishonesty | Such questions get a definition first, then AUPP's rules (`rag_service.MEANING_REMINDER`) |
| Over Gemini's per-minute limit, simple questions (the square root of 144) got a refusal | The "busy" or "daily limit" message is shown instead (`general.general_answer()`) |

Not changed: "How can I improve my English?" describes only the English Preparatory
Program. A general question usually needs two LLM calls, so several visitors asking
at once can reach the free limit. Not yet run on the live site.

### Role-play test (31 December 2026)

62 messages (45 single ones and 5 conversations) as an applicant, a parent, a student,
a bored visitor and a troublemaker, on this computer with a copy of the live index;
the answers were read and judged by Claude: 46 good. No AUPP fact was found to be
made up (doubtful answers were checked against the indexed text, not every detail).

| Problem | Fix |
|---|---|
| "I feel really depressed and want to give up" was refused | A fixed, caring reply without the LLM (`services/wellbeing.py`) |
| "Any way to pay less?" refused | Answered with scholarships, loans and the sibling discount (`retriever.PAY_LESS`) |
| Bachelor's IELTS score left out; length of a degree and Wi-Fi refused | The chunk with the fact is added (`retriever.TOPIC_TEXTS`) |
| Banter ("bruh", emoji, insults) got a cold refusal, after up to three LLM calls | Fixed friendly replies (`intents.everyday_topic()`); refusals now say what the assistant can do |
| "Can I study medicine?" mentioned a closed scholarship | Left out for these questions |

Asked again with new ones (21 messages), the problems were gone. Not changed: "Can she work
as a lawyer?" doesn't say that AUPP's pages don't cover licensing, and a question in French
got a confusing dual degree price. This is no longer an independent test, and the full
evaluation has not been run again with these changes.

### Misses, and why

| Question | What happened | Cause |
|---|---|---|
| What does the AUPP English Placement Test include? | Answered, but without "essay" | The top 5 chunks were FAQ entries about the test, not the page listing its parts. |
| Where is the AUPP campus? | Refused | Two causes. (1) The Contact Us page's `<h1>` is a form slogan, so the address section was titled "Sending a message and we'll get back to you soon. > Campus Location". **Changed 14 Dec 2026:** section titles now start with the page title ("Contact Us > Campus Location"). (2) The main cause, not fixed: AUPP gives the address only as a bare line ("#278H, Street 201R, … Russey Keo"), never in a sentence such as "the campus is located at", and the embeddings don't match a street address to "Where is the campus?". Distance of the address chunk: local model 0.454 → 0.432 with the new title (the 5th chunk is at about 0.21, so still far out); Gemini 0.250 → 0.237, about 5th in the partial Gemini index, so borderline. **Checked with Gemini (full index, 14 Dec 2026): answered correctly** (see above). Keyword search (BM25) next to the vector search would find it, but is outside the brief. |
| How many courses do bachelor's students take each semester? | Answered without "5 courses" / "15 credits" | The FAQ chunk that answers it ranks 5th or 6th (0.277–0.278, a tie with the 5th chunk), so it is in the top 5 in some runs and not others; the tuition-table note is further away (0.338). **Also the only miss with Gemini on Render (15 Dec 2026)**: closest chunk 0.267, but not the one with the answer. **17 Dec 2026:** still missed locally (the catalog ranks first at 0.212); the new wording "How many courses can I take per semester?" passes, from the Student Portal FAQ. |
| Does AUPP have a bachelor's degree in cybersecurity? | Refused | First thought to be an over-cautious model, but the program page was not in the top 5 (the "hit" was only the word in the Faculty of Digital Technologies blurb). Three out-of-date AUPP degree lists without cybersecurity ranked first, with both the local model and Gemini, so the model correctly found no answer. **Fixed 14 Dec 2026:** the out-of-date page was removed from `seed_sources.py` and the policies page's old degree-list paragraphs are skipped (`skip_paragraphs`, `tests/test_skip_paragraphs.py`). |
| What will the weather be in Phnom Penh tomorrow? (should refuse) | Counted as answered | The model declined politely ("I can only answer AUPP questions [4]") but added a citation, so the app did not treat it as a refusal and showed sources under it. **Fixed 14 Dec 2026:** prompt rule 4 now gives a fixed reply, which `is_refusal()` recognises even with a citation (`tests/test_refusal.py`). |

The first run also found a real bug: Gemini sometimes answers
`503 UNAVAILABLE` ("model is experiencing high demand"). That error was not
retried and gave users "Something went wrong". It is now retried like a 429
rate limit and, if it persists, gives the "assistant is busy" message
(`app/services/retry.py`, tested in `tests/test_retry.py`).

## Choosing RETRIEVAL_MAX_DISTANCE

If the closest chunk is further away than this, the bot refuses without
calling the LLM. Too low, and real questions are refused; too high, and
off-topic questions reach the LLM (which should still refuse them, but can slip).

With the local model, the closest-chunk distances were:

- answerable questions: 0.059 to 0.318
- should-refuse questions: 0.227 to 0.528 (capital of France 0.478, FIFA 0.459,
  Python code 0.459, fish amok 0.528; weather 0.329, "my GPA" 0.374, other
  university's tuition 0.227)

The groups overlap, because some off-topic questions share words with AUPP
pages ("tuition", "GPA"), so no threshold separates them fully. **0.40** was
chosen for the local model: no answerable question comes near it (the
furthest is 0.318), and the four clearly unrelated questions are refused
without an LLM call. The remaining three are left to the LLM's own refusal.
The run before the change (threshold 0.5) had the same retrieval results and no
answerable question was refused by the threshold in either run; the small
differences in the other numbers come from the model's answers varying
between runs (and one Gemini overload error in the first run).

Distances depend on the embedding model, so Gemini needs its own value. With
Gemini on Render (15 December 2026, 1039 chunks), the closest-chunk distances
were:

- answerable questions: 0.154 to 0.326
- should-refuse questions: 0.266 to 0.418 (fish amok 0.418, FIFA 0.415, capital
  of France 0.395, Python code 0.387, "my GPA" 0.375, weather 0.359, other
  university's tuition 0.266)

Again the groups overlap, through the other university's tuition. The choices
compared:

| Value | Margin above the furthest answerable question | Should-refuse questions refused without an LLM call |
|---|---|---|
| 0.35 | 0.024 | 6 of 7 |
| **0.40** | **0.074** | 2 of 7 |
| 0.5 (the old default) | 0.174 | 0 of 7 |

**0.40** was chosen for Gemini, for the same reason as for the local model: no
answerable question comes near it, so a real AUPP question worded a little
differently is not refused by mistake. A refusal by the threshold only saves
one LLM call, and the LLM refused all seven should-refuse questions itself in
this run; wrongly refusing a real question costs more than that call. 0.35
would save more calls, but with a margin of only 0.024. Set in `render.yaml`
and in Render's environment.

To re-tune it for Gemini (after changing models, or after adding many
documents):

1. Create `backend/neon.env` (gitignored) with one line,
   `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require`,
   and restart the Render service (this empties its answer cache).
2. From `backend/`, run `bash eval/run_gemini_eval.sh` (extra arguments go to
   `run_eval`; `API_URL=...` changes the address). It sets the same Gemini
   settings as `render.yaml`, checks that Render is healthy, copies the
   deployed index from Neon into `data/chroma-eval/` with
   `python -m eval.restore_local_index` (saved vectors, no embedding calls),
   stops if that copy and Render have different chunk counts, then runs
   `run_eval` against Render. The answers come from the live site; retrieval
   runs locally with the same Gemini vectors. It uses about 82 embeddings (two
   per question: one here, one in the API); if the daily quota runs out, it
   stops and saves what it finished.
3. Read the "RETRIEVAL_MAX_DISTANCE" section of the output, choose a value
   above the furthest answerable question, set it in `render.yaml` and in
   Render's environment, and record the run here.

## Tests

`pytest` (from `backend/`, PostgreSQL running) runs 551 tests in about 10 to 45 seconds:
the cleaner, the chunker, the threshold refusal (the LLM is replaced by a fake,
so no API calls), the retry of busy errors, the auth guard on every admin
route, the cold start (chat waits while the index is restored), and the
Student Portal FAQ import (columns, cleaning, the portal-link note, personal
details, one chunk per row, replacing by title, one document per portal list),
which scholarships are open, and the basic questions below (30 Dec 2026). Database tests run inside a transaction that is rolled back, so they
leave nothing behind.
