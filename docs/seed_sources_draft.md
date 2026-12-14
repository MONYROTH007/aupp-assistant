# Draft: curated AUPP source list (for review)

**Status:** approved and applied on 10 December 2026: these sources are in `backend/app/seed_sources.py`.

**Updated 14 December 2026:** "Bachelor of Arts Degree and Bachelor of Science Degrees" was removed (112 sources now). The whole page is out of date (an old degree list without cybersecurity or AI, 124 units, Fall from September) and it outranked the program pages, so "Does AUPP have a bachelor's degree in cybersecurity?" was refused. Three old degree-list paragraphs on "Academic and Student Policies & Regulations" are skipped for the same reason (`skip_paragraphs` in `seed_sources.py`); the rest of that page is kept.

## Why

The 8 sources in `docs/BRIEF.md` cover about 2% of the AUPP site's 272 pages. Questions about any single
major (e.g. Software Development), the detailed admission steps, individual scholarships, later calendars
and most student policies are refused, because those pages are not indexed. This list extends the seed
list with official pages for the brief's in-scope topics only. The site is still never crawled: every URL
is listed by hand.

## Summary

| | Sources | Chunks |
|---|---|---|
| Already indexed (brief's 8 sources) | 8 | 139 |
| Proposed new web pages | 101 | 785 |
| Proposed new PDFs (calendars) | 4 | 16 |
| **Total after the change** | **113** | **about 940** |

Every URL below was fetched on 10 December 2026 with the project's own scraper and PDF processor;
all returned HTTP 200 and real text. The chunk counts come from that run.

## Proposed sources

### Admissions (19 sources, 150 chunks)

| Title | URL | Chunks |
|---|---|---|
| Admission Process | https://www.aupp.edu.kh/bachelors-admission/admission-process/ | 5 |
| Admission Criteria | https://www.aupp.edu.kh/bachelors-admission/admission-criteria/ | 7 |
| Admission Policies | https://www.aupp.edu.kh/admission-policies/ | 12 |
| AUPP English Placement Test | https://www.aupp.edu.kh/aupp-english-placement-test/ | 3 |
| Everything You Need to Know about AUPP Entrance Examination | https://www.aupp.edu.kh/everything-you-need-to-know-about-aupp-entrance-examination/ | 1 |
| Transfer to AUPP | https://www.aupp.edu.kh/transfer-to-aupp/ | 7 |
| Future Students (Bachelor's) | https://www.aupp.edu.kh/future-students-bachelors/ | 3 |
| Future Students (Master's) | https://www.aupp.edu.kh/future-students-masters/ | 3 |
| Master’s Admission Application | https://www.aupp.edu.kh/masters-admissions-application/ | 2 |
| Master of Business Administration Admission | https://www.aupp.edu.kh/masters-admissions-application/mba-admission/ | 1 |
| Master of Business Administration Admissions Criteria and Processes (Single) | https://www.aupp.edu.kh/masters-admissions-application/mba-admission/mba-admissions-criteria-and-processes-single/ | 13 |
| Master of Business Administration Admissions Criteria and Processes (Dual) | https://www.aupp.edu.kh/masters-admissions-application/mba-admission/mba-admissions-criteria-and-processes-dual/ | 13 |
| Master of Laws Admission | https://www.aupp.edu.kh/masters-admissions-application/llm-admission/ | 14 |
| Master of Laws in AI Admission | https://www.aupp.edu.kh/masters-admissions-application/llm-in-ai-admission/ | 14 |
| Master of Laws in Cybersecurity Admission | https://www.aupp.edu.kh/masters-admissions-application/llm-in-cybersecurity-admission/ | 14 |
| Master of Legal Studies Admission | https://www.aupp.edu.kh/masters-admissions-application/mls-admission/ | 14 |
| Master of Science in Computer Science (AI Specialization) Admission | https://www.aupp.edu.kh/masters-admissions-application/master-of-science-in-computer-science-ai-admission/ | 2 |
| Master of Science in Artificial Intelligence Admissions Criteria and Processes (Single) | https://www.aupp.edu.kh/masters-admissions-application/master-of-science-in-computer-science-ai-admission/master-of-science-in-ai-admissions-criteria-and-processes-single/ | 11 |
| Master of Computer Sciences (AI Specialization) Admissions Criteria and Processes (Dual) | https://www.aupp.edu.kh/masters-admissions-application/master-of-science-in-computer-science-ai-admission/master-of-computer-sciences-ai-admissions-criteria-and-processes-dual/ | 11 |

### Tuition and payment (3 sources, 18 chunks)

| Title | URL | Chunks |
|---|---|---|
| Other Fees | https://www.aupp.edu.kh/other-fees/ | 11 |
| Payment Method | https://www.aupp.edu.kh/payment-method/ | 4 |
| Student Loans AUPP | https://www.aupp.edu.kh/student-loans/ | 3 |

### Scholarships (10 sources, 51 chunks)

| Title | URL | Chunks |
|---|---|---|
| Scholarships | https://www.aupp.edu.kh/aupp-scholarships/ | 10 |
| AUPP Academic Excellence Scholarships | https://www.aupp.edu.kh/aupp-scholarships/aupp-academic-excellence-scholarships/ | 4 |
| AUPP Financial Need Scholarships | https://www.aupp.edu.kh/aupp-scholarships/aupp-financial-need-scholarships/ | 4 |
| AUPP Postgraduate Scholarships | https://www.aupp.edu.kh/aupp-scholarships/aupp-postgraduate-scholarships/ | 2 |
| AMT Scholarship | https://www.aupp.edu.kh/aupp-scholarships/amt-scholarship/ | 5 |
| Digital Skill Development Program (DSDP) | https://www.aupp.edu.kh/aupp-scholarships/digital-skill-development-program-dsdp/ | 4 |
| MPTC Scholarships (Postgraduate) | https://www.aupp.edu.kh/aupp-scholarships/mptc-scholarships-postgraduate/ | 3 |
| Rookaiyal Ammal Girls Scholarship | https://www.aupp.edu.kh/aupp-scholarships/rookaiyal-ammal-girls-scholarship/ | 9 |
| Techo Digital Talent Scholarship | https://www.aupp.edu.kh/aupp-scholarships/techo-digital-talent-scholarship/ | 5 |
| UYFC Scholarship | https://www.aupp.edu.kh/aupp-scholarships/uyfc-scholarship/ | 5 |

### Programs (46 sources, 335 chunks)

| Title | URL | Chunks |
|---|---|---|
| Faculty of Business and Management | https://www.aupp.edu.kh/faculty-of-business-and-management/ | 7 |
| Bachelor of Science in Business | https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-science-in-business/ | 6 |
| Bachelor of Science, Business (Single Degree Program) | https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-science-in-business/bachelor-of-science-business-single-degree/ | 11 |
| Bachelor of Science, Business Administration (Dual Degree Program) | https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-science-in-business/bachelor-of-science-business-dual-degree/ | 6 |
| Bachelor of Arts in Communication (Dual Degree) | https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-arts-in-communication-dual-degree/ | 10 |
| Bachelor of Arts in Emerging Technologies in Society & Bachelor of Science in Business (Dual Degree Program) | https://www.aupp.edu.kh/faculty-of-business-and-management/bachelor-of-arts-in-emerging-technologies-in-society-bachelor-of-science-in-business-dual-degree/ | 12 |
| Master of Business Administration | https://www.aupp.edu.kh/faculty-of-business-and-management/masters-of-business-administration/ | 6 |
| Master of Business Administration (Single Degree) | https://www.aupp.edu.kh/faculty-of-business-and-management/masters-of-business-administration/mba-single-degree/ | 5 |
| Master of Business Administration (Dual Degree) | https://www.aupp.edu.kh/faculty-of-business-and-management/masters-of-business-administration/mba-dual-degree/ | 3 |
| Faculty of Digital Technologies | https://www.aupp.edu.kh/faculty-of-digital-technologies/ | 9 |
| Bachelor of Science in Artificial Intelligence | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-ai/ | 8 |
| Bachelor of Science in ITM/Computer Science | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-itm-computer-science/ | 11 |
| Bachelor of Science in Cybersecurity | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-cybersecurity/ | 10 |
| Bachelor of Science in Data Analytics (Dual Degree) | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-data-analytics-dual-degree/ | 10 |
| Bachelor of Science in Digital Infrastructure | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-digital-infrastructure/ | 10 |
| Bachelor of Science in Information and Communications Technology | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-information-and-communications-technology/ | 10 |
| Bachelor of Science in Interactive App Design and Development (Dual Degree) | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-interactive-app-design-and-development-dual-degree/ | 10 |
| Bachelor of Science in Software Development | https://www.aupp.edu.kh/faculty-of-digital-technologies/bachelor-of-science-in-software-development/ | 10 |
| Master of Science in Computer Science (AI Specialization) | https://www.aupp.edu.kh/faculty-of-digital-technologies/master-of-science-in-computer-science-ai/ | 5 |
| Master of Science in Artificial Intelligence - Single Degree | https://www.aupp.edu.kh/faculty-of-digital-technologies/master-of-science-in-computer-science-ai/master-of-science-in-ai/ | 3 |
| Master of Science in Computer Science (AI Specialization) - Dual Degree | https://www.aupp.edu.kh/faculty-of-digital-technologies/master-of-science-in-computer-science-ai/master-of-science-in-computer-science-ai-dual-degree/ | 3 |
| Faculty of Law | https://www.aupp.edu.kh/faculty-of-law/ | 6 |
| Bachelor of Arts in Law | https://www.aupp.edu.kh/faculty-of-law/bachelor-of-arts-in-law/ | 6 |
| Bachelor of Arts in Law (Single Degree) | https://www.aupp.edu.kh/faculty-of-law/bachelor-of-arts-in-law/law-single-degree/ | 7 |
| Bachelor of Arts in Law (Dual Degree) | https://www.aupp.edu.kh/faculty-of-law/bachelor-of-arts-in-law/law-dual-degree/ | 6 |
| Master of Legal Studies (MLS) | https://www.aupp.edu.kh/faculty-of-law/master-of-legal-studies/ | 12 |
| Master of Laws in International Business and Digital Technologies | https://www.aupp.edu.kh/faculty-of-law/master-of-laws-in-international-business-and-digital-technologies/ | 8 |
| Master of Laws in Cybersecurity | https://www.aupp.edu.kh/faculty-of-law/master-of-laws-in-cybersecurity/ | 7 |
| Master of Laws in Artificial Intelligence | https://www.aupp.edu.kh/faculty-of-law/master-of-laws-in-artificial-intelligence/ | 6 |
| Faculty of Social Sciences | https://www.aupp.edu.kh/faculty-of-social-sciences/ | 14 |
| Bachelor of Arts in International Relations and Diplomacy | https://www.aupp.edu.kh/faculty-of-social-sciences/bachelor-of-arts-in-international-relations-and-diplomacy/ | 4 |
| Bachelor of Arts in International Relations and Diplomacy (Single Degree) | https://www.aupp.edu.kh/faculty-of-social-sciences/bachelor-of-arts-in-international-relations-and-diplomacy/bachelor-of-arts-in-international-relations-and-diplomacy-single-degree/ | 8 |
| Bachelor of Science in Political Science (Dual Degree) | https://www.aupp.edu.kh/faculty-of-social-sciences/bachelor-of-arts-in-international-relations-and-diplomacy/bachelor-of-science-in-political-science-dual-degree/ | 7 |
| Dual Degree Programs | https://www.aupp.edu.kh/dual-degree-programs/ | 6 |
| The University of Arizona | https://www.aupp.edu.kh/dual-degrees-university-arizona-ua/ | 14 |
| Dual Degrees with Fort Hays State University (FHSU) | https://www.aupp.edu.kh/dual-degrees-fort-hays-state-university-fhsu/ | 4 |
| General Education | https://www.aupp.edu.kh/general-education/ | 3 |
| English Preparatory Program | https://www.aupp.edu.kh/english-preparatory-program/ | 8 |
| Graduate English Preparatory Program (GEPP) | https://www.aupp.edu.kh/graduate-english-preparatory-program/ | 3 |
| Professional Graduate Certificate in Education (International) | https://www.aupp.edu.kh/professional-graduate-certificate-in-education-international/ | 21 |
| Certificate Courses | https://www.aupp.edu.kh/certificate-courses/ | 1 |
| Japanese IT Pathway Program | https://www.aupp.edu.kh/japanese-it-pathway-program/ | 8 |
| AUPP x Columbia Engineering - 4+1 Pathway | https://www.aupp.edu.kh/aupp-x-columbia-engineering-41-pathway/ | 4 |
| ~~Bachelor of Arts Degree and Bachelor of Science Degrees~~ (removed 14 Dec 2026: out of date, see the note at the top) | https://www.aupp.edu.kh/bachelor-of-arts-degree-and-bachelor-of-science-degrees/ | 4 |
| Internships | https://www.aupp.edu.kh/internships/ | 2 |
| International Study | https://www.aupp.edu.kh/international-study/ | 1 |

### Academic calendar (5 sources, 21 chunks)

| Title | URL | Chunks |
|---|---|---|
| Academic Calendar | https://www.aupp.edu.kh/academic-calendar/ | 5 |
| Academic Calendar Fall 2026 (New Intakes) (PDF) | https://www.aupp.edu.kh/wp-content/uploads/2026/11/Academic-Calendar-Fall-2026-New-Intakes.pdf | 3 |
| Academic Calendar Spring 2027 (PDF) | https://www.aupp.edu.kh/wp-content/uploads/2026/10/Academic-Calendar-Spring-2027.pdf | 3 |
| Academic Calendar Summer 2027 (PDF) | https://www.aupp.edu.kh/wp-content/uploads/2026/10/Academic-Calendar-Summer-2027.pdf | 2 |
| Academic Calendar 2027–2028 (PDF) | https://www.aupp.edu.kh/wp-content/uploads/2026/12/Academic-Calendar-2027-2028.pdf | 8 |

### Student policies (2 sources, 108 chunks)

| Title | URL | Chunks |
|---|---|---|
| Academic and Student Policies & Regulations | https://www.aupp.edu.kh/academic-and-student-policies-and-regulations/ | 98 |
| Rules & Policies of the Library | https://www.aupp.edu.kh/library/rules-and-policies-of-the-library/ | 10 |

### General university information (14 sources, 100 chunks)

| Title | URL | Chunks |
|---|---|---|
| About the American University of Phnom Penh | https://www.aupp.edu.kh/about-the-american-university-of-phnom-penh/ | 2 |
| History | https://www.aupp.edu.kh/history/ | 6 |
| General Information | https://www.aupp.edu.kh/general-information/ | 1 |
| Contact Us | https://www.aupp.edu.kh/contact/ | 4 |
| AUPP License and Accreditation | https://www.aupp.edu.kh/aupp-license-and-accreditation/ | 6 |
| Partnerships | https://www.aupp.edu.kh/aupp-partnerships/ | 3 |
| Strategic Plan 2024-2029 | https://www.aupp.edu.kh/strategic-plan-2024-2029/ | 11 |
| The Learning Model | https://www.aupp.edu.kh/the-learning-model/ | 3 |
| Library | https://www.aupp.edu.kh/library/ | 17 |
| Library FAQs | https://www.aupp.edu.kh/library/library-faqs/ | 28 |
| Teaching & Learning Center | https://www.aupp.edu.kh/teaching-and-learning-center/ | 10 |
| Academic Support Services | https://www.aupp.edu.kh/academic-support-services-learning-center/ | 1 |
| Emerging Technology Lab (ETL) | https://www.aupp.edu.kh/emerging-technology-lab-etl/ | 5 |
| Current Student | https://www.aupp.edu.kh/current-student/ | 3 |

### Student life (6 sources, 18 chunks)

| Title | URL | Chunks |
|---|---|---|
| Student Life | https://www.aupp.edu.kh/student-life/ | 6 |
| Resident Life | https://www.aupp.edu.kh/student-life/resident-life/ | 1 |
| Center for Student Involvement | https://www.aupp.edu.kh/student-life/aupp-student-center/ | 2 |
| Career Insight | https://www.aupp.edu.kh/student-life/career-insight/ | 4 |
| Student Clubs | https://www.aupp.edu.kh/student-clubs/ | 2 |
| Student Government Association | https://www.aupp.edu.kh/student-life/student-government-association/ | 3 |

## Left out, and why

| What | Why |
|---|---|
| 65 faculty profiles, 14 leadership profiles, Student Affairs staff, SGA members, alumni class lists, the 4 "Faculty and Staff" pages | Pages about individual people. Not what students ask the bot, and keeps personal details out of the index. |
| 31 individual policy pages (`/class-attendance/`, `/withdrawals/`, `/grading-…/` and others) | Their text is already inside *Academic and Student Policies & Regulations*, which also covers policies with no page of their own. Indexing both would fill the top-5 results with duplicates. |
| Architecture, Tourism & Hospitality Management, Civil Engineering | Closed: each page starts "AUPP is not accepting new applicants". Only the first chunk carries that notice, so the bot could describe a closed program as open. |
| `/course-descriptions/` (317 chunks) | The full course catalog. It alone would more than triple the index and crowd out policy and admission answers. Program pages already list their courses. |
| `AUPP-Student-Handbook-2026.pdf` (July 2026) | Looks like an unfinished draft: contains placeholder text ("Lorem ipsum", "Title Here", "Name / Name / Name"), names of student representatives, and repeated pages. The brief forbids placeholder text in the index. |
| Past academic calendars (2023–2026) | Out of date; old dates could be given as current. |
| 598 news posts, 43 events, conference pages, podcast, logos, forms, campus tour, payment-app step-by-step pages | Time-sensitive or not information students ask the bot for. |

## Decisions for you

1. **Approve, trim or extend** the list above.
2. **Student Handbook:** keep the 2025–2026 handbook (indexed now). AUPP's 2026 version is not usable as published.
3. **Update the brief:** the "Data sources" section of `docs/BRIEF.md` would point to `app/seed_sources.py` as the full list.

## Things this changes

- **Ingestion time:** about 47 embedding requests per full run instead of 7; roughly 5–10 minutes on the Gemini free tier, with the existing wait-and-retry handling rate limits.
- **Similar pages:** some pages are near-copies (e.g. the four Master of Laws/MLS admission pages, single vs dual versions of a program). Retrieval may return several of them for one question; the evaluation in Stage 7 will show whether that hurts answers.
- **Deployment (Stage 7):** Render's free tier wipes the index on every restart, and the brief rebuilds it on startup. With ~940 chunks each rebuild re-embeds everything, which takes minutes and uses Gemini quota every time the server wakes up. Stage 7 should store each chunk's vector in Postgres so a restart can rebuild the index without calling Gemini.
