"""Reading FAQ lists exported from the AUPP Student Portal (services/faq_processor.py)."""

import pytest

from app.config import Settings
from app.services import faq_processor as faq
from app.services.faq_processor import PORTAL_GUIDE, FaqError

# ---------- Columns ----------


def test_columns_are_found_by_name_in_any_order_and_case():
    text = "TOPICS,answer,Item Type,QUESTION\nIT,Email itsupport@aupp.edu.kh,Item,How do I contact IT support?\n"
    [entry] = faq.parse_faq(text).entries
    assert entry.question == "How do I contact IT support?"
    assert entry.answer == "Email itsupport@aupp.edu.kh"
    assert entry.topic == "IT"


def test_topic_column_is_optional():
    [entry] = faq.parse_faq("Question,Answer\nWhere is the library?,Building A\n").entries
    assert entry.topic == ""


def test_missing_answer_column_names_the_columns_found():
    with pytest.raises(FaqError, match='Columns found: "Question", "Reply"'):
        faq.parse_faq("Question,Reply\nQ,A\n")


def test_byte_order_mark_and_utf8_text():
    csv_bytes = "﻿Question,Answer\nWhat is the តម្លៃ?,$3\n".encode()
    [entry] = faq.read_faq(csv_bytes).entries
    assert entry.question == "What is the តម្លៃ?"


@pytest.mark.parametrize(
    ("csv_bytes", "message"),
    [
        ("Question,Answer\n".encode("utf-16"), faq.NOT_UTF8),
        (b"  \n", faq.EMPTY_FILE),
        (b"Question,Answer\n,\n , \n", faq.NO_ROWS),
    ],
)
def test_unusable_files(csv_bytes, message):
    with pytest.raises(FaqError) as error:
        faq.read_faq(csv_bytes)
    assert str(error.value) == message


# ---------- Rows ----------


def test_rows_with_an_empty_question_or_answer_are_skipped_and_counted():
    text = (
        "Question,Answer,Topics\n"
        "Where is the library?,Building A,Campus\n"
        ",An answer without a question,Campus\n"
        "A question without an answer?,  ,Campus\n"
        "\n"  # a blank line isn't a row, so it isn't counted
        "When can I add or drop courses?,In the first week.,\n"
    )
    result = faq.parse_faq(text)
    assert [entry.question for entry in result.entries] == ["Where is the library?", "When can I add or drop courses?"]
    assert result.skipped == 2


def test_quoted_answers_keep_their_line_breaks():
    text = 'Question,Answer\nHow do I register?,"Steps:\n1. Log in\n\n\n\n2. Choose courses"\n'
    [entry] = faq.parse_faq(text).entries
    assert entry.answer == "Steps:\n1. Log in\n\n2. Choose courses"


def test_several_topics():
    [entry] = faq.parse_faq("Question,Answer,Topics\nQ?,A,Registration;#Fees\n").entries
    assert entry.topic == "Registration, Fees"


@pytest.mark.parametrize(
    ("raw", "topic"),
    [
        ('["Rean"]', "Rean"),  # how the Student Portal export writes it
        ('["Microsoft 365", "Rean"]', "Microsoft 365, Rean"),
        ("[]", ""),
        ("[not json", "[not json"),  # not a list after all: kept as written
    ],
)
def test_topics_exported_as_a_json_list(raw, topic):
    assert faq.clean_topic(raw) == topic


def test_json_topic_in_the_section_title():
    text = 'Question,Answer,Topics\nHow to add course in Rean,Use Rean.,"[""Rean""]"\n'
    [chunk] = faq.faq_chunks(faq.parse_faq(text).entries, "AUPP Student Portal FAQ")
    assert chunk.section_title == "AUPP Student Portal FAQ > Rean > How to add course in Rean"


# ---------- Cleaning ----------


