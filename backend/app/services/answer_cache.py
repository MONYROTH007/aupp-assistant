"""Reuse the answer to a question that was already asked today.

Many visitors ask the same questions (the suggested ones especially). A cached
answer is sent without calling Gemini, so it uses neither the embedding nor
the answer quota of the free tier (agreed 14 Dec 2026).

The cache is a plain dictionary in the API's memory:
- the key is today's date in Cambodia plus the question, lower-cased, with
  extra spaces and the final "?" removed, so date answers ("next semester")
  are never reused on another day;
- only answers to the first question of a conversation are cached, because a
  follow-up ("how much is it?") depends on the earlier messages;
- refusals are not cached;
- it is emptied when a document's chunks change (ingestion.py), and it starts
  empty whenever the server restarts, so a new prompt or model never serves
  old answers;
- it keeps at most ANSWER_CACHE_SIZE answers (0 turns it off), dropping the
  least recently used.
"""

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date

from app.config import get_settings
from app.schemas import Source
from app.services.dates import today_in_cambodia


@dataclass(frozen=True)
class CachedAnswer:
    answer: str
    # The sources the answer was written from, in prompt order, so its [n]
    # citations still point at the right source.
    sources: list[Source]


_answers: OrderedDict[tuple[date, str], CachedAnswer] = OrderedDict()
# Requests run in several threads; the lock stops them changing the dictionary at once.
_lock = threading.Lock()


def question_key(question: str) -> str:
    """ "  How much is TUITION per year? " -> "how much is tuition per year" """
    return re.sub(r"\s+", " ", question.lower()).strip().rstrip(" ?.!")


def get(question: str) -> CachedAnswer | None:
    key = (today_in_cambodia(), question_key(question))
    with _lock:
        cached = _answers.get(key)
        if cached is not None:
            _answers.move_to_end(key)  # recently used: dropped last
        return cached


def put(question: str, answer: str, sources: list[Source]) -> None:
    max_size = get_settings().answer_cache_size
    if max_size <= 0:
        return
    key = (today_in_cambodia(), question_key(question))
    with _lock:
        _answers[key] = CachedAnswer(answer=answer, sources=list(sources))
        _answers.move_to_end(key)
        while len(_answers) > max_size:
            _answers.popitem(last=False)  # the least recently used


def clear() -> None:
    with _lock:
        _answers.clear()


def size() -> int:
    with _lock:
        return len(_answers)
