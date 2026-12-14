"""Download AUPP pages and keep only their main content, split into sections.

The AUPP site is built with WordPress + Elementor. The page body sits in
`[data-elementor-type="wp-page"]`; the site header, menus and footer are
outside it, so selecting that element drops most boilerplate at once.
"""

from dataclasses import dataclass
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

from app.config import get_settings
from app.services import cleaner
from app.services.chunker import Section

MAIN_CONTENT_SELECTORS = ['[data-elementor-type="wp-page"]', "main", "article", "body"]

# Tags that never hold page content.
REMOVE_TAGS = [
    "script", "style", "noscript", "template", "svg", "iframe", "form",
    "nav", "header", "footer", "button", "img", "picture", "video", "audio",
]

# Elementor widgets that are decoration, or feeds that change every week.
# Counters are removed because their HTML holds the animation's start value,
# not the real number.
REMOVE_SELECTORS = [
    ".elementor-widget-image",
    ".elementor-widget-image-carousel",
    ".elementor-widget-social-icons",
    ".elementor-widget-search-form",
    ".elementor-widget-nav-menu",
    ".elementor-widget-counter",
    ".elementor-widget-video",
    ".elementor-widget-loop-grid",
    ".elementor-widget-jet-instagram-gallery",
    ".elementor-widget-sbi-widget",  # Instagram feed
]

CLOUDFLARE_EMAIL_PATH = "/cdn-cgi/l/email-protection"

HEADING_LEVELS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
# Accordion / toggle titles (e.g. FAQ questions) act as the lowest heading level.
ACCORDION_TITLE_CLASSES = {"e-n-accordion-item-title-text", "elementor-tab-title", "elementor-toggle-title"}
ACCORDION_LEVEL = 7

TEXT_TAGS = {"p", "li", "dt", "dd", "blockquote", "figcaption", "pre", "address"}
BLOCK_TAGS = [
    "div", "section", "article", "aside", "main", "details", "summary", "figure",
    "ul", "ol", "dl", "table", "p", "li", "dt", "dd", "blockquote", "pre",
    *HEADING_LEVELS,
]


class FetchError(Exception):
    """A source could not be downloaded. The message is shown to the admin."""


@dataclass
class _Heading:
    level: int
    text: str


@dataclass
class _Text:
    text: str


