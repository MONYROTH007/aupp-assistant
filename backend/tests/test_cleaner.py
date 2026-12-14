from app.services.cleaner import (
    clean_line,
    drop_consecutive_duplicates,
    drop_skipped_paragraphs,
    find_repeated_lines,
    is_calendar_grid,
    is_page_number,
    join_broken_lines,
    table_to_lines,
)


def test_clean_line_fixes_ligatures_and_spaces() -> None:
    # "ﬁ" is one ligature character that PDFs often contain.
    assert clean_line("  Financial   aid ﬁnder \t") == "Financial aid finder"


def test_page_numbers_are_recognised() -> None:
    for line in ["7", "Page 7", "7 / 20", "Page 7 of 20"]:
        assert is_page_number(line), line
    assert not is_page_number("2027 Academic Calendar")


def test_calendar_grid_rows_are_recognised() -> None:
    assert is_calendar_grid("SUN MON TUE WED THU FRI SAT")
    assert is_calendar_grid("1 2 3 4 5 6 7")
    assert not is_calendar_grid("Classes begin on 11 January")


def test_broken_sentences_are_joined() -> None:
    lines = ["Applicants must submit their", "transcripts by the deadline.", "Next paragraph."]
    assert join_broken_lines(lines) == [
        "Applicants must submit their transcripts by the deadline.",
        "Next paragraph.",
    ]


def test_hyphenated_word_breaks_are_rejoined() -> None:
    assert join_broken_lines(["More infor-", "mation is online."]) == ["More information is online."]


def test_table_rows_and_list_items_are_never_joined() -> None:
    lines = ["Tuition per credit", "fall | $500 | -", "- first item", "- second item"]
    assert join_broken_lines(lines) == lines


def test_table_rows_become_one_line_each() -> None:
    rows = [["Semester", "Start", None], [None, None, None], ["Spring 2027", " 11  January ", "Monday"]]
    assert table_to_lines(rows) == ["Semester | Start | -", "Spring 2027 | 11 January | Monday"]


def test_repeated_headers_are_found_only_with_enough_pages() -> None:
    pages = [["AUPP Handbook", "Intro"], ["AUPP Handbook", "Rules"], ["AUPP Handbook", "Fees"]]
    assert find_repeated_lines(pages) == {"AUPP Handbook"}
    assert find_repeated_lines(pages[:2]) == set()  # two pages: too few to be sure


def test_consecutive_duplicates_are_dropped() -> None:
    assert drop_consecutive_duplicates(["a", "a", "b", "a"]) == ["a", "b", "a"]


def test_skipped_paragraphs_are_dropped() -> None:
    lines = ["AUPP offers the Bachelor of Arts degree in Architecture.", "AUPP uses the unit system."]
    assert drop_skipped_paragraphs(lines, ("AUPP offers the Bachelor",)) == ["AUPP uses the unit system."]
    assert drop_skipped_paragraphs(lines, ()) == lines
