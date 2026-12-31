"""Questions about AUPP's faculties and majors (agreed 24 Dec 2026).

"What majors does AUPP offer?" needs one piece of text from every program page,
but a search returns only the 5 closest chunks: the live answers left out most
Digital Technologies degrees, and "dual degree programs" listed closed programs
(Civil Engineering, Tourism) from an old page. So these questions don't search.
They use PROGRAMS, a table of every current degree and the AUPP page it was
checked against, and read fixed chunks of those pages.

The server writes the list, with its [n] citations. Left to write it, the model
called dual degrees single and merged different degrees (tested 24 Dec 2026).
For one faculty the LLM adds a short introduction; for several, a fixed line
does, so there is no LLM call. No question embedding is needed either way.

When AUPP adds, renames or closes a degree, update SEED_SOURCES and PROGRAMS
(tests/test_programs.py fails if a program page is in only one of them).
"""

import re
from dataclasses import dataclass

from app.schemas import Source
from app.services.intents import CONTRACTIONS, _normalise

SITE = "https://www.aupp.edu.kh/"

UA = "dual degree with the University of Arizona"
FHSU = "dual degree with Fort Hays State University"
SINGLE = "single degree"


@dataclass(frozen=True)
class Program:
    name: str  # as on the AUPP website, where it and the catalog differ (agreed 24 Dec 2026)
    page: str  # below the faculty's address; its chunks are cited
    formats: tuple[str, ...] = ()  # empty if no AUPP source says single or dual
    note: str = ""
    from_catalog: bool = False  # the page doesn't say single or dual, the catalog does

    @property
    def is_master(self) -> bool:
        return self.name.startswith("Master")


_BUSINESS = "bachelor-of-science-in-business/"
_MBA = "masters-of-business-administration/"
_MSC = "master-of-science-in-computer-science-ai/"
_QUANTUM = "Quantum Computing concentration available"

# Checked on 24 Dec 2026 against the program pages and the 2026-2027 catalog.
PROGRAMS: dict[str, list[Program]] = {
    "faculty-of-business-and-management": [
        Program("Bachelor of Science in Business", _BUSINESS, (SINGLE,),
                "concentrations: AI & Business Analytics, FinTech & Banking"),
        Program("Bachelor of Science in Business Administration", _BUSINESS, (UA,)),
        Program("Bachelor of Arts in Communication", "bachelor-of-arts-in-communication-dual-degree/", (UA,)),
        Program("Bachelor of Arts in Emerging Technologies in Society (Digital Marketing)",
                "bachelor-of-arts-in-emerging-technologies-in-society-bachelor-of-science-in-business-dual-degree/", (UA,)),
        Program("Master of Business Administration (MBA)", _MBA + "mba-single-degree/", (SINGLE,)),
        Program("Master of Business Administration (MBA)", _MBA + "mba-dual-degree/", (FHSU,)),
    ],
    "faculty-of-digital-technologies": [
        Program("Bachelor of Science in Artificial Intelligence", "bachelor-of-science-in-ai/", (SINGLE,), from_catalog=True),
        Program("Bachelor of Science in Information Technology Management (ITM)/Computer Science",
                "bachelor-of-science-in-itm-computer-science/", (FHSU,), _QUANTUM, from_catalog=True),
        Program("Bachelor of Science in Cybersecurity", "bachelor-of-science-in-cybersecurity/", (SINGLE,), from_catalog=True),
        Program("Bachelor of Science in Data Analytics", "bachelor-of-science-in-data-analytics-dual-degree/", (FHSU,)),
        Program("Bachelor of Science in Digital Infrastructure", "bachelor-of-science-in-digital-infrastructure/", (SINGLE,),
                from_catalog=True),
        Program("Bachelor of Science in Information and Communications Technology (ICT)",
                "bachelor-of-science-in-information-and-communications-technology/", (SINGLE,), _QUANTUM),
        Program("Bachelor of Science in Interactive App Design and Development",
                "bachelor-of-science-in-interactive-app-design-and-development-dual-degree/", (FHSU,)),
        Program("Bachelor of Science in Software Development", "bachelor-of-science-in-software-development/", (SINGLE,),
                from_catalog=True),
        Program("Master of Science in Artificial Intelligence", _MSC + "master-of-science-in-ai/", (SINGLE,)),
        Program("Master of Science in Computer Science (AI Specialization)",
                _MSC + "master-of-science-in-computer-science-ai-dual-degree/", (FHSU,)),
    ],
    "faculty-of-law": [
        Program("Bachelor of Arts in Law", "bachelor-of-arts-in-law/", (SINGLE, UA)),
        Program("Master of Legal Studies (MLS)", "master-of-legal-studies/"),
        Program("Master of Laws in International Business and Digital Technologies",
                "master-of-laws-in-international-business-and-digital-technologies/"),
        Program("Master of Laws in Cybersecurity", "master-of-laws-in-cybersecurity/"),
        Program("Master of Laws in Artificial Intelligence", "master-of-laws-in-artificial-intelligence/"),
    ],
    "faculty-of-social-sciences": [
        Program("Bachelor of Arts in International Relations and Diplomacy",
                "bachelor-of-arts-in-international-relations-and-diplomacy/", (SINGLE,)),
        Program("Bachelor of Science in Political Science",
                "bachelor-of-arts-in-international-relations-and-diplomacy/", (FHSU,)),
    ],
}
FACULTY_TITLES = {
    "faculty-of-business-and-management": "Faculty of Business and Management",
    "faculty-of-digital-technologies": "Faculty of Digital Technologies",
    "faculty-of-law": "Faculty of Law",
    "faculty-of-social-sciences": "Faculty of Social Sciences",
}

