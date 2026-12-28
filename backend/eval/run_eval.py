"""Evaluate the chatbot on eval/questions.json.

Usage, from backend/ with the venv active and the API running:
    python -m eval.run_eval                                  # API at http://127.0.0.1:8001
    python -m eval.run_eval --api-url http://127.0.0.1:8000 --delay 4

For each question it measures:
  - retrieval hit: the chunks found contain an expected keyword, and every
    required one (required_keywords, for "list all" questions). The
    retriever is called directly (in this process, with backend/.env), because
    /api/chat doesn't return chunk text, and returns no sources when it refuses.
    So backend/.env must use the same embedding model and index as the API.
  - best distance: the closest chunk's cosine distance, used to tune
    RETRIEVAL_MAX_DISTANCE (questions further away than that are refused).
  - answer keyword match: the answer from POST /api/chat contains an expected keyword,
    every required one, and none of the forbidden_keywords.
  - refusal accuracy: the bot refused exactly the questions it should refuse.
  - general questions ("general": true, not about AUPP): answered with the
    "General answer" label and an expected keyword. Not counted as a retrieval hit.
  - latency of POST /api/chat.

It prints a table and a summary, and writes every row to eval/results/*.csv.
Each question uses two embeddings (one here, one in the API). If the daily
free-tier quota runs out part-way, it stops and still reports and saves the
questions it finished.
The questions are saved as ordinary chats, so they show up in the admin analytics.
"""

import argparse
import csv
import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import httpx

from app.config import get_settings
from app.routers.chat import DAILY_LIMIT_MESSAGE
from app.services.general import is_general
from app.services.retriever import retrieve
from app.services.retry import DailyQuotaError

EVAL_DIR = Path(__file__).resolve().parent
QUESTIONS_FILE = EVAL_DIR / "questions.json"
RESULTS_DIR = EVAL_DIR / "results"


@dataclass
class Result:
    question: str
    should_refuse: bool
    was_refusal: bool | None  # None if the API call failed
    refusal_correct: bool | None
    retrieval_hit: bool | None  # None for questions that should be refused
    answer_match: bool | None  # None for questions that should be refused, or if the call failed
    best_distance: float | None
    latency_seconds: float | None
    error: str = ""
    general: bool = False  # not about AUPP, but should get a labelled general answer


def contains_any(text: str, keywords: list[str]) -> bool:
    text = text.lower()
    return any(keyword.lower() in text for keyword in keywords)


def contains_all(text: str, keywords: list[str]) -> bool:
    text = text.lower()
    return all(keyword.lower() in text for keyword in keywords)


def answer_is_right(answer: str, item: dict) -> bool:
    """One expected keyword, every required one (for lists), and no forbidden one
    (e.g. "was April" for a date that is still to come)."""
    return (
        contains_any(answer, item["expected_keywords"])
        and contains_all(answer, item.get("required_keywords", []))
        and not contains_any(answer, item.get("forbidden_keywords", []))
    )


def evaluate(item: dict, client: httpx.Client) -> Result:
    question, keywords, should_refuse = item["question"], item["expected_keywords"], item["should_refuse"]
    general = item.get("general", False)

    chunks = retrieve(question)
    best_distance = round(chunks[0].distance, 3) if chunks else None
    found_text = "\n".join(chunk.text for chunk in chunks)
    retrieval_hit = None if should_refuse or general else (
        contains_any(found_text, keywords) and contains_all(found_text, item.get("required_keywords", []))
    )

    started = time.perf_counter()
    try:
        response = client.post("/api/chat", json={"message": question})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        detail = exc.response.json().get("detail", "") if isinstance(exc, httpx.HTTPStatusError) else str(exc)
        return Result(question, should_refuse, None, None, retrieval_hit, None, best_distance, None, f"API error: {detail}", general)
    latency = round(time.perf_counter() - started, 2)

    body = response.json()
    was_refusal = body["was_refusal"]
    return Result(
        question=question,
        should_refuse=should_refuse,
        was_refusal=was_refusal,
        # An AUPP question must never get a general answer.
        refusal_correct=was_refusal == should_refuse and is_general(body["answer"]) == general,
        retrieval_hit=retrieval_hit,
        answer_match=None if should_refuse else answer_is_right(body["answer"], item),
        best_distance=best_distance,
        latency_seconds=latency,
        general=general,
    )


