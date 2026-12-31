"""The answer cache: a repeated first question is answered without calling the LLM."""

from datetime import date

from app.config import get_settings
from app.schemas import Source
from app.services import answer_cache, rag_service
from app.services.retriever import RetrievedChunk

TUITION_SOURCE = Source(title="Tuition and Fees", url="https://www.aupp.edu.kh/tuition", section_title="Fees")
ANSWER = "Tuition is $3,000 per semester [1]."


class FakeLLM:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls = 0

    def generate(self, prompt) -> str:
        self.calls += 1
        return self.answer


class CountingRetriever:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, question: str) -> list[RetrievedChunk]:
        self.calls += 1
        distance = get_settings().retrieval_max_distance - 0.1
        return [RetrievedChunk(text="Tuition Fees\n\nTuition is $3,000.", distance=distance, source=TUITION_SOURCE)]


def use_fakes(monkeypatch, answer: str = ANSWER) -> tuple[FakeLLM, CountingRetriever]:
    llm, retriever = FakeLLM(answer), CountingRetriever()
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)
    monkeypatch.setattr(rag_service, "retrieve", retriever)
    return llm, retriever


def test_question_key_ignores_case_spaces_and_final_question_mark() -> None:
    assert answer_cache.question_key("  How much is   TUITION per year? ") == "how much is tuition per year"


def test_repeated_first_question_skips_retrieval_and_llm(db, monkeypatch) -> None:
    llm, retriever = use_fakes(monkeypatch)

    first = rag_service.answer_question(db, "How much is tuition?", None)
    second = rag_service.answer_question(db, "how much is tuition", None)  # a new conversation

    assert llm.calls == 1 and retriever.calls == 1
    assert second.answer == first.answer == ANSWER
    assert second.sources == [TUITION_SOURCE]
    assert not second.was_refusal
    assert second.session_id != first.session_id  # still saved as its own conversation


def test_follow_up_questions_are_never_served_from_the_cache(db, monkeypatch) -> None:
    llm, _ = use_fakes(monkeypatch)

    first = rag_service.answer_question(db, "How much is tuition?", None)
    rag_service.answer_question(db, "How much is tuition?", first.session_id)  # same conversation

    # First answer, then for the follow-up: the search rewrite (it is short) and
    # its own answer, not the cached one.
    assert llm.calls == 3


def test_refusals_are_not_cached(db, monkeypatch) -> None:
    llm, _ = use_fakes(monkeypatch, answer=rag_service.REFUSAL_TEXT)

    rag_service.answer_question(db, "What is the dress code for pets?", None)
    rag_service.answer_question(db, "What is the dress code for pets?", None)

    assert llm.calls == 4  # each time: the answer, then whether it is a simple general question
    assert answer_cache.size() == 0


def test_answers_are_not_reused_on_another_day(db, monkeypatch) -> None:
    llm, _ = use_fakes(monkeypatch)
    monkeypatch.setattr(answer_cache, "today_in_cambodia", lambda: date(2026, 12, 14))
    rag_service.answer_question(db, "When does the next semester start?", None)

    monkeypatch.setattr(answer_cache, "today_in_cambodia", lambda: date(2026, 12, 15))
    rag_service.answer_question(db, "When does the next semester start?", None)

    assert llm.calls == 2


def test_streaming_a_cached_answer_sends_the_same_text(db, monkeypatch) -> None:
    use_fakes(monkeypatch)
    rag_service.answer_question(db, "How much is tuition?", None)

    turn = rag_service.start_turn(db, "How much is tuition?", None)
    streamed = "".join(rag_service.stream_answer(turn)).strip()

    assert streamed == ANSWER
    assert rag_service.answer_sources(turn, streamed) == [TUITION_SOURCE]


def test_the_cache_keeps_only_the_most_recently_used_answers(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "answer_cache_size", 2)
    answer_cache.put("a", "A [1]", [])
    answer_cache.put("b", "B [1]", [])
    answer_cache.get("a")  # "a" is now the most recently used
    answer_cache.put("c", "C [1]", [])

    assert answer_cache.get("a") is not None
    assert answer_cache.get("b") is None
    assert answer_cache.get("c") is not None


def test_size_zero_turns_the_cache_off(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "answer_cache_size", 0)
    answer_cache.put("a", "A [1]", [])
    assert answer_cache.get("a") is None


def test_clear_empties_the_cache() -> None:
    answer_cache.put("a", "A [1]", [])
    answer_cache.clear()
    assert answer_cache.size() == 0