def test_html_is_turned_into_text():
    html = (
        '<div class="ExternalClass1"><p>Bring&nbsp;your <b>passport</b> &amp; photo.</p>'
        "<ul><li>Fill in the form</li><li>Pay the fee</li></ul></div>"
    )
    assert faq.clean_answer(html) == "Bring your passport & photo.\n\n- Fill in the form\n\n- Pay the fee"


def test_zero_width_characters_and_extra_spaces_are_dropped():
    assert faq.clean_answer("Go to​ the  Registrar‍'s   office.﻿") == "Go to the Registrar's office."
    assert faq.clean_text("  How do I​ pay?\n ") == "How do I pay?"


def test_public_links_keep_their_address():
    html = '<p>See the <a href="https://www.aupp.edu.kh/tuition/">tuition page</a>.</p>'
    assert faq.clean_answer(html) == "See the tuition page (https://www.aupp.edu.kh/tuition/)."


def test_office_emails_are_kept():
    html = 'Email <a href="mailto:studentsupport@aupp.edu.kh">studentsupport@aupp.edu.kh</a>.'
    assert faq.clean_answer(html) == "Email studentsupport@aupp.edu.kh."


@pytest.mark.parametrize(
    "answer",
    [
        "Click the link to view - How to Register for Courses.pdf",
        "click here to view: Add-Drop Guide.docx",
        "Click on the link below to download - ID Card Form.pdf",
        '<a href="https://aupp.sharepoint.com/sites/Student_Portal/Shared%20Documents/Guide.pdf">'
        "Click the link to view - Guide.pdf</a>",
    ],
)
def test_portal_file_links_become_a_note(answer):
    assert faq.clean_answer(f"Follow the steps. {answer}") == f"Follow the steps. {PORTAL_GUIDE}"


# Answers as the real Student Portal export writes them (17 Dec 2026): portal
# files and pages are relative links, after many different lead-in phrases.
REAL_PORTAL_FILE = '<a href="/%3ab%3a/s/Student_Portal/IQAIW1sstsqBT4dXSImLCMOHAYZfODkr1NItoJcZxPxcb5E?e=Podkbg">'


@pytest.mark.parametrize(
    "lead_in",
    [
        "Click the link -&#160;",
        "Click Here -&#160;",
        "Kindly click the link to view -&#160;",
        "Kindly click here to view -&#160;",
        "Click the link to view the file -&#160;",
        "Click the link to follow the instructions -&#160;",
        "Please follow the instructions&#160; -&#160;",
        "Please click this link for instruction -&#160;",
    ],
)
def test_real_portal_file_links_become_the_note(lead_in):
    html = f"<div><span>{lead_in}</span>{REAL_PORTAL_FILE}<span>How to Add course in Rean.pdf</span></a></div>"
    assert faq.clean_answer(html) == PORTAL_GUIDE


def test_real_portal_page_links_keep_their_words():
    html = (
        "Click the link to view the tutorial&#58; "
        '<a href="/sites/Student_Portal/SitePages/Parking-System-Tutorial.aspx#how-to-pay-parking-fee" '
        'title="Pay Parking Fee">Pay Parking Fee</a><br>'
    )
    assert faq.clean_answer(html) == f"Pay Parking Fee {PORTAL_GUIDE}"


def test_text_before_a_portal_link_is_kept():
    html = (
        "Student are mandated to register their vehicles.<br><br>Visit this link to register your vehicle "
        '<a href="/sites/Student_Portal/SitePages/Fees-%26-Procedures.aspx">Parking Registration</a><br>'
    )
    assert faq.clean_answer(html) == (
        "Student are mandated to register their vehicles.\n\n"
        f"Visit this link to register your vehicle Parking Registration {PORTAL_GUIDE}"
    )


def test_an_empty_repeated_portal_link_adds_no_second_note():
    html = f"Kindly click the link to view -&#160;{REAL_PORTAL_FILE}Guide.pdf</a>{REAL_PORTAL_FILE}</a>"
    assert faq.clean_answer(html) == PORTAL_GUIDE


