"""The text around the top-k chunks is added, so answers are complete (24 Dec 2026)."""

import pytest

from app.services import retriever

PAGE, LONG, CONTACT = "https://a/page", "https://a/long", retriever._page_url("Contact Us")


def _row(url, index, kind="webpage"):
    return f"{url} {index}", {"source_title": "T", "source_url": url, "chunk_index": index, "document_type": kind}


class FakeCollection:
    rows = (
        [_row(PAGE, i) for i in range(4)]
        + [_row(LONG, i) for i in range(50)]
        + [_row("/pdf", i, "pdf") for i in range(50)]
        + [_row("https://faq", i, "faq") for i in range(3)]
        + [_row(CONTACT, 0)]
    )
    hits: list = []

    def count(self):
        return len(self.rows)

    def get(self, where, include):
        parts = where["$and"] if "$and" in where else [where]
        found = self.rows
        for part in parts:
            ((key, value),) = part.items()
            found = [r for r in found if (r[1][key] in value["$in"] if isinstance(value, dict) else r[1][key] == value)]
        return {"documents": [r[0] for r in found], "metadatas": [r[1] for r in found]}

    def query(self, **kwargs):
        return {
            "documents": [[r[0] for r in self.hits]],
            "metadatas": [[r[1] for r in self.hits]],
            "distances": [[0.2 + i / 100 for i in range(len(self.hits))]],
        }


@pytest.fixture
def search(monkeypatch):
    embedded = []
    monkeypatch.setattr(retriever, "get_collection", FakeCollection)
    monkeypatch.setattr(retriever, "embed_question", lambda q: embedded.append(q) or (0.0,))

    def run(question, *hits):
        monkeypatch.setattr(FakeCollection, "hits", list(hits))
        return [chunk.text for chunk in retriever.retrieve(question)]

    run.embedded = embedded
    return run


def test_short_page_is_added_whole_after_the_top_k(search):
    assert search("fees?", _row(PAGE, 2)) == [f"{PAGE} {i}" for i in (2, 0, 1, 3)]


def test_long_pages_and_pdfs_get_only_their_neighbours(search):
    texts = search("rules?", _row(LONG, 10), _row("/pdf", 7, "pdf"))
    assert texts == [f"{LONG} 10", "/pdf 7", f"{LONG} 9", f"{LONG} 11", "/pdf 6", "/pdf 8"]


def test_faq_rows_are_complete_on_their_own(search):
    assert search("id?", _row("https://faq", 1, "faq")) == ["https://faq 1"]


def test_location_questions_get_the_contact_page(search):
    assert f"{CONTACT} 0" in search("Where is AUPP located?", _row(PAGE, 0))
    assert f"{CONTACT} 0" not in search("Where can I pay?", _row(PAGE, 0))


def test_bachelor_document_questions_get_the_criteria_page():
    pattern = next(p for p, url in retriever.TOPIC_PAGES if url.endswith("/admission-criteria/"))
    found = lambda q: bool(retriever.re.search(pattern, q, retriever.re.IGNORECASE))
    assert found("What documents do I need to apply for a bachelor's degree?")
    assert found("What are the admission requirements?")
    assert not found("What are the MBA admission requirements?")
    assert not found("What documents does the scholarship application need?")


def test_short_names_are_written_out_for_the_search(search):
    search("what is the ept?", _row(PAGE, 0))
    assert search.embedded == ["what is the English Placement Test (EPT)?"]


def test_overruled_passages_are_left_out(search, monkeypatch):
    monkeypatch.setattr(retriever, "OVERRULED", ("/pdf 7", "/pdf 6"))
    texts = search("discount?", _row("/pdf", 7, "pdf"), _row(PAGE, 0), _row("/pdf", 5, "pdf"))
    assert "/pdf 7" not in texts and "/pdf 6" not in texts
    assert {"/pdf 5", "/pdf 4", f"{PAGE} 0"} <= set(texts)


def test_added_text_is_limited(search):
    hits = [_row("/pdf", i * 3 + 1, "pdf") for i in range(16)]
    assert len(search("x", *hits)) == 16 + retriever.MAX_ADDED_CHUNKS
