"""The official AUPP sources the assistant answers from.

Edit this list to add or remove sources, then run:
    python -m app.scripts.ingest_seed
Only these URLs are ingested; the site is never crawled.

The first group is the brief's original list. The rest were added on
10 December 2026 to cover the brief's in-scope topics; docs/seed_sources_draft.md
explains what was included and what was left out, and why. Pages about
individual people, news, events and closed programs are deliberately excluded.
"""

from dataclasses import dataclass

from app.models import DocumentType


@dataclass(frozen=True)
class SeedSource:
    title: str
    url: str
    document_type: DocumentType
    # Paragraphs to leave out of an otherwise needed page: out-of-date text, or a
    # bare link label with no information. Any paragraph (line) that starts with
    # one of these is not indexed (agreed 14 Dec 2026).
    skip_paragraphs: tuple[str, ...] = ()


def find_seed_source(url: str) -> SeedSource | None:
    return next((source for source in SEED_SOURCES if source.url == url), None)


SEED_SOURCES: list[SeedSource] = [
    # --- Original sources from docs/BRIEF.md ---
    # The calendar URL in the brief (.../uploads/2026/04/...) is now 404; AUPP moved it to 2026/11.
    SeedSource("AUPP Home", "https://www.aupp.edu.kh/", DocumentType.webpage),
    SeedSource(
        "Bachelor's Admission",
        "https://www.aupp.edu.kh/bachelors-admission/",
        DocumentType.webpage,
    ),
    SeedSource("Tuition Fees", "https://www.aupp.edu.kh/tuition-fees/", DocumentType.webpage),
    SeedSource(
        "FAQs",
        "https://www.aupp.edu.kh/faq/",
        DocumentType.webpage,
        # "What majors can I study at AUPP?" lists 7 old bachelor's programs (no AI,
        # cybersecurity, data analytics...). It outranked the current lists, so
        # "What programs does AUPP offer?" left out the master's degrees. The whole
        # answer is skipped; the tuition and program pages have the current list.
        skip_paragraphs=(
            "AUPP offers two kinds of programs – Dual Degree and Single Degree.",
            "Dual Degree programs:",
            "- Bachelor of Science in Business Administration (with University of Arizona)",
            "- Bachelor of Arts in Law (with University of Arizona)",
            "- Bachelor of Science in Information Technology Management (with Fort Hays State University)",
            "Single Degree programs (AUPP degree only):",
            "- Bachelor of Science in Business",
            "- Bachelor of Science in Information and Communications Technology (ICT)",
            "- Bachelor of Arts in Law",
            "- Bachelor of Arts in International Relations and Diplomacy",
        ),
    ),
    SeedSource(
        "International Students",
        "https://www.aupp.edu.kh/international-students/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Faculties, Programs, Centers and Labs",
        "https://www.aupp.edu.kh/faculties-programs-centers-labs/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Student Handbook 2025–2026",
        "https://www.aupp.edu.kh/wp-content/uploads/2026/03/AUPP-Student-Handbook-2025-2026.pdf",
        DocumentType.pdf,
    ),
    SeedSource(
        "Academic Calendar Fall 2026 (Returning Students)",
        "https://www.aupp.edu.kh/wp-content/uploads/2026/11/Academic-Calendar-Fall-2026-Returning-Students.pdf",
        DocumentType.pdf,
    ),
    # --- Admissions ---
    SeedSource(
        "Admission Process",
        "https://www.aupp.edu.kh/bachelors-admission/admission-process/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Admission Criteria",
        "https://www.aupp.edu.kh/bachelors-admission/admission-criteria/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Admission Policies",
        "https://www.aupp.edu.kh/admission-policies/",
        DocumentType.webpage,
    ),
    SeedSource(
        "AUPP English Placement Test",
        "https://www.aupp.edu.kh/aupp-english-placement-test/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Everything You Need to Know about AUPP Entrance Examination",
        "https://www.aupp.edu.kh/everything-you-need-to-know-about-aupp-entrance-examination/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Transfer to AUPP",
        "https://www.aupp.edu.kh/transfer-to-aupp/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Future Students (Bachelor's)",
        "https://www.aupp.edu.kh/future-students-bachelors/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Future Students (Master's)",
        "https://www.aupp.edu.kh/future-students-masters/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master’s Admission Application",
        "https://www.aupp.edu.kh/masters-admissions-application/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Business Administration Admission",
        "https://www.aupp.edu.kh/masters-admissions-application/mba-admission/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Business Administration Admissions Criteria and Processes (Single)",
        "https://www.aupp.edu.kh/masters-admissions-application/mba-admission/mba-admissions-criteria-and-processes-single/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Business Administration Admissions Criteria and Processes (Dual)",
        "https://www.aupp.edu.kh/masters-admissions-application/mba-admission/mba-admissions-criteria-and-processes-dual/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Laws Admission",
        "https://www.aupp.edu.kh/masters-admissions-application/llm-admission/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Laws in AI Admission",
        "https://www.aupp.edu.kh/masters-admissions-application/llm-in-ai-admission/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Laws in Cybersecurity Admission",
        "https://www.aupp.edu.kh/masters-admissions-application/llm-in-cybersecurity-admission/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Legal Studies Admission",
        "https://www.aupp.edu.kh/masters-admissions-application/mls-admission/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Science in Computer Science (AI Specialization) Admission",
        "https://www.aupp.edu.kh/masters-admissions-application/master-of-science-in-computer-science-ai-admission/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Science in Artificial Intelligence Admissions Criteria and Processes (Single)",
        "https://www.aupp.edu.kh/masters-admissions-application/master-of-science-in-computer-science-ai-admission/master-of-science-in-ai-admissions-criteria-and-processes-single/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Computer Sciences (AI Specialization) Admissions Criteria and Processes (Dual)",
        "https://www.aupp.edu.kh/masters-admissions-application/master-of-science-in-computer-science-ai-admission/master-of-computer-sciences-ai-admissions-criteria-and-processes-dual/",
        DocumentType.webpage,
    ),
    # --- Tuition and payment ---
    SeedSource("Other Fees", "https://www.aupp.edu.kh/other-fees/", DocumentType.webpage),
    SeedSource("Payment Method", "https://www.aupp.edu.kh/payment-method/", DocumentType.webpage),
    SeedSource(
        "Student Loans AUPP",
        "https://www.aupp.edu.kh/student-loans/",
        DocumentType.webpage,
    ),
    # --- Scholarships ---
    SeedSource(
        "Scholarships",
        "https://www.aupp.edu.kh/aupp-scholarships/",
        DocumentType.webpage,
        # A bare link label: the chunk "Scholarships / - AUPP Scholarships" says
        # nothing, but ranked 1st-2nd for any "what does AUPP offer" question.
        skip_paragraphs=("- AUPP Scholarships",),
    ),
    SeedSource(
        "AUPP Academic Excellence Scholarships",
        "https://www.aupp.edu.kh/aupp-scholarships/aupp-academic-excellence-scholarships/",
        DocumentType.webpage,
    ),
    SeedSource(
        "AUPP Financial Need Scholarships",
        "https://www.aupp.edu.kh/aupp-scholarships/aupp-financial-need-scholarships/",
        DocumentType.webpage,
    ),
    SeedSource(
        "AUPP Postgraduate Scholarships",
        "https://www.aupp.edu.kh/aupp-scholarships/aupp-postgraduate-scholarships/",
        DocumentType.webpage,
    ),
    SeedSource(
        "AMT Scholarship",
        "https://www.aupp.edu.kh/aupp-scholarships/amt-scholarship/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Digital Skill Development Program (DSDP)",
        "https://www.aupp.edu.kh/aupp-scholarships/digital-skill-development-program-dsdp/",
        DocumentType.webpage,
    ),
    SeedSource(
        "MPTC Scholarships (Postgraduate)",
        "https://www.aupp.edu.kh/aupp-scholarships/mptc-scholarships-postgraduate/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Rookaiyal Ammal Girls Scholarship",
        "https://www.aupp.edu.kh/aupp-scholarships/rookaiyal-ammal-girls-scholarship/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Techo Digital Talent Scholarship",
        "https://www.aupp.edu.kh/aupp-scholarships/techo-digital-talent-scholarship/",
        DocumentType.webpage,
    ),
    SeedSource(
        "UYFC Scholarship",
        "https://www.aupp.edu.kh/aupp-scholarships/uyfc-scholarship/",
        DocumentType.webpage,
    ),
    # --- Programs (current programs only) ---
    SeedSource(
        "Faculty of Business and Management",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Business",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-science-in-business/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science, Business (Single Degree Program)",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-science-in-business/bachelor-of-science-business-single-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science, Business Administration (Dual Degree Program)",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-science-in-business/bachelor-of-science-business-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Arts in Communication (Dual Degree)",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-arts-in-communication-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Arts in Emerging Technologies in Society & Bachelor of Science in Business (Dual Degree Program)",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-arts-in-emerging-technologies-in-society-bachelor-of-science-in-business-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Business Administration",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/masters-of-business-administration/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Business Administration (Single Degree)",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/masters-of-business-administration/mba-single-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Business Administration (Dual Degree)",
        "https://www.aupp.edu.kh/faculty-of-business-and-management/masters-of-business-administration/mba-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Faculty of Digital Technologies",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Artificial Intelligence",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-ai/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in ITM/Computer Science",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-itm-computer-science/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Cybersecurity",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-cybersecurity/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Data Analytics (Dual Degree)",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-data-analytics-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Digital Infrastructure",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-digital-infrastructure/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Information and Communications Technology",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-information-and-communications-technology/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Interactive App Design and Development (Dual Degree)",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-interactive-app-design-and-development-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Software Development",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-software-development/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Science in Computer Science (AI Specialization)",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/master-of-science-in-computer-science-ai/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Science in Artificial Intelligence - Single Degree",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/master-of-science-in-computer-science-ai/master-of-science-in-ai/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Science in Computer Science (AI Specialization) - Dual Degree",
        "https://www.aupp.edu.kh/faculty-of-digital-technologies/master-of-science-in-computer-science-ai/master-of-science-in-computer-science-ai-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource("Faculty of Law", "https://www.aupp.edu.kh/faculty-of-law/", DocumentType.webpage),
    SeedSource(
        "Bachelor of Arts in Law",
        "https://www.aupp.edu.kh/faculty-of-law/bachelor-of-arts-in-law/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Arts in Law (Single Degree)",
        "https://www.aupp.edu.kh/faculty-of-law/bachelor-of-arts-in-law/law-single-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Arts in Law (Dual Degree)",
        "https://www.aupp.edu.kh/faculty-of-law/bachelor-of-arts-in-law/law-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Legal Studies (MLS)",
        "https://www.aupp.edu.kh/faculty-of-law/master-of-legal-studies/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Laws in International Business and Digital Technologies",
        "https://www.aupp.edu.kh/faculty-of-law/master-of-laws-in-international-business-and-digital-technologies/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Laws in Cybersecurity",
        "https://www.aupp.edu.kh/faculty-of-law/master-of-laws-in-cybersecurity/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Master of Laws in Artificial Intelligence",
        "https://www.aupp.edu.kh/faculty-of-law/master-of-laws-in-artificial-intelligence/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Faculty of Social Sciences",
        "https://www.aupp.edu.kh/faculty-of-social-sciences/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Arts in International Relations and Diplomacy",
        "https://www.aupp.edu.kh/faculty-of-social-sciences/bachelor-of-arts-in-international-relations-and-diplomacy/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Arts in International Relations and Diplomacy (Single Degree)",
        "https://www.aupp.edu.kh/faculty-of-social-sciences/bachelor-of-arts-in-international-relations-and-diplomacy/bachelor-of-arts-in-international-relations-and-diplomacy-single-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Bachelor of Science in Political Science (Dual Degree)",
        "https://www.aupp.edu.kh/faculty-of-social-sciences/bachelor-of-arts-in-international-relations-and-diplomacy/bachelor-of-science-in-political-science-dual-degree/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Dual Degree Programs",
        "https://www.aupp.edu.kh/dual-degree-programs/",
        DocumentType.webpage,
        # Names closed dual degrees (Civil Engineering, Interior Design, Tourism);
        # they aren't in the program pages or the 2026-2027 catalog (agreed 24 Dec 2026).
        # Current degrees: services/programs.py. Same for the two partner pages below.
        skip_paragraphs=("The dual degree programs offered at the American University of Phnom Penh are",),
    ),
    SeedSource(
        "The University of Arizona",
        "https://www.aupp.edu.kh/dual-degrees-university-arizona-ua/",
        DocumentType.webpage,
        skip_paragraphs=("Students enrolling in the AUPP/UA dual degree can earn both",),
    ),
    SeedSource(
        "Dual Degrees with Fort Hays State University (FHSU)",
        "https://www.aupp.edu.kh/dual-degrees-fort-hays-state-university-fhsu/",
        DocumentType.webpage,
        # The old two-program list, and a link to the closed program.
        skip_paragraphs=(
            "AUPP offers the following programs in partnership with FHSU:",
            "- Bachelor of Science in Tourism and Hospitality Management",
            "- Bachelor of Science in Information Technology Management",
            "- Tourism and Hospitality Management",
        ),
    ),
    SeedSource(
        "General Education",
        "https://www.aupp.edu.kh/general-education/",
        DocumentType.webpage,
    ),
    SeedSource(
        "English Preparatory Program",
        "https://www.aupp.edu.kh/english-preparatory-program/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Graduate English Preparatory Program (GEPP)",
        "https://www.aupp.edu.kh/graduate-english-preparatory-program/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Professional Graduate Certificate in Education (International)",
        "https://www.aupp.edu.kh/professional-graduate-certificate-in-education-international/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Certificate Courses",
        "https://www.aupp.edu.kh/certificate-courses/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Japanese IT Pathway Program",
        "https://www.aupp.edu.kh/japanese-it-pathway-program/",
        DocumentType.webpage,
    ),
    SeedSource(
        "AUPP x Columbia Engineering - 4+1 Pathway",
        "https://www.aupp.edu.kh/aupp-x-columbia-engineering-41-pathway/",
        DocumentType.webpage,
    ),
    # Removed 14 Dec 2026: "Bachelor of Arts Degree and Bachelor of Science Degrees"
    # (.../bachelor-of-arts-degree-and-bachelor-of-science-degrees/). The whole page
    # is out of date (an old degree list without cybersecurity, AI, etc., 124 units,
    # Fall from September), and it outranked the program pages for degree questions.
    SeedSource("Internships", "https://www.aupp.edu.kh/internships/", DocumentType.webpage),
    SeedSource(
        "International Study",
        "https://www.aupp.edu.kh/international-study/",
        DocumentType.webpage,
    ),
    # --- Academic calendar ---
    SeedSource(
        "Academic Calendar",
        "https://www.aupp.edu.kh/academic-calendar/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Academic Calendar Fall 2026 (New Intakes)",
        "https://www.aupp.edu.kh/wp-content/uploads/2026/11/Academic-Calendar-Fall-2026-New-Intakes.pdf",
        DocumentType.pdf,
    ),
    SeedSource(
        "Academic Calendar Spring 2027",
        "https://www.aupp.edu.kh/wp-content/uploads/2026/10/Academic-Calendar-Spring-2027.pdf",
        DocumentType.pdf,
    ),
    SeedSource(
        "Academic Calendar Summer 2027",
        "https://www.aupp.edu.kh/wp-content/uploads/2026/10/Academic-Calendar-Summer-2027.pdf",
        DocumentType.pdf,
    ),
    SeedSource(
        "Academic Calendar 2027–2028",
        "https://www.aupp.edu.kh/wp-content/uploads/2026/12/Academic-Calendar-2027-2028.pdf",
        DocumentType.pdf,
    ),
    # --- Student policies ---
    SeedSource(
        "Academic and Student Policies & Regulations",
        "https://www.aupp.edu.kh/academic-and-student-policies-and-regulations/",
        DocumentType.webpage,
        # Old lists of degrees (no cybersecurity, AI, etc.) that outranked the
        # program pages, so "Does AUPP have a bachelor's degree in cybersecurity?"
        # was refused. The rest of the page is current and kept.
        skip_paragraphs=(
            "AUPP offers Master Degrees in Business Administration",
            "AUPP offers a Bachelor of Arts degree in Law and International Relations",
            "AUPP offers the Bachelor of Arts degree in Architecture, Law, and in Global Affairs",
        ),
    ),
    SeedSource(
        "Rules & Policies of the Library",
        "https://www.aupp.edu.kh/library/rules-and-policies-of-the-library/",
        DocumentType.webpage,
    ),
    # --- General university information ---
    SeedSource(
        "About the American University of Phnom Penh",
        "https://www.aupp.edu.kh/about-the-american-university-of-phnom-penh/",
        DocumentType.webpage,
    ),
    SeedSource("History", "https://www.aupp.edu.kh/history/", DocumentType.webpage),
    SeedSource(
        "General Information",
        "https://www.aupp.edu.kh/general-information/",
        DocumentType.webpage,
    ),
    SeedSource("Contact Us", "https://www.aupp.edu.kh/contact/", DocumentType.webpage),
    SeedSource(
        "AUPP License and Accreditation",
        "https://www.aupp.edu.kh/aupp-license-and-accreditation/",
        DocumentType.webpage,
    ),
    SeedSource("Partnerships", "https://www.aupp.edu.kh/aupp-partnerships/", DocumentType.webpage),
    SeedSource(
        "Strategic Plan 2024-2029",
        "https://www.aupp.edu.kh/strategic-plan-2024-2029/",
        DocumentType.webpage,
    ),
    SeedSource(
        "The Learning Model",
        "https://www.aupp.edu.kh/the-learning-model/",
        DocumentType.webpage,
    ),
    SeedSource("Library", "https://www.aupp.edu.kh/library/", DocumentType.webpage),
    SeedSource(
        "Library FAQs",
        "https://www.aupp.edu.kh/library/library-faqs/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Teaching & Learning Center",
        "https://www.aupp.edu.kh/teaching-and-learning-center/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Academic Support Services",
        "https://www.aupp.edu.kh/academic-support-services-learning-center/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Emerging Technology Lab (ETL)",
        "https://www.aupp.edu.kh/emerging-technology-lab-etl/",
        DocumentType.webpage,
    ),
    SeedSource("Current Student", "https://www.aupp.edu.kh/current-student/", DocumentType.webpage),
    # --- Student life ---
    SeedSource("Student Life", "https://www.aupp.edu.kh/student-life/", DocumentType.webpage),
    SeedSource(
        "Resident Life",
        "https://www.aupp.edu.kh/student-life/resident-life/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Center for Student Involvement",
        "https://www.aupp.edu.kh/student-life/aupp-student-center/",
        DocumentType.webpage,
    ),
    SeedSource(
        "Career Insight",
        "https://www.aupp.edu.kh/student-life/career-insight/",
        DocumentType.webpage,
    ),
    SeedSource("Student Clubs", "https://www.aupp.edu.kh/student-clubs/", DocumentType.webpage),
    SeedSource(
        "Student Government Association",
        "https://www.aupp.edu.kh/student-life/student-government-association/",
        DocumentType.webpage,
    ),
]
