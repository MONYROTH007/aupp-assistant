# Decisions about content sources

AUPP Assistant answers only from official AUPP content. This file records
permission to use content that is not public. Technical decisions are in the
table at the end of `docs/architecture.md`.

## AUPP Student Portal FAQ lists (17 December 2026)

**Permission:** AUPP gave permission on 17 December 2026 for AUPP Assistant to
use the questions and answers in the AUPP Student Portal FAQ lists.

- Given by: *(the AUPP office or person who gave it)*
- Kept in: *(where the written permission is kept, e.g. the email)*

**Lists in use:**

| Title in the admin dashboard | Portal list | Rows (17 Dec 2026) |
|---|---|---|
| AUPP Student Portal FAQ | `https://aupp.sharepoint.com/sites/Student_Portal/Lists/FAQs/AllItems.aspx` | 38 |
| Academic Advising FAQ | `https://aupp.sharepoint.com/sites/Student_Portal/Lists/Academic%20Advising%20FAQs/AllItems.aspx` | 16 |

**How the content is handled:**

- An admin exports each list from SharePoint as CSV and uploads it on the
  Documents tab. Nothing is read from the portal automatically, and the
  assistant never logs in to it.
- Only the question, answer and topic text is indexed. Attached files and
  step-by-step guides stay on the portal: a link to one becomes "(step-by-step
  guide on the AUPP Student Portal, AUPP login required)".
- Answers cite the portal list, and their source cards say "AUPP Student Portal
  (AUPP login required)". The uploaded CSV is kept in the database (so the
  index can be rebuilt) but is never served to visitors.
- **Personal details are not imported.** A row naming a person (Mr./Ms./Mrs./Dr.
  and a name) or giving a mobile number rejects the whole upload, listing the
  rows; nothing is changed automatically. Official AUPP contacts that AUPP
  publishes in these answers can be allowed with the `FAQ_APPROVED_NAMES`
  setting. On 17 Dec 2026 that list is `Mr. Bora` (the officer for vehicle
  registration, named in the official answer).
- The lists change each semester: they are re-exported and re-uploaded then
  (see "Updating" in `docs/deployment.md`).
