"""Questions about faculties and majors read every current program page
instead of the 5 closest chunks (24 Dec 2026)."""

import pytest

from app.seed_sources import SEED_SOURCES
from app.services import rag_service, retriever
from app.services.programs import FACULTIES, FACULTY_TITLES, PROGRAMS, SITE, program_list, program_request

TECH = "https://www.aupp.edu.kh/faculty-of-digital-technologies/"
ALL = tuple(FACULTIES)


@pytest.mark.parametrize(
    ("question", "faculties", "bachelors", "masters"),
    [
        ("What majors does AUPP offer?", ALL, True, True),
        ("What programs does AUPP offer?", ALL, True, True),
        ("what major do you have", ALL, True, True),
        ("What can I study at AUPP?", ALL, True, True),
        ("What faculties does AUPP have?", ALL, True, True),
        ("What dual degree programs does AUPP offer?", ALL, True, True),
        ("What bachelor's degrees does AUPP offer?", ALL, True, False),
        ("List all master’s programs", ALL, False, True),
        ("Tell me about the Faculty of Digital Technologies", ("faculty-of-digital-technologies",), True, True),
        ("Faculty of digital technology", ("faculty-of-digital-technologies",), True, True),
        ("What majors are in the Faculty of Law?", ("faculty-of-law",), True, True),
        ("Which programs are in Business & Management?", ("faculty-of-business-and-management",), True, True),
        ("What can I study in the Faculty of Social Sciences?", ("faculty-of-social-sciences",), True, True),
    ],
)
def test_program_questions_are_recognised(question, faculties, bachelors, masters) -> None:
    request = program_request(question)
    assert request is not None
    assert (request.faculties, request.bachelors, request.masters) == (faculties, bachelors, masters)


@pytest.mark.parametrize(
    "question",
    [
        "How much is tuition for a master's program?",
        "What scholarships does AUPP offer?",
        "Which scholarships are for law majors?",
        "How do I apply to the Faculty of Law?",
        "Does AUPP have a bachelor's degree in cybersecurity?",
        "What is a dual degree program?",
        "What is a major?",
        "What about master's programs?",
        "How many credits is a bachelor's degree?",
        "What programs does the Royal University of Phnom Penh offer?",
        "Tell me about AUPP",
        "",
    ],
)
def test_other_questions_use_the_normal_search(question) -> None:
    assert program_request(question) is None


def _chunk(text, url, section="Page", title="Page", index=0, kind="webpage"):
    return text, {
        "source_title": title, "source_url": url, "section_title": section, "chunk_index": index, "document_type": kind,
    }


class FakeCollection:
    chunks = [
        _chunk("Bachelor list, part 2", TECH, "Faculty > Majors > Bachelor's Degree", index=3),
        _chunk("Bachelor list, part 1", TECH, "Faculty > Majors > Bachelor's Degree", index=2),
        _chunk("Master list", TECH, "Faculty > Majors > Master's Degree", index=4),
        _chunk("Introduction", TECH, "Faculty"),
        _chunk("Phone", TECH, "Faculty > Contact Us", index=5),
        _chunk("About data", TECH + "bachelor-of-science-in-data-analytics-dual-degree/"),
        _chunk("The FHSU degree awarded is IS", TECH + "bachelor-of-science-in-data-analytics-dual-degree/", index=1),
        _chunk("About AI", TECH + "bachelor-of-science-in-ai/"),
        _chunk("Learn AI", TECH + "bachelor-of-science-in-ai/", index=1),
        _chunk("About the master's", TECH + "master-of-science-in-computer-science-ai/"),
        _chunk("FHSU: Fort Hays State University offers the following degrees: CS", "/file", title="catalog 2026-2027", kind="pdf"),
        _chunk("Fort Hays State University offers the following degrees: old", "/other", title="Handbook", kind="pdf"),
    ]

    def count(self) -> int:
        return len(self.chunks)

    def get(self, where, include, where_document=None):
        if "$and" in where:  # the text around a normal search's chunks
            return {"documents": [], "metadatas": []}
        (key, value), = where.items()
        found = [chunk for chunk in self.chunks if chunk[1][key] == value]
        if where_document:
            found = [chunk for chunk in found if where_document["$contains"] in chunk[0]]
        return {"documents": [text for text, _ in found], "metadatas": [metadata for _, metadata in found]}

    def query(self, **kwargs):
        return {"documents": [["Searched"]], "metadatas": [[self.chunks[0][1]]], "distances": [[0.2]]}


