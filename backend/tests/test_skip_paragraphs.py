"""Out-of-date text listed in seed_sources.py is left out of the index."""

from app.seed_sources import SEED_SOURCES, find_seed_source
from app.services.chunker import Section
from app.services.ingestion import skip_paragraphs

OLD_LIST = "AUPP offers the Bachelor of Arts degree in Architecture, Law, and in Global Affairs."


def test_listed_paragraphs_and_emptied_sections_are_removed() -> None:
    sections = [
        Section(title="Policies > Degrees", text=f"{OLD_LIST}\nAUPP uses the unit system."),
        Section(title="Policies > Old list", text=OLD_LIST),
    ]
    kept = skip_paragraphs(sections, ("AUPP offers the Bachelor of Arts degree in Architecture",))
    assert kept == [Section(title="Policies > Degrees", text="AUPP uses the unit system.")]


def test_policies_page_skips_the_old_degree_lists() -> None:
    source = find_seed_source("https://www.aupp.edu.kh/academic-and-student-policies-and-regulations/")
    assert source is not None
    assert OLD_LIST.startswith(source.skip_paragraphs)


def test_faq_old_majors_list_is_skipped_whole() -> None:
    source = find_seed_source("https://www.aupp.edu.kh/faq/")
    assert source is not None
    old_answer = Section(
        title="FAQs > Majors > What majors can I study at AUPP?",
        text="\n".join(
            [
                "AUPP offers two kinds of programs – Dual Degree and Single Degree. Dual degrees are offered ...",
                "Dual Degree programs:",
                "- Bachelor of Science in Business Administration (with University of Arizona)",
                "- Bachelor of Arts in Law (with University of Arizona)",
                "- Bachelor of Science in Information Technology Management (with Fort Hays State University)",
                "Single Degree programs (AUPP degree only):",
                "- Bachelor of Science in Business",
                "- Bachelor of Science in Information and Communications Technology (ICT)",
                "- Bachelor of Arts in Law",
                "- Bachelor of Arts in International Relations and Diplomacy",
            ]
        ),
    )
    other_answer = Section(title="FAQs > Majors > What is the main focus in the Business program?", text="Management.")
    assert skip_paragraphs([old_answer, other_answer], source.skip_paragraphs) == [other_answer]


def test_scholarships_bare_link_label_is_skipped() -> None:
    source = find_seed_source("https://www.aupp.edu.kh/aupp-scholarships/")
    assert source is not None
    sections = [
        Section(title="Scholarships", text="- AUPP Scholarships"),
        Section(title="Scholarships > Academic Excellence", text="Applicants who achieve grades of A or B ..."),
    ]
    assert [s.title for s in skip_paragraphs(sections, source.skip_paragraphs)] == ["Scholarships > Academic Excellence"]


def test_closed_dual_degrees_are_skipped() -> None:
    old = {
        "dual-degree-programs/": "The dual degree programs offered at the American University of Phnom Penh are U.S. "
        "accredited ... dual degrees in Business Administration, Law, Civil Engineering, Interior Design",
        "dual-degrees-university-arizona-ua/": "Students enrolling in the AUPP/UA dual degree can earn both an AUPP "
        "degree and ... Business Administration, Law, or Civil Engineering.",
        "dual-degrees-fort-hays-state-university-fhsu/": "- Bachelor of Science in Tourism and Hospitality Management (https://...)",
    }
    for page, text in old.items():
        source = find_seed_source(f"https://www.aupp.edu.kh/{page}")
        assert source is not None
        kept = skip_paragraphs([Section(title="Page", text=f"{text}\nStill true.")], source.skip_paragraphs)
        assert kept == [Section(title="Page", text="Still true.")]


def test_out_of_date_degrees_page_is_not_a_seed_source() -> None:
    urls = {source.url for source in SEED_SOURCES}
    assert "https://www.aupp.edu.kh/bachelor-of-arts-degree-and-bachelor-of-science-degrees/" not in urls