# The names visitors use for each faculty.
FACULTIES: dict[str, str] = {
    "faculty-of-business-and-management": r"business(?: and)? management|business",
    "faculty-of-digital-technologies": r"digital technolog(?:y|ies)|digital tech",
    "faculty-of-law": r"law",
    "faculty-of-social-sciences": r"social sciences?",
}

BACHELOR_WORDS = {"bachelor", "bachelors", "undergraduate", "undergrad"}
MASTER_WORDS = {"master", "masters", "graduate", "postgraduate"}
# The question must contain one of these to be about faculties or majors.
TOPIC_WORDS = BACHELOR_WORDS | MASTER_WORDS | {
    "major", "majors", "program", "programs", "programme", "programmes", "degree", "degrees",
    "faculty", "faculties", "school", "schools", "department", "departments", "study",
}
# ... and no word outside these lists, so "What majors need math?", "law
# scholarships" and "How do I apply to a program?" get the normal search.
OTHER_WORDS = set(
    "a an the all any every of in at from for by and or to on is are was there does do did can could would "
    "i we you me my your what which how many list show give tell name about know want like please hi hello "
    "ok okay so offer offers offered offering have has provide provides available teach taught currently current "
    "different kind kinds type types full complete dual double single aupp university american phnom penh "
    "information info overview details more".split()
)
# "What is a dual degree program?" asks what the words mean; "What about
# master's programs?" depends on the conversation.
NOT_A_LIST = re.compile(
    r"what (?:is|are|does) (?:a |an |the )?(?:dual |double |single )?(?:major|program|programme|degree|faculty)s?"
    r"(?: programs?| programmes?)?(?: at aupp)?|(?:what|how) about .*"
)


@dataclass(frozen=True)
class ProgramRequest:
    faculties: tuple[str, ...]  # keys of PROGRAMS
    bachelors: bool
    masters: bool
    # "dual" or "single" if the question asks for only those.
    only: str | None = None

    def programs(self, faculty: str) -> list[Program]:
        return [
            program
            for program in PROGRAMS[faculty]
            if (self.masters if program.is_master else self.bachelors)
            and (self.only is None or any(form.startswith(self.only) for form in program.formats))
        ]