def rate(values: list[bool | None]) -> str:
    counted = [v for v in values if v is not None]
    return f"{sum(counted)}/{len(counted)} ({sum(counted) / len(counted):.0%})" if counted else "n/a"


def mark(value: bool | None) -> str:
    return "-" if value is None else ("yes" if value else "NO")


def print_report(results: list[Result]) -> None:
    print(f"\n{'Question':<58} {'Refuse?':<8} {'Refused':<8} {'Hit':<4} {'Match':<6} {'Dist':>6} {'Secs':>6}")
    for r in results:
        print(
            f"{r.question[:57]:<58} {mark(r.should_refuse):<8} {mark(r.was_refusal):<8} "
            f"{mark(r.retrieval_hit):<4} {mark(r.answer_match):<6} "
            f"{r.best_distance if r.best_distance is not None else '-':>6} "
            f"{r.latency_seconds if r.latency_seconds is not None else '-':>6}"
            + (f"  {r.error}" if r.error else "")
        )

    latencies = [r.latency_seconds for r in results if r.latency_seconds is not None]
    print("\nSummary")
    print(f"  Retrieval hit rate     {rate([r.retrieval_hit for r in results])}")
    print(f"  Answer keyword match   {rate([r.answer_match for r in results])}")
    print(f"  Refusal accuracy       {rate([r.refusal_correct for r in results])}")
    print(f"  Average latency        {sum(latencies) / len(latencies):.2f} s" if latencies else "  Average latency        n/a")
    if failed := sum(1 for r in results if r.error):
        print(f"  API errors             {failed} (not counted above)")
    print_threshold_advice(results)


def print_threshold_advice(results: list[Result]) -> None:
    """Show how the closest-chunk distances of answerable and off-topic questions
    compare with RETRIEVAL_MAX_DISTANCE, to help choose its value."""
    threshold = get_settings().retrieval_max_distance
    answerable = sorted(r.best_distance for r in results if not r.should_refuse and not r.general and r.best_distance is not None)
    off_topic = sorted(r.best_distance for r in results if (r.should_refuse or r.general) and r.best_distance is not None)
    if not answerable or not off_topic:
        return
    print(f"\nRETRIEVAL_MAX_DISTANCE is {threshold} (embedding model: {get_settings().embedding_model_id})")
    print(f"  Answerable questions, closest chunk: {answerable[0]} to {answerable[-1]}")
    print(f"  Should-refuse and general questions, closest chunk: {off_topic[0]} to {off_topic[-1]}")
    print(f"  Answerable questions refused by the threshold alone: {sum(d > threshold for d in answerable)}")
    print(f"  Should-refuse and general questions that pass the threshold (the LLM must call them off-topic): {sum(d <= threshold for d in off_topic)}")
    if answerable[-1] < off_topic[0]:
        print(f"  The two groups don't overlap; a threshold between them, e.g. "
              f"{(answerable[-1] + off_topic[0]) / 2:.2f}, separates them.")
    else:
        print("  The groups overlap, so no threshold separates them fully; "
              "the LLM's own refusal handles the rest.")


def write_csv(results: list[Result]) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"eval-{datetime.now():%Y%m%d-%H%M%S}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(asdict(results[0])))
        writer.writeheader()
        writer.writerows(asdict(r) for r in results)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the AUPP Assistant.")
    parser.add_argument("--api-url", default="http://127.0.0.1:8001", help="where the API runs")
    parser.add_argument(
        "--delay",
        type=float,
        default=4.0,
        help="seconds between questions; stays under the chat limit (20 per minute) and Gemini's free-tier rate",
    )
    args = parser.parse_args()

    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    results = []
    with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=120) as client:
        for number, item in enumerate(questions, start=1):
            print(f"[{number}/{len(questions)}] {item['question']}", flush=True)
            try:
                result = evaluate(item, client)
            except DailyQuotaError:
                # The retriever in this process hit the quota: stop here.
                result = None
            if result is None or DAILY_LIMIT_MESSAGE in result.error:
                print(
                    f"\nStopping: the AI provider's daily free-tier quota is used up. "
                    f"{len(results)} of {len(questions)} questions finished; "
                    "run again after the quota resets for the full set."
                )
                break
            results.append(result)
            if number < len(questions):
                time.sleep(args.delay)

    if not results:
        return 1
    print_report(results)
    print(f"\nWrote {write_csv(results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
