from app.config import get_settings
from app.services.chunker import Section, chunk_sections

SENTENCE = "AUPP offers merit scholarships to students with strong academic results. "


def test_short_section_is_one_chunk_prefixed_with_its_title() -> None:
    chunks = chunk_sections([Section(title="Scholarships > Merit", text="Up to 50% off tuition.")])
    assert len(chunks) == 1
    assert chunks[0].text == "Scholarships > Merit\n\nUp to 50% off tuition."
    assert chunks[0].section_title == "Scholarships > Merit"
    assert chunks[0].page_number is None


def test_long_section_is_split_with_overlap_and_size_limit() -> None:
    settings = get_settings()
    title = "Scholarships"
    chunks = chunk_sections([Section(title=title, text=SENTENCE * 40, page_number=3)])

    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.text.startswith(f"{title}\n\n")
        assert len(chunk.text) - len(title) - 2 <= settings.chunk_size
        assert chunk.page_number == 3
    # Neighbouring chunks share some text, so a sentence cut at a boundary is still found.
    first_body = chunks[0].text.removeprefix(f"{title}\n\n")
    second_body = chunks[1].text.removeprefix(f"{title}\n\n")
    assert first_body[-50:].strip() in second_body


def test_chunk_indexes_run_across_sections() -> None:
    chunks = chunk_sections([Section("A", SENTENCE * 20), Section("B", "Short.")])
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert chunks[-1].section_title == "B"


def test_table_rows_are_not_cut_in_half() -> None:
    rows = [f"Fall 2026 | Event number {i} | 1{i % 10} December" for i in range(60)]
    chunks = chunk_sections([Section("Academic Calendar", "\n".join(rows))])
    for chunk in chunks:
        for line in chunk.text.split("\n")[2:]:
            assert line in rows
