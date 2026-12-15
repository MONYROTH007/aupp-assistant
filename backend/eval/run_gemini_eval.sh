#!/usr/bin/env bash
# Evaluate the deployed (Gemini) setup: answers from Render, retrieval run here
# with the same Gemini vectors, copied from Neon (no embedding calls for that).
#
# Usage, from backend/ (no venv activation needed):
#     bash eval/run_gemini_eval.sh                 # extra arguments go to run_eval, e.g. --delay 6
#
# Needs backend/neon.env (gitignored, like every *.env) with one line:
#     DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require
# GOOGLE_API_KEY comes from backend/.env as usual.
#
# Uses about 82 Gemini embeddings (41 questions x 2). Before running:
#   1. the daily quota has reset (midnight Pacific = 15:00 in Cambodia),
#   2. the handbook PDF is uploaded and indexed on Render,
#   3. the Render service was restarted (empties the answer cache).
set -euo pipefail
cd "$(dirname "$0")/.."

API_URL="${API_URL:-https://aupp-assistant-api.onrender.com}"
PYTHON=".venv/Scripts/python.exe"
[ -x "$PYTHON" ] || PYTHON=".venv/bin/python"

if [ ! -f neon.env ]; then
    echo "Missing backend/neon.env. Create it with one line:"
    echo "    DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require"
    exit 1
fi
# Read the value instead of sourcing the file: Neon URLs contain '&'.
DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' neon.env | tr -d "\r\"'")"
[ -n "$DATABASE_URL" ] || { echo "neon.env has no DATABASE_URL line"; exit 1; }

# The same settings as render.yaml. RETRIEVAL_MAX_DISTANCE is Render's current
# value, so the threshold advice at the end compares against what is live.
export DATABASE_URL
export EMBEDDING_PROVIDER=gemini EMBEDDING_MODEL=gemini-embedding-001
export LLM_PROVIDER=gemini LLM_MODEL=gemini-3.5-flash-lite
export CHROMA_COLLECTION=aupp_docs CHROMA_DIR=data/chroma-eval
export RETRIEVAL_MAX_DISTANCE=0.40

echo "== 1/3 Render health ($API_URL)"
health="$(curl -s -m 90 "$API_URL/api/health")" || { echo "Render did not answer"; exit 1; }
echo "$health"
# Match the overall status at the start: the database part also says "status":"ok".
case "$health" in
    '{"status":"ok"'*) ;;
    '{"status":"starting"'* | '{"status":"indexing"'*)
        echo "Render is still restoring or indexing; wait until it says \"ok\"."; exit 1 ;;
    *) echo "Render is not healthy."; exit 1 ;;
esac
render_chunks="$(echo "$health" | sed -n 's/.*"\([0-9][0-9]*\) chunks indexed".*/\1/p')"

echo
echo "== 2/3 Copy the deployed index from Neon into $CHROMA_DIR"
"$PYTHON" -m eval.restore_local_index
local_chunks="$("$PYTHON" -c "from app.services.vector_store import get_collection; print(get_collection().count())")"
if [ "$local_chunks" != "$render_chunks" ]; then
    echo "Chunk counts differ: Render $render_chunks, local copy $local_chunks."
    echo "Restart the Render service (it restores from Neon too), wait for status ok, and run this again."
    exit 1
fi
echo "Render and the local copy both have $local_chunks chunks."

echo
read -r -p "Did you restart the Render service since the last eval run (answer cache)? [y/N] " answer
[ "$answer" = "y" ] || [ "$answer" = "Y" ] || { echo "Restart it on the Render dashboard first."; exit 1; }

echo
echo "== 3/3 Evaluation"
"$PYTHON" -m eval.run_eval --api-url "$API_URL" "$@"
