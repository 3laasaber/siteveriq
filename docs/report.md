# The report in 16 areas

Start with one verified address. The report says what the site does, what was really looked at, the most important problems, and
how to repair and check each one. It exists in Arabic and English on the page of a scan, as HTML and PDF, and as data
(`GET /api/runs/{id}/report`). Code: `backend/siteveriq/areas.py` (method), `score.py`, `sources.py`, `report_pdf.py`, and
`web/components/run/Areas.tsx`. Tests: `test_areas.py`, `test_areas_e2e.py`, `web/e2e/areas.spec.ts`.

## State of an area

| State | Meaning |
|---|---|
| Measured | Everything that applies was checked |
| Partly measured | Some checks could not be made. Each one is listed with its reason |
| Needs a connection | Nothing is known until the owner connects numbers or allows a test on an approved copy |
| Unavailable | It should have run and did not, or the connected numbers are older than 24 hours |
| Not applicable | The site has nothing of this kind |

Each check is passed, problem, unclear, not checked or nothing to check. **A check passes only when the scan wrote down that it ran
on that page and nothing was found.** An older scan without these records has no scores at all. A problem that only the AI model
suspects makes a check unclear, never failed.

## Score (method `areas-1`)

1. An area scores the share of its checks that passed, by weight, of the checks that gave an answer. While a problem is open, that
   share is taken of less than 100: 30 for a critical problem, 59 for high, 89 for medium, 97 for low.
2. An area has a score only when at least 60% of its checks, by weight, gave an answer.
3. The overall score is the mean of the scored areas by weight, at most 79 with a high problem and 49 with a critical one.
4. The overall score is withheld, with the reason, when the scan did not finish, when any of the eight areas of ordinary browsing
   has no score, or when fewer than 20 pages and less than half of the known pages were examined.
5. Visitors, competitors, monitoring and the defender never have a score.
6. Marking a problem as "no problem" takes it off the repair list. It does not change the score of a finished scan.
7. Two scans are compared by score only when they looked at the same things in the same way. Otherwise the report says so. A problem
   counts as repaired only when its check ran again on that page; if not, it stands under "not looked at again".

The weights and limits are a choice, not a law of nature. They are printed in every report.

| Area | Weight | Comes from | Checks (weight) |
|---|---|---|---|
| Navigation and errors | 15 | ordinary read-only browsing | Pages open without an error (5), Links lead somewhere (5), No script stops with an error (3), Pictures, styles and scripts load (3), Buttons and the Back key do what they say (3), Links inside a page have a target (1), No errors in the browser's console (1) |
| Layout and reading | 10 | ordinary read-only browsing | Texts do not cover each other (3), Buttons are not cut off (3), Texts are not cut off (1), The page does not jump while loading (3), Nothing waits for ever, and empty results say so (2) |
| Speed in our test browser | 10 | ordinary read-only browsing | The main content appears in time (5), The server answers quickly (3), The page finishes loading in time (3), The page is not too heavy (2), Pictures have a fitting size (2), Nothing holds up drawing the page (1) |
| Readiness for search engines | 10 | ordinary read-only browsing | Every page has a title of its own (3), The home page may appear in search (5), Pages name the right original address (3), Every page describes itself (2), Every page has a main heading (2), Language versions point to each other (2), Structured data can be read (2), robots.txt lets search engines in (1), There is a sitemap (1) |
| Accessibility | 15 | ordinary read-only browsing | Buttons and links have a name (5), Fields have a label (5), Everything works with the keyboard (5), Automatic WCAG rules (axe-core) (5), Texts stand out from their background (3), Pictures have a description (3), The page may be enlarged (3), Pages say which language they are in (2) |
| Phones, tablets and browsers | 10 | ordinary read-only browsing | The page fits a phone (5), The page adapts to small screens (5), The page fits a tablet (3), The page works in Firefox (2), The page works in Safari's engine (2) |
| Texts and languages | 10 | ordinary read-only browsing | No program text shows through (3), No filler text is left (3), Pages are in the language they declare (5), Arabic runs from right to left (5) |
| Visible security settings | 15 | ordinary read-only browsing | The connection is encrypted (5), Nothing is loaded without encryption (3), No private file or data is public (5), No key or error detail stands in the page (5), A content policy limits foreign scripts (3), Protective headers are set (3), Cookies are protected (3), Other sites cannot read along (3), Forms are protected against misuse (3), Accounts see only what is theirs (5), Foreign scripts are pinned (2), The server does not tell its version (1) |
| Functions and calculations | 15 | test data on an approved copy | Totals, discounts and counts are right (5), Forms accept good data (5), Forms refuse bad data (4), Search, filters and sorting give the right list (3), What is saved stays saved (5) |
| API reliability | 5 | numbers from the owner | one per connected value |
| Database health | 5 | numbers from the owner | one per connected value |
| Servers and hosting | 5 | numbers from the owner | one per connected value |
| Visitors who finish | – | numbers from the owner | one per connected value |
| Comparison with competitors | – | numbers from the owner | one per connected value |
| Continuous monitoring | – | monitoring and protection | one per connected value |
| Auto Defender | – | monitoring and protection | one per connected value |