def fetch_url(url: str) -> requests.Response:
    """GET a URL with our user agent. Raises FetchError with a readable message."""
    settings = get_settings()
    try:
        response = requests.get(
            url,
            headers={"User-Agent": settings.scraper_user_agent},
            timeout=settings.fetch_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise FetchError(f"Could not connect to {url}: {type(exc).__name__}") from exc
    if response.status_code != 200:
        raise FetchError(f"{url} returned HTTP {response.status_code}")
    return response


def fetch_webpage_sections(url: str) -> list[Section]:
    response = fetch_url(url)
    if "html" not in response.headers.get("Content-Type", ""):
        raise FetchError(f"{url} did not return an HTML page")
    return parse_html(response.text, url)


def parse_html(html: str, page_url: str) -> list[Section]:
    """Turn a page's HTML into sections of clean text."""
    soup = BeautifulSoup(html, "html.parser")
    page_title = _page_title(soup)
    root = next(
        (node for selector in MAIN_CONTENT_SELECTORS if (node := soup.select_one(selector))),
        soup,
    )
    _remove_boilerplate(root)
    _decode_protected_emails(root)
    _inline_links(root, page_url)

    blocks: list[_Heading | _Text] = []
    _collect_blocks(root, blocks)
    return _build_sections(blocks, page_title)


def _page_title(soup: BeautifulSoup) -> str:
    title = soup.title.get_text(strip=True) if soup.title else ""
    return cleaner.clean_line(title.split("|")[0]) or "AUPP"


def _remove_boilerplate(root: Tag) -> None:
    for tag in root.find_all(REMOVE_TAGS):
        tag.decompose()
    for selector in REMOVE_SELECTORS:
        for tag in root.select(selector):
            tag.decompose()


def _decode_cloudflare_email(encoded: str) -> str:
    """Cloudflare hides e-mail addresses as hex: the first byte is a key
    that is XOR-ed with every following byte."""
    try:
        data = bytes.fromhex(encoded)
        return "".join(chr(byte ^ data[0]) for byte in data[1:])
    except (ValueError, IndexError):
        return ""


def _decode_protected_emails(root: Tag) -> None:
    for tag in root.select("[data-cfemail]"):
        tag.replace_with(_decode_cloudflare_email(tag["data-cfemail"]))
    for link in root.select(f'a[href*="{CLOUDFLARE_EMAIL_PATH}"]'):
        encoded = link["href"].partition("#")[2]
        email = _decode_cloudflare_email(encoded) if encoded else ""
        link["href"] = f"mailto:{email}" if email else ""


def _inline_links(root: Tag, page_url: str) -> None:
    """Replace each link with "text (url)" so the URL is kept in the chunk text.

    Links inside headings keep only their text, so section titles stay clean.
    """
    for link in root.find_all("a"):
        text = cleaner.clean_line(link.get_text(" "))
        href = (link.get("href") or "").strip()
        if not text:
            link.decompose()
            continue
        in_heading = link.find_parent(list(HEADING_LEVELS)) is not None or any(
            _is_accordion_title(parent) for parent in link.parents
        )
        if in_heading or not href or href.startswith(("#", "javascript:")):
            link.replace_with(text)
            continue
        url = urljoin(page_url, href)
        target = url.removeprefix("mailto:").removeprefix("tel:")
        link.replace_with(text if target in text else f"{text} ({url})")


def _is_accordion_title(tag: Tag) -> bool:
    return bool(ACCORDION_TITLE_CLASSES.intersection(tag.get("class") or []))


def _collect_blocks(node: Tag, blocks: list[_Heading | _Text]) -> None:
    """Walk the page in reading order, collecting headings and lines of text."""
    for child in node.children:
        if isinstance(child, NavigableString):
            # Comments, doctype etc. are NavigableString subclasses; skip them.
            if type(child) is NavigableString and (text := cleaner.clean_line(child)):
                blocks.append(_Text(text))
            continue
        if not isinstance(child, Tag):
            continue

        text = cleaner.clean_line(child.get_text(" "))
        if child.name in HEADING_LEVELS:
            if text:
                blocks.append(_Heading(HEADING_LEVELS[child.name], text))
        elif _is_accordion_title(child):
            if text:
                blocks.append(_Heading(ACCORDION_LEVEL, text))
        elif child.name == "table":
            rows = [
                [cell.get_text(" ") for cell in row.find_all(["th", "td"])]
                for row in child.find_all("tr")
            ]
            blocks.extend(_Text(line) for line in cleaner.table_to_lines(rows))
        elif child.name in TEXT_TAGS or child.find(BLOCK_TAGS) is None:
            # A paragraph, list item, or an element with only inline content.
            if text:
                blocks.append(_Text(f"- {text}" if child.name == "li" else text))
        else:
            _collect_blocks(child, blocks)


def _build_sections(blocks: list[_Heading | _Text], page_title: str) -> list[Section]:
    """Group text under the headings above it.

    A section's title is the page title, then the headings below <h1>, e.g.
    "Contact Us > Campus Location". The <h1> is left out of the title (agreed
    14 Dec 2026): on some AUPP pages it is a slogan ("Sending a message and
    we'll get back to you soon.") or a news headline, which made chunks hard to
    find; the page title says what the page is about.
    A heading with no text of its own (followed straight away by a heading of the
    same or higher level) is a list entry, such as a program name, so it is kept
    as a line in the current section instead.
    """
    sections: list[Section] = []
    seen: set[tuple[str, str]] = set()
    open_headings: list[_Heading] = []
    lines: list[str] = []

    def close_section() -> None:
        title = " > ".join([page_title, *(h.text for h in open_headings if h.level > 1)])
        text = "\n".join(cleaner.drop_consecutive_duplicates(lines))
        # Elementor sometimes repeats a block for mobile and desktop layouts.
        if text and (title, text) not in seen:
            seen.add((title, text))
            sections.append(Section(title=title[:500], text=text))
        lines.clear()

    for i, block in enumerate(blocks):
        if isinstance(block, _Text):
            lines.append(block.text)
            continue
        following = blocks[i + 1] if i + 1 < len(blocks) else None
        has_no_text = following is None or (
            isinstance(following, _Heading) and following.level <= block.level
        )
        if has_no_text:
            if not block.text.endswith(":"):  # e.g. a bare "Accredited by:" label
                lines.append(f"- {block.text}")
            continue
        close_section()
        while open_headings and open_headings[-1].level >= block.level:
            open_headings.pop()
        open_headings.append(block)

    close_section()
    return sections