def test_public_links_after_a_lead_in_are_left_as_they_are():
    html = 'Click the link and follow the instructions - <a href="https://support.respondus.com/x">https://support.respondus.com/x</a>'
    assert faq.clean_answer(html) == "Click the link and follow the instructions - https://support.respondus.com/x"


@pytest.mark.parametrize(
    ("href", "portal"),
    [
        ("/%3ab%3a/s/Student_Portal/IQB?e=1", True),
        ("/sites/Student_Portal/SitePages/Page.aspx", True),
        ("https://aupp.sharepoint.com/sites/Student_Portal/x.pdf", True),
        ("https://www.aupp.edu.kh/", False),
        ("https&#58;//t.me/AUPP_Student_IT_Bot".replace("&#58;", ":"), False),
        ("mailto:studentsupport@aupp.edu.kh", False),
        ("#top", False),
        ("", False),
    ],
)
def test_is_portal_link(href, portal):
    assert faq.is_portal_link(href) is portal


def test_portal_links_with_other_text_get_the_note_once():
    html = '<a href="https://aupp.sharepoint.com/sites/Student_Portal/Guide.pdf">registration guide</a>'
    assert faq.clean_answer(f"Read the {html}.") == f"Read the registration guide {PORTAL_GUIDE}."
    bare = "Read https://aupp.sharepoint.com/sites/Student_Portal/Guide.pdf now."
    assert faq.clean_answer(bare) == f"Read {PORTAL_GUIDE} now."


# ---------- Personal details ----------


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Please contact Mr. Bora in Room 101.", 'names a person ("Mr. Bora")'),
        ("Ms Sophea at the front desk can help.", 'names a person ("Ms Sophea")'),
        ("Ask Dr. Chan, the dean.", 'names a person ("Dr. Chan")'),
        ("Call 097 1234 567.", 'gives a mobile phone number ("097 1234 567")'),
        ("Telegram +855 12 345 678.", 'gives a mobile phone number ("+855 12 345 678")'),
    ],
)
def test_personal_details_are_found(text, reason):
    assert faq.personal_details(text) == ([reason], [])


@pytest.mark.parametrize(
    "text",
    [
        "Email studentsupport@aupp.edu.kh or registrar@aupp.edu.kh.",
        "Call the office on (+855) 23 990 023 or 023 990 023.",  # a Phnom Penh office line
        "The 2026-2027 calendar starts on 01-08-2026; the fee is $1,500.",
        "Join on MS Teams from Room 0101; Mr. and Mrs. are both welcome.",  # no name after a title
    ],
)
def test_office_details_are_allowed(text):
    assert faq.personal_details(text) == ([], [])


def test_named_people_reject_the_whole_file_and_list_the_rows():
    csv_bytes = (
        b"Question,Answer\n"
        b"Who signs my form?,Mr. Bora signs it.\n"
        b"How do I reset my password?,Email itsupport@aupp.edu.kh\n"
        b"Who is my advisor?,\"Ask Ms. Dara, or call 012 345 678.\"\n"
    )
    with pytest.raises(FaqError) as error:
        faq.read_faq(csv_bytes, approved_names=[])
    message = str(error.value)
    assert message.startswith("Not imported: 2 rows name a person or give a personal phone number.")
    assert '- Row 2, "Who signs my form?": names a person ("Mr. Bora")' in message
    assert '- Row 4, "Who is my advisor?": names a person ("Ms. Dara")' in message
    assert '- Row 4, "Who is my advisor?": gives a mobile phone number ("012 345 678")' in message
    assert "Row 3" not in message


# ---------- Approved names (FAQ_APPROVED_NAMES) ----------


def test_approved_names_are_allowed_in_any_spelling_of_the_title():
    reasons, approved = faq.personal_details(
        "Contact Mr Bora, or MR. BORA's colleague Ms. Dara.", approved_names=["Mr. Bora"]
    )
    assert approved == ["Mr Bora"]  # "MR. BORA" isn't a name match: the name must be capitalised as a name
    assert reasons == ['names a person ("Ms. Dara")']


