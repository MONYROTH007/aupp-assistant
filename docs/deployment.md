# Deployment (all free tiers)

| Part | Service | Free-tier limits that matter |
|---|---|---|
| Frontend (React) | Cloudflare Workers free (static files only) | none for this project |
| Database (PostgreSQL) | Neon free | 0.5 GB storage (this project uses about 30 MB) |
| Backend (FastAPI) | Render free web service | 512 MB RAM; sleeps after ~15 idle minutes; **files are wiped on every restart, redeploy and wake-up** |
| Embeddings + answers | Google Gemini API free tier | embeddings: about 1000 per day; answers (`gemini-3.5-flash-lite`): about 500 per day and 15 per minute (reported, late 2026; check your project's limits in AI Studio). **Don't enable billing on the Google project**, or usage above the free amounts is charged. |

Check the providers' current free-tier terms before deploying; they change.

## How the design copes with the free tiers

- **Render forgets files.** The Chroma vector index lives on Render's disk, so
  it is lost whenever the server restarts or wakes up. Every chunk's vector is
  also saved in Postgres (`document_chunks.embedding`). On startup, if the
  index is empty, the API copies the vectors back into Chroma in the background
  (a few seconds for ~1000 chunks) **without calling the embedding API**.
  `/api/health` answers immediately and says `"status": "indexing"` until it is
  done. Uploaded PDFs are stored in Postgres (`document_files`) for the same reason.
- **1000 embeddings per day.** Re-embedding the whole index (~1050 chunks) on
  every wake-up would use the day's quota at once; restoring from Postgres
  avoids that. Embeddings are only made when a document is new or has changed,
  plus one per chat question.
- **About 500 answers per day.** Each question that passes the distance
  threshold needs one Gemini answer call. The answer cache
  (`ANSWER_CACHE_SIZE`, default 500) reuses today's answer to a repeated first
  question with no Gemini call at all, so popular questions don't count. When
  the daily limit is reached, visitors see "The assistant has reached its
  daily limit" until the reset (midnight Pacific time, 3 PM in Cambodia).
  For heavy public use, the owner of the Google project can enable paid
  billing with a budget cap; no code change is needed.
- **Render sleeps.** The first request after ~15 idle minutes waits while the
  server starts (often 30–60 seconds). The chat shows the typing indicator
  meanwhile. To avoid this, a free uptime monitor (for example UptimeRobot)
  can request `/api/ping` every 5 minutes (GET or HEAD). `/api/ping` doesn't
  touch the database, so Neon can still pause when nobody chats; don't ping
  `/api/health` that often, or Neon stays awake all month. One service running
  all month (at most 744 hours) stays inside Render's free 750 hours, which
  reset monthly; a second always-on free service would go over.

## Before you start

- The code in a GitHub repository (Render and Cloudflare deploy from it).
- Accounts on Neon, Render and Cloudflare (free, no card needed for these tiers at the time of writing).
- A Gemini API key from https://aistudio.google.com/apikey.

## 1. Database on Neon

1. Create a project (region: Singapore is closest to Cambodia) and copy the
   connection string. Change its start from `postgresql://` to
   `postgresql+psycopg://` (the driver this project uses). Keep `?sslmode=require`.
2. Create the tables, from `backend/` on your computer with the venv active.
   Set the variable only for these commands, so your local `.env` stays pointed at Docker:

   ```bash
   # Git Bash
   export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require'
   alembic upgrade head
   python -m app.scripts.create_admin --email admin@aupp.edu.kh --password "a-long-strong-password" --name "Admin"
   ```

   Use a strong password: the admin page will be on the public internet.

## 2. Fill the index with Gemini embeddings (once, from your computer)

The deployed site uses Gemini embeddings, so the vectors saved in Neon must be
Gemini vectors. In the same terminal (with `DATABASE_URL` still set to Neon):

```bash
export EMBEDDING_PROVIDER=gemini EMBEDDING_MODEL=gemini-embedding-001 \
       CHROMA_COLLECTION=aupp_docs CHROMA_DIR=data/chroma-neon \
       EMBED_BATCH_SIZE=20 EMBED_BATCH_PAUSE_SECONDS=15
python -m app.scripts.ingest_seed
```

In PowerShell, set each variable with `$env:NAME = 'value'` instead of
`export`, and put the Neon address in single quotes (it contains `&`).

The 15-second pause keeps the run under the free tier's per-minute limit
(about 100 embeddings a minute; each chunk counts as one). With a 2-second
pause, Gemini answered `429 RESOURCE_EXHAUSTED` and the script had to wait
and retry. A few "Provider busy" warnings are harmless as long as each source
ends with `success`.

`CHROMA_DIR=data/chroma-neon` keeps this run's local copy of the index apart
from your development index (`data/chroma/`); the copy that matters is in Neon.
You can delete `data/chroma-neon/` once Render shows the right chunk count.

This needs about 1050 embeddings, a little more than one day's quota. When the
quota runs out the script stops with a clear message; run the same command
again the next day and it continues where it stopped (finished documents are
skipped). The vectors go into Neon, which is what Render restores from.
(Done on 14 December 2026: all 112 seed sources, 931 chunks, in one day's
quota. Uploaded PDFs are not seed sources: upload them again from the admin
page after deploying.)

Environment variables override `backend/.env`, so your local settings are not
changed. Close the terminal afterwards so you don't run local commands against Neon by mistake.

## 3. Backend on Render

1. Render dashboard → **New → Blueprint** → choose the repository. Render reads
   `render.yaml` from the project root and creates the `aupp-assistant-api` web service.
2. Fill in the values it asks for:
   - `DATABASE_URL`: the Neon string from step 1 (with `postgresql+psycopg://`).
   - `GOOGLE_API_KEY`: your Gemini key.
   - `CORS_ORIGINS`: the Cloudflare address from step 4 (you can put a placeholder
     now and change it after step 4).
   - `JWT_SECRET_KEY` is generated by Render. The API refuses to start in
     production if it is left as `change-me`.
   - `FAQ_APPROVED_NAMES`: official AUPP contacts that may be named in the
     Student Portal FAQ answers, comma-separated (on 17 December 2026:
     `Mr. Bora`). Leave it empty if there are none. See `docs/decisions.md`.
3. Deploy. In the logs you should see
   `The vector index is empty: restoring it from the database in the background`.
   Then `https://<your-service>.onrender.com/api/health` shows `"status": "ok"`
   and the chunk count of the seed sources (931 on 14 December 2026; it grows
   when you upload PDFs from the admin page).

The start command uses `--proxy-headers`, so the chat limit of 20 questions a
minute applies to each visitor's own IP address. Without it, every visitor
would share one limit (they all arrive from Render's proxy).

## 4. Frontend on Cloudflare Workers

1. Cloudflare → **Workers & Pages → Create application** → import the repository.
   The Worker's name must be the `name` in `frontend/wrangler.jsonc` (`aupp-assistant`).
2. In **Settings → Build**: root directory `frontend`, build command `npm run build`,
   deploy command `npx wrangler deploy`.
3. In the same **Build** section, add the build variable
   `VITE_API_URL` = `https://<your-service>.onrender.com` (no trailing slash). It must be a
   *build* variable: it is built into the page, so it must contain no secrets.
4. Deploy. `frontend/wrangler.jsonc` sends every path (such as `/admin` or
   `/about`) to the React app, so reloading those pages works. Leave Cloudflare
   Access off: it would ask visitors to log in.
5. Put the Worker's address (for example `https://aupp-assistant.monyrothnguon.workers.dev`,
   no trailing slash) in Render's `CORS_ORIGINS`; Render redeploys by itself. Until then the
   page opens but the chat can't reach the API.

## 5. Check it

- Ask a suggested question; the answer streams in with sources.
- `/admin` → log in with the admin account from step 1 → the dashboard lists
  the documents as *indexed*.
- In Render, use **Manual Deploy → Restart service**, then reload `/api/health`
  a few times: `indexing` for a few seconds, then `ok` with the same chunk count.
- `RETRIEVAL_MAX_DISTANCE` is 0.40 for Gemini (tuned 15 Dec 2026). Re-check it after
  changing models or adding many documents: see `docs/evaluation.md`.

## Adding the chatbot to the AUPP website

The chatbot is a separate site; the AUPP web team only has to link to it, and
visitors never need an account. Two options, from simplest:

1. **A link or button** in the AUPP site's menu or footer, opening the chatbot
   in a new tab:

   ```html
   <a href="https://aupp-assistant.monyrothnguon.workers.dev" target="_blank" rel="noopener">Ask AUPP Assistant</a>
   ```

2. **A chat panel inside AUPP pages**: a floating button that opens the
   chatbot in an iframe. The web team adds this once to the site template
   (for example in WordPress, a "custom HTML" footer widget):

   ```html
   <button id="aupp-chat-button" style="position:fixed;right:20px;bottom:20px;z-index:9999;
     padding:12px 18px;border:0;border-radius:24px;background:#1e3a8a;color:#fff;font:600 15px sans-serif">
     Ask AUPP Assistant
   </button>
   <iframe id="aupp-chat-frame" src="https://aupp-assistant.monyrothnguon.workers.dev" title="AUPP Assistant"
     style="display:none;position:fixed;right:20px;bottom:76px;z-index:9999;width:min(400px,calc(100vw - 40px));
     height:min(600px,calc(100vh - 100px));border:1px solid #ccc;border-radius:12px;background:#fff"></iframe>
   <script>
     document.getElementById("aupp-chat-button").onclick = function () {
       var frame = document.getElementById("aupp-chat-frame");
       frame.style.display = frame.style.display === "none" ? "block" : "none";
     };
   </script>
   ```

   The conversation is kept in the browser tab, so it survives moving between
   AUPP pages. If AUPP later uses its own domain for the chatbot (for example
   `assistant.aupp.edu.kh`, added as a custom domain of the Worker, which must
   be in the same Cloudflare account as the domain), add that
   address to Render's `CORS_ORIGINS` too.

## Using an AUPP address

Not done yet (30 December 2026); both options need AUPP's approval. The code
doesn't change, and the `workers.dev` address keeps working.

- **`assistant.aupp.edu.kh`** (no new domain to register): `aupp.edu.kh` is already on
  Cloudflare, but in AUPP's account, and a Worker's custom domain must be in the
  same account. So AUPP's IT team deploys this repository as a Worker in their
  account (same settings as step 4), then adds the address in the Worker's
  **Settings → Domains & Routes → Add → Custom domain**.
- **`aupp-assistant.edu.kh`** (works with the current Worker): not registered when
  checked. AUPP would have to apply to TRC, which runs `.edu.kh`. Then add the
  domain to the Cloudflare account that has the Worker, have TRC set
  Cloudflare's nameservers, and add it as the Worker's custom domain.

Then add the new `https://` address to Render's `CORS_ORIGINS`.

## Updating

- **Code:** push to GitHub; Render and Cloudflare redeploy by themselves.
- **Database changes:** run `alembic upgrade head` against Neon (step 1)
  *before* pushing code that needs the new tables or columns.
- **AUPP pages changed** (new scholarship dates especially: the "which are open?" answer uses them): in the admin dashboard, **Refresh all seed sources**.
  Only changed pages are re-embedded.
- **Student Portal FAQ lists (each semester, or when AUPP changes them):**
  1. Sign in to the AUPP Student Portal and open the list (FAQs, or Academic
     Advising FAQs). In the list's toolbar choose **Export → Export to CSV**.
     Don't edit the file in Excel; if you must, save it as **CSV UTF-8**
     (otherwise characters such as ’ turn into �).
  2. In the admin dashboard, **Documents → Upload a PDF or FAQ (CSV)**, choose
     the file, and use **the same title as before** ("AUPP Student Portal FAQ"
     or "Academic Advising FAQ") with its portal list. The form says which FAQ
     will be replaced; an amber warning means the file, title and list don't
     seem to belong together: check before going on. The same title replaces
     the old version, and unchanged questions are not re-embedded.
  3. If the upload is refused because rows name a person or give a mobile
     number, ask the office that owns the list to change them on the portal
     (for example to an office email), then export again. If the name is an
     official AUPP contact, add it to `FAQ_APPROVED_NAMES` in Render's
     environment instead (Render restarts the API when you save).
  4. Ask one of the FAQ questions in the chat and check the source card.
- **Changing the embedding model:** every vector must be remade (about one
  day of quota). Run step 2 with the new model and `--reindex`, then update
  Render's `EMBEDDING_MODEL` / `CHROMA_COLLECTION`.
