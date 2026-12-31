"""Section titles from web pages: the page title, then the headings below <h1>."""

from app.services.scraper import parse_html

CONTACT_PAGE = """
<html><head><title>Contact Us | AUPP - American University of Phnom Penh</title></head>
<body><main>
  <h1>Sending a message and we'll get back to you soon.</h1>
  <h4>Campus Location</h4>
  <p>#278H, Street 201R, Kroalkor Village, Sangkat Kilometer 6, Khan Russey Keo, Phnom Penh</p>
  <h4>Front Desk</h4>
  <p>info@aupp.edu.kh</p>
</main></body></html>
"""


def test_section_titles_use_the_page_title_not_the_h1() -> None:
    sections = parse_html(CONTACT_PAGE, "https://www.aupp.edu.kh/contact/")
    assert [section.title for section in sections] == ["Contact Us > Campus Location", "Contact Us > Front Desk"]
    assert "Kilometer 6" in sections[0].text


def test_text_under_the_h1_alone_is_titled_with_the_page_title() -> None:
    html = "<html><head><title>FAQs | AUPP</title></head><body><main><h1>Frequently Asked Questions</h1><p>Answers.</p></main></body></html>"
    sections = parse_html(html, "https://www.aupp.edu.kh/faq/")
    assert [(section.title, section.text) for section in sections] == [("FAQs", "Answers.")]