def program_request(question: str) -> ProgramRequest | None:
    """Which faculties and levels the question asks about, or None if it isn't
    a general question about faculties or majors."""
    words = [CONTRACTIONS.get(word, word) for word in _normalise(question).split()]
    text = " ".join(words).replace("'", "")
    if NOT_A_LIST.fullmatch(text):
        return None
    named = []
    for faculty, names in FACULTIES.items():
        text, found = re.subn(rf"\b(?:{names})\b", " ", text)
        if found:
            named.append(faculty)
    left = set(text.split())
    if not left & TOPIC_WORDS or left - TOPIC_WORDS - OTHER_WORDS:
        return None
    bachelors, masters = bool(left & BACHELOR_WORDS), bool(left & MASTER_WORDS)
    if not bachelors and not masters:
        bachelors = masters = True  # no level named: both (agreed 24 Dec 2026)
    dual, single = bool(left & {"dual", "double"}), "single" in left
    only = None if dual == single else "dual" if dual else "single"
    return ProgramRequest(tuple(named) or tuple(PROGRAMS), bachelors, masters, only)


# The sentences of a program page that say which degree is awarded, or name a concentration.
KEY_FACTS = re.compile(
    r"degree awarded|single degree track|leading to an AUPP|as a single|dual MBA|taught by Fort Hays"
    r"|offers two concentrations|offers Quantum Computing"
)
# The catalog's list of bachelor's degrees, which marks the dual ones, and its
# list of the partners' degrees.
CATALOG_LISTS = ("Degree in Artificial Intelligence (AI)", "Fort Hays State University offers the following degrees")


def program_chunks(collection, request: ProgramRequest) -> list[tuple[str, dict]]:
    """(text, metadata) of the chunks to answer from: the faculties' introductions
    first (the LLM reads only those), then the program pages and the catalog."""
    introductions = []
    chosen = []
    for faculty in request.faculties:
        programs = request.programs(faculty)
        if not programs:
            continue
        faculty_url = f"{SITE}{faculty}/"
        # The introduction: the sections directly under the page title.
        introductions += [
            chunk for chunk in _page(collection, faculty_url) if ">" not in (chunk[1].get("section_title") or "")
        ]
        for page in dict.fromkeys(program.page for program in programs):  # two degrees may share a page
            chunks = _page(collection, faculty_url + page)
            chosen += [chunk for chunk in chunks if KEY_FACTS.search(chunk[0])][:2] or chunks[:1]
    if not introductions or not chosen:
        return []  # the pages aren't indexed: the caller searches as usual
    for phrase in CATALOG_LISTS:
        found = collection.get(
            where={"document_type": "pdf"}, where_document={"$contains": phrase}, include=["documents", "metadatas"]
        )
        chosen += [
            chunk
            for chunk in zip(found["documents"], found["metadatas"])
            if _is_catalog(chunk[1]["source_title"]) and chunk not in chosen
        ]
    return introductions + chosen


def is_introduction(source: Source) -> bool:
    return source.url in {f"{SITE}{faculty}/" for faculty in PROGRAMS}


def _page(collection, url: str) -> list[tuple[str, dict]]:
    """A page's chunks, in page order."""
    found = collection.get(where={"source_url": url}, include=["documents", "metadatas"])
    return sorted(zip(found["documents"], found["metadatas"]), key=lambda chunk: chunk[1].get("chunk_index", 0))


def _is_catalog(title: object) -> bool:
    return "catalog" in str(title).lower()


def program_list(request: ProgramRequest, sources: list[Source]) -> str:
    """The degrees as Markdown, each citing its page: sources[0] is [1], and so
    on. A degree whose page isn't among the sources is left out."""
    catalog = [number for number, source in enumerate(sources, start=1) if _is_catalog(source.title)]
    lines = []
    for faculty in request.faculties:
        for level, is_master in (("Bachelor's degrees", False), ("Master's degrees", True)):
            bullets = []
            for program in request.programs(faculty):
                url = f"{SITE}{faculty}/{program.page}"
                cited = [number for number, source in enumerate(sources, start=1) if source.url == url]
                if program.is_master != is_master or not cited:
                    continue
                formats = [form for form in program.formats if request.only is None or form.startswith(request.only)]
                details = "; ".join(filter(None, [" or ".join(formats), program.note]))
                cited += catalog if program.from_catalog else []
                bullets.append(
                    f"- {program.name}{f' ({details})' if details else ''} [{', '.join(map(str, cited))}]"
                )
            if bullets:
                heading = f"### {FACULTY_TITLES[faculty]}"
                lines += ([] if heading in lines else ["", heading]) + ["", f"**{level}**", "", *bullets]
    return "\n".join(lines).strip()