The score says nothing about ranks in a search engine or about the speed that real visitors get: both are not measured.

## What was found, and how it ended

The areas say whether a quality was checked. This table says how much of what the scan found was used (`ledger.py`). Each page, asked
link, kind of visitor, goal, form, list, control, calculation and sequence is counted once:

| End | Means |
|---|---|
| Tried, no fault seen | It was used and no check objected. This is less than a proof |
| Problem | A check proved a fault there. It stays a problem even if a later try looks fine |
| Unclear | It was used, and what was seen does not decide. A suspicion that could not be repeated stands here, not under "no fault" |
| Not allowed | A form of a live site, something that looks as if it deletes, a field for a password or payment |
| Stopped or timed out | The browser stopped there, signing in did not work, or a goal was cut off |
| Left out | A person skipped it, pages of the same kind were opened instead, or the address is dead |
| Not tried | Time, steps or the budget of the model ran out, or the scan ended without choosing it |

The ends of a row always add up to what was found. Every end except the first two names its reason. The table changes no score, and
"found" is what the scan found, not what the site has: a page that nothing links to is missing here. Scans from before this was counted
say so and show no numbers.

## What the owner may connect

On the page of a scan, or `PUT /api/sites/{host}/sources/{kind}`, by an owner or admin and only for a verified site. The next scan uses
it, a finished report never changes. Only totals are taken: unknown fields, text in place of numbers, and times in the future are refused.

| Kind | What it takes | What it does |
|---|---|---|
| `api` | Up to 20 public addresses with the expected status, field names and time | The scan opens each once with GET and keeps the status, the time and the names of missing fields, never the answer |
| `database` | Connections, reads from memory, slow queries, delay of the copy, disk, last backup | Compared with the printed limits |
| `infrastructure` | Processor, memory, disk, time running, restarts, number of measurements | Compared with the printed limits |
| `funnel` | Steps with numbers of visitors, period, device, and that the visitors agreed | Shows where visitors leave. Under 100 visitors no share is given. No score |
| `competitors` | Up to 5 public observations with address, device, number of loads and time | Shown next to the site. IronEye never opens a competitor's site. No score |

These numbers are typed in or sent by the owner, and IronEye cannot check that they are true. A program that reads them by itself
is not built yet. Neither is a link to GitHub for repairs in the customer's own source; the repairs are general code examples.

## Proof on the synthetic shop

`test_areas_e2e.py` at `ffd1c64`, no AI model, 86 seconds for three scans, one run. Reports as the customer gets them, and their data:
[docs/evidence/report](evidence/report).

| Area | Address only, read-only | Same build, connected | Repaired build, connected |
|---|---|---|---|
| Navigation and errors | Partly measured, 35, 86% checked | Partly measured, 35, 86% checked | Partly measured, 100, 86% checked |
| Layout and reading | Partly measured, 100, 83% checked | Partly measured, 100, 83% checked | Partly measured, 100, 83% checked |
| Speed in our test browser | Measured, 100, 100% checked | Measured, 100, 100% checked | Measured, 100, 100% checked |
| Readiness for search engines | Measured, 76, 100% checked | Measured, 76, 100% checked | Measured, 82, 100% checked |
| Accessibility | Measured, 80, 100% checked | Measured, 66, 100% checked | Measured, 100, 100% checked |
| Phones, tablets and browsers | Partly measured, 100, 76% checked | Partly measured, 100, 76% checked | Partly measured, 100, 76% checked |
| Texts and languages | Measured, 100, 100% checked | Measured, 100, 100% checked | Measured, 100, 100% checked |
| Visible security settings | Partly measured, 44, 76% checked | Partly measured, 44, 76% checked | Partly measured, 100, 76% checked |
| Functions and calculations | Needs a connection, no score | Partly measured, 0, 64% checked | Partly measured, 100, 64% checked |
| API reliability | Needs a connection, no score | Measured, 44, 100% checked | Measured, 44, 100% checked |
| Database health | Needs a connection, no score | Partly measured, 43, 65% checked | Partly measured, 43, 65% checked |
| Servers and hosting | Needs a connection, no score | Needs a connection, no score | Needs a connection, no score |
| Visitors who finish | Needs a connection, no score | Measured, no score | Measured, no score |
| Comparison with competitors | Needs a connection, no score | Needs a connection, no score | Needs a connection, no score |
| Continuous monitoring | Needs a connection, no score | Needs a connection, no score | Needs a connection, no score |
| Auto Defender | Needs a connection, no score | Needs a connection, no score | Needs a connection, no score |
| **Overall** | **75**, 77% checked | **61**, 86% checked | **79**, 86% checked |

- Found and proved: two mugs for 12.50 gave a subtotal of 12.50. After the repair the same calculation was made again and was right.
- 14 problems were gone after the repair, each because its check ran again.
- The servers were never connected, and stay unknown in all three reports.
- The shop's disk (91% full) and one API address (404) are made-up inputs of the test. They stay open, because the repair of the shop
  does not touch them.
- The first two overall scores must not be compared: the second scan could do more. The report says so itself.

This shop was known while the checks were written. It proves that the report is honest about what ran. It says nothing about how many
problems IronEye finds on an unknown site; for that see [benchmarks.md](benchmarks.md).