def test_approval_is_for_the_title_and_name_together():
    reasons, approved = faq.personal_details("Ask Mrs. Bora.", approved_names=["Mr. Bora"])
    assert reasons == ['names a person ("Mrs. Bora")']
    assert approved == []


def test_approved_names_let_the_file_through_and_are_reported():
    csv_bytes = b"Question,Answer\nHow do I register my vehicle?,See Mr. Bora at the security desk.\n"
    with pytest.raises(FaqError, match="FAQ_APPROVED_NAMES"):
        faq.read_faq(csv_bytes, approved_names=[])

    result = faq.read_faq(csv_bytes, approved_names=["mr bora", "Ms. Dara"])

    assert result.entries[0].answer == "See Mr. Bora at the security desk."  # unchanged
    assert result.approved_names == ["Mr. Bora"]


def test_approved_names_come_from_the_setting_by_default(monkeypatch):
    monkeypatch.setattr(faq, "get_settings", lambda: Settings(faq_approved_names=" Mr. Bora ,, Ms. Dara "))
    result = faq.read_faq(b"Question,Answer\nWho?,Mr. Bora and Ms. Dara.\n")
    assert result.approved_names == ["Mr. Bora", "Ms. Dara"]


def test_phone_numbers_are_never_approved():
    reasons, _ = faq.personal_details("Mr. Bora: 097 1234 567", approved_names=["Mr. Bora"])
    assert reasons == ['gives a mobile phone number ("097 1234 567")']


def test_names_in_the_topic_are_checked_too():
    with pytest.raises(FaqError, match='Row 2, "Who\\?": names a person \\("Mr. Bora"\\)'):
        faq.read_faq(b"Question,Answer,Topics\nWho?,The Security Office.,Mr. Bora\n", approved_names=[])


def test_long_problem_lists_are_shortened():
    rows = "".join(f"Question {n}?,Ask Mr. Bora.\n" for n in range(20)).encode()
    with pytest.raises(FaqError) as error:
        faq.read_faq(b"Question,Answer\n" + rows, approved_names=[])
    assert str(error.value).endswith("- … and 5 more")


# ---------- Chunks ----------


def test_one_chunk_per_row_never_split():
    long_answer = "This answer is long. " * 100  # far over the 800-character chunk size
    entries = [
        faq.FaqEntry(question="How many courses can I take?", answer="Five.", topic="Registration"),
        faq.FaqEntry(question="Is there a long answer?", answer=long_answer.strip(), topic=""),
    ]
    chunks = faq.faq_chunks(entries, "AUPP Student Portal FAQ")

    assert len(chunks) == 2
    assert chunks[0].text == "Q: How many courses can I take?\nA: Five."
    assert chunks[0].section_title == "AUPP Student Portal FAQ > Registration > How many courses can I take?"
    assert chunks[1].section_title == "AUPP Student Portal FAQ > Is there a long answer?"  # no topic
    assert chunks[1].text.endswith("This answer is long.")
    assert [chunk.chunk_index for chunk in chunks] == [0, 1]
    assert all(chunk.page_number is None for chunk in chunks)


# ---------- Source link ----------


def test_portal_lists_are_portal_links():
    for url in faq.PORTAL_LISTS.values():
        assert faq.check_portal_url(url) == url


def test_source_cards_learn_the_document_type():
    from app.services.retriever import _to_source

    source = _to_source(
        {"source_title": "AUPP Student Portal FAQ", "source_url": faq.PORTAL_LISTS["FAQs"], "document_type": "faq"}
    )
    assert source.document_type == "faq"
    old = _to_source({"source_title": "Tuition", "source_url": "https://www.aupp.edu.kh/"})
    assert old.document_type is None
