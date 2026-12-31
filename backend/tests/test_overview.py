"""Overview questions ("Tell me about AUPP"): fixed topic searches, 2 chunks
per topic, the grounded prompt with a summarise-each-topic instruction, and a
closing line added by the server."""

from contextlib import nullcontext

import pytest

from app.routers import chat
from app.schemas import ChatRequest, Source
from app.services import overview, rag_service
from app.services.intents import SUGGESTED_QUESTIONS, is_overview_request
from app.services.retriever import RetrievedChunk

ALL_SEARCHES = [search for topic in overview.OVERVIEW_TOPICS for search in topic.searches]


@pytest.mark.parametrize(
    "message",
    [
        "Tell me about AUPP",
        "tell me everything about AUPP",
        "What is AUPP?",
        "overview",
        "Give me an overview of AUPP",
        "everything about aupp",
        "AUPP",
        "Can you tell me about the university?",
        "Hi, tell me about AUPP please",
        "What do you know about AUPP?",
    ],
)
def test_overview_questions_are_recognised(message):
    assert is_overview_request(message)


@pytest.mark.parametrize(
    "message",
    [
        "Tell me about AUPP scholarships",
        "What is AUPP tuition?",
        "Tell me about the library",
        "What is the AUPP address?",
        "overview of the MBA program",
        "Where is AUPP?",
        "Who are you?",
        "",
    ],
)
def test_specific_questions_are_not_overviews(message):
    assert not is_overview_request(message)


def chunk_for(search: str, rank: int, distance: float = 0.2) -> RetrievedChunk:
    return RetrievedChunk(
        text=f"Text {rank} for {search}",
        distance=distance + rank * 0.01,
        source=Source(title=f"Page {rank} for {search}", url=f"https://example.com/{search}/{rank}"),
    )


class FakeRetrieval:
    """Five chunks per search; remembers what was searched."""

    def __init__(self, distance: float = 0.2, far_searches: tuple[str, ...] = ()):
        self.searches: list[str] = []
        self.distance = distance
        self.far_searches = far_searches

    def __call__(self, search: str) -> list[RetrievedChunk]:
        self.searches.append(search)
        distance = 0.9 if search in self.far_searches else self.distance
        return [chunk_for(search, rank, distance) for rank in range(5)]


def test_two_chunks_per_topic(monkeypatch):
    monkeypatch.setattr(overview, "retrieve", FakeRetrieval())
    topics = overview.overview_chunks()

    assert [topic.heading for topic in topics] == [topic.heading for topic in overview.OVERVIEW_TOPICS]
    for topic, spec in zip(topics, overview.OVERVIEW_TOPICS):
        assert len(topic.chunks) == 2
        # One search: its top 2. Two searches: the top chunk of each.
        expected = [chunk_for(spec.searches[0], 0), chunk_for(spec.searches[0], 1)]
        if len(spec.searches) == 2:
            expected = [chunk_for(spec.searches[0], 0), chunk_for(spec.searches[1], 0)]
        assert [chunk.source.url for chunk in topic.chunks] == [chunk.source.url for chunk in expected]


def test_far_topics_are_left_out(monkeypatch):
    # Every tuition search is too far: no "Tuition" heading for the model to fill in.
    tuition = next(topic for topic in overview.OVERVIEW_TOPICS if topic.heading == "Tuition")
    monkeypatch.setattr(overview, "retrieve", FakeRetrieval(far_searches=tuition.searches))

    headings = [topic.heading for topic in overview.overview_chunks()]

    assert "Tuition" not in headings
    assert len(headings) == len(overview.OVERVIEW_TOPICS) - 1


def test_a_chunk_is_not_repeated_across_topics(monkeypatch):
    same = chunk_for("same", 0)
    monkeypatch.setattr(overview, "retrieve", lambda search: [same])
    topics = overview.overview_chunks()
    assert len(topics) == 1 and topics[0].chunks == [same]


class FakeLLM:
    def __init__(self, answer: str = "### Admissions\nApply online [1].") -> None:
        self.answer = answer
        self.prompts = []

    def generate(self, prompt) -> str:
        self.prompts.append(prompt)
        return self.answer

    def stream(self, prompt):
        self.prompts.append(prompt)
        yield from self.answer.split(" ")


@pytest.fixture
def fakes(monkeypatch):
    retrieval = FakeRetrieval()
    llm = FakeLLM()
    monkeypatch.setattr(overview, "retrieve", retrieval)

    def question_search(question):
        raise AssertionError("the overview question itself should not be searched (embedded)")

    monkeypatch.setattr(rag_service, "retrieve", question_search)
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)
    return retrieval, llm


def test_overview_answer(db, fakes):
    retrieval, llm = fakes
    response = rag_service.answer_question(db, "Tell me about AUPP", None)

    assert retrieval.searches == ALL_SEARCHES  # the topic searches, not the question
    system = llm.prompts[0][0].content
    assert overview.OVERVIEW_INSTRUCTION in system
    assert "Topic: Admissions" in system and "Topic: Campus and contact" in system
    assert "[10] Source:" in system  # 5 topics x 2 chunks, numbered across topics
    assert len(response.sources) == 10

    assert response.answer.endswith(f"\n\n{overview.OVERVIEW_CLOSING}")
    assert not response.was_refusal
    assert len(response.suggestions) == 3
    assert set(response.suggestions) <= set(SUGGESTED_QUESTIONS)


def test_overview_wordings_share_one_cached_answer(db, fakes):
    _, llm = fakes
    first = rag_service.answer_question(db, "Tell me about AUPP", None)
    second = rag_service.answer_question(db, "Give me an overview of AUPP", None)

    assert second.answer == first.answer
    assert second.answer.count(overview.OVERVIEW_CLOSING) == 1  # not added twice
    assert len(llm.prompts) == 1


def test_overview_with_nothing_close_is_the_helpful_refusal(db, monkeypatch):
    monkeypatch.setattr(overview, "retrieve", FakeRetrieval(distance=0.9))
    monkeypatch.setattr(rag_service, "get_llm", lambda: FakeLLM("should not be used"))

    response = rag_service.answer_question(db, "Tell me about AUPP", None)

    assert response.was_refusal
    assert response.answer == rag_service.HELPFUL_REFUSAL_TEXT


def test_stream_adds_the_closing_line(db, monkeypatch, fakes):
    monkeypatch.setattr(chat, "SessionLocal", lambda: nullcontext(db))
    events = list(chat._answer_events(ChatRequest(message="overview")))

    tokens = [event for event in events if event.startswith("event: token")]
    assert overview.OVERVIEW_CLOSING in tokens[-1]
    names = [event.split("\n", 1)[0].removeprefix("event: ") for event in events]
    assert names[-3:] == ["sources", "suggestions", "done"]