# "Can I study AI?", "Is there a nursing program?", "Do you offer a PhD?" (30 Dec 2026).
_SUBJECT_QUESTION = re.compile(
    r"^(?:(?:can|could) (?:i|we|you) (?:study|learn|major)|(?:do|does) (?:you|aupp|the university) (?:have|offer|teach|provide)"
    r"|(?:is|are) there|i (?:want|would like) to (?:study|major))\b"
)
_DEGREE_WORD = re.compile(
    r"\b(?:study|learn|major|majors|degrees?|programs?|programmes?|bachelors?|masters?|ph ?d|doctorates?|doctoral)\b"
)
_NOT_ABOUT_SUBJECTS = re.compile(
    r"\b(?:scholarships?|loans?|tuition|fees?|cost|english|preparatory|abroad|exchange|internship|clubs?|online|part time|room|library)\b"
)


def asks_about_subject(question: str) -> bool:
    """True if the question asks whether AUPP teaches a subject or level."""
    text = " ".join(CONTRACTIONS.get(word, word) for word in _normalise(question).split())
    return bool(
        _SUBJECT_QUESTION.search(text) and _DEGREE_WORD.search(text) and not _NOT_ABOUT_SUBJECTS.search(text)
    )


def degree_lists() -> list[Source]:
    """Each faculty's page, as the source of its list (see degree_list_text)."""
    return [
        Source(title=FACULTY_TITLES[faculty], url=f"{SITE}{faculty}/", document_type="webpage") for faculty in PROGRAMS
    ]


def degree_list_text(source: Source) -> str:
    """The faculty's degrees from PROGRAMS as context for the LLM. The search finds
    only some program pages, so it mixed up two master's degrees in AI, and it
    could not tell that a subject is not taught."""
    faculty = next(key for key in PROGRAMS if source.url == f"{SITE}{key}/")
    degrees = "\n".join(
        f"- {program.name}" + (f" ({' or '.join(program.formats)})" if program.formats else "")
        for program in PROGRAMS[faculty]
    )
    return f"Complete list of current degrees, {FACULTY_TITLES[faculty]}:\n{degrees}"


# After the context: with only a rule at the top, the LLM refused "Can I study architecture?".
DEGREE_LISTS_REMINDER = (
    "The last chunks are the complete lists of AUPP's current degrees. A degree matches if its name contains the "
    "subject, also next to other words or in brackets: \"ITM/Computer Science\" matches computer science, \"(Digital "
    "Marketing)\" matches marketing. If any match, answer yes and name each one. If none match, don't use the fixed "
    "refusal: say that AUPP's current degree lists don't include it, and cite the lists. Then name other degrees only "
    "if they are in the same field (none for medicine or architecture, for example). Don't mention single courses."
)

PROGRAM_OFFER = "Would you like to know about admission requirements, tuition or scholarships for any of these?"

INTRODUCTION_INSTRUCTION = """Answer in one or two sentences, with citations. Do not list or name degrees, and do not say
which are single or dual: a complete list is shown right after your answer. Add no heading and no closing line."""


def program_closing(request: ProgramRequest, sources: list[Source]) -> str:
    """What follows the introduction: the list, then an offer to help."""
    return f"{program_list(request, sources)}\n\n{PROGRAM_OFFER}"


def introduction_question(request: ProgramRequest) -> str | None:
    """What to ask the LLM instead of the visitor's question, which the list
    answers (given that question, it sometimes refused). None for several faculties."""
    if len(request.faculties) > 1:
        return None
    return f"What does the {FACULTY_TITLES[request.faculties[0]]} at AUPP focus on?"


def fixed_introduction(request: ProgramRequest) -> str:
    levels = [name for name, asked in (("bachelor's", request.bachelors), ("master's", request.masters)) if asked]
    kind = f"{request.only} degree" if request.only else "degree"
    return f"AUPP offers these {' and '.join(levels)} {kind} programs, by faculty:"