@pytest.fixture
def embedded(monkeypatch) -> list[str]:
    questions: list[str] = []
    monkeypatch.setattr(retriever, "get_collection", FakeCollection)
    monkeypatch.setattr(retriever, "embed_question", lambda question: questions.append(question) or (0.0,))
    return questions


def test_intro_and_key_facts_of_each_program_without_an_embedding(embedded) -> None:
    texts = [chunk.text for chunk in retriever.retrieve("What bachelor's majors are in Digital Technologies?")]
    assert texts == [
        "Introduction",
        "About AI",
        "The FHSU degree awarded is IS",
        "FHSU: Fort Hays State University offers the following degrees: CS",
    ]
    assert embedded == []


def test_normal_search_if_the_pages_are_not_indexed(embedded) -> None:
    chunks = retriever.retrieve("What majors are in the Faculty of Law?")
    assert chunks[0].text == "Searched"
    assert len(embedded) == 1


def _list(question: str) -> str:
    request = program_request(question)
    sources = [chunk.source for chunk in retriever.retrieve(question)]
    return program_list(request, sources)


def test_list_has_checked_formats_and_the_right_citations(embedded) -> None:
    # [1] introduction, [2] AI, [3] Data Analytics, [4] the catalog, cited where only it says single or dual.
    assert _list("What bachelor's majors are in Digital Technologies?").splitlines() == [
        "### Faculty of Digital Technologies",
        "",
        "**Bachelor's degrees**",
        "",
        "- Bachelor of Science in Artificial Intelligence (single degree) [2, 4]",
        "- Bachelor of Science in Data Analytics (dual degree with Fort Hays State University) [3]",
    ]


def test_dual_question_lists_only_dual_degrees(embedded) -> None:
    text = _list("What dual degree programs are in Digital Technologies?")
    assert "Data Analytics" in text
    assert "Artificial Intelligence" not in text


def test_every_program_page_is_in_the_table_and_the_other_way_round() -> None:
    """Add, rename or remove a program page: update PROGRAMS too. Pages below a
    program's page (its single and dual versions) belong to that program."""
    assert set(PROGRAMS) == set(FACULTIES) == set(FACULTY_TITLES)
    indexed = {source.url for source in SEED_SOURCES}
    listed = {f"{SITE}{faculty}/{program.page}" for faculty, programs in PROGRAMS.items() for program in programs}
    assert listed <= indexed
    for faculty in PROGRAMS:
        for url in indexed:
            if url.startswith(f"{SITE}{faculty}/") and url != f"{SITE}{faculty}/":
                assert any(url.startswith(page) or page.startswith(url) for page in listed), f"not in PROGRAMS: {url}"


def _turn(question: str) -> rag_service.PreparedTurn:
    return rag_service._program_turn(None, retriever.retrieve(question), program_request(question), question)


def test_one_faculty_gets_an_llm_introduction_then_the_list(embedded, monkeypatch) -> None:
    prompts = []

    class FakeLLM:
        def stream(self, prompt):
            prompts.append(prompt)
            yield "The faculty focuses on AI [1]."

    monkeypatch.setattr(rag_service, "get_llm", FakeLLM)
    answer = "".join(rag_service.stream_answer(_turn("What majors are in Digital Technologies?")))
    assert answer.startswith("The faculty focuses on AI [1].\n\n### Faculty of Digital Technologies")
    assert "Data Analytics (dual degree with Fort Hays State University) [3]" in answer
    assert answer.endswith("for any of these?")
    # The LLM sees only the introduction, and a question it can answer from it.
    assert "Introduction" in prompts[0][0].content
    assert "About AI" not in prompts[0][0].content
    assert prompts[0][-1].content == "What does the Faculty of Digital Technologies at AUPP focus on?"


def test_several_faculties_need_no_llm(embedded) -> None:
    turn = _turn("What dual bachelor's degrees does AUPP offer?")
    answer = "".join(rag_service.stream_answer(turn))
    assert turn.prompt is None
    assert answer.startswith("AUPP offers these bachelor's dual degree programs, by faculty:\n\n### Faculty")
    assert not rag_service.was_refused(turn, answer)
    assert rag_service.answer_sources(turn, answer) == turn.sources
