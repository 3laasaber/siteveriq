# Authorized security assessment

Answers one question: does the site let harmless test input do something it should not?
Code: `backend/siteveriq/assessment.py`, screen: `/assessment`.

- **Where:** only an approved local copy (`SITEVERIQ_ALLOWED_PRIVATE_TARGETS`) whose control is also proven. A live site is
  refused by the server, also when its ownership is proven. Opening it to live sites needs the owner's decision.
- **Who:** owners and admins, who confirm that they may test it. Anyone in the organization can stop it. Starts and stops are
  in the audit log. The proof of ownership is read again every 5 seconds.
- **What it sends:** `GET` and one kind of `TRACE` request, to the address that was checked. No form is sent, no redirect is
  followed, no address that signs out or deletes is opened. It never signs in and never reads data beyond the page itself.
- **How much:** at most 300 requests, 10 a second, for 180 seconds. One assessment per organization and per site at a time.
  Customers cannot raise this.
- **Stops by itself:** after 5 answers in a row that are missing, 429, 502, 503 or 504.
- **Proof:** a finding is reported only when it happens twice, the second time with a new marker. A database error must also be
  absent from the normal page. The report holds the request, the answer and the repair.

| Test | How | Reported when |
|---|---|---|
| Typed text becomes part of the page | A made-up element name in each field of an address | A parser finds that element in the page |
| Typed text reaches the database | A single quote in each field | A database error appears, and not without the quote |
| Link that sends people elsewhere | A made-up `.invalid` address in fields such as `next` | The redirect goes to it |
| Any website may read private answers | `Origin` of a made-up site | That origin is accepted together with cookies |
| Links built from the visitor's header | `X-Forwarded-Host` of a made-up site | Links, files or forms of the page point to it |
| Folder shows its files | Folders that hold the site's scripts and pictures | The answer is a directory listing |
| TRACE | `TRACE /` with a made-up header | The header comes back |
| Error page shows the program's inside | Server errors met during the other tests | A stack trace, twice |

## Limits
- Up to 25 pages and 40 fields that a visitor can reach without signing in, by links and search forms. Forms that send data are
  not tried, and faults that appear only in the browser's own scripts are not seen.
- Database faults that show no message are not found.
- It is not a penetration test. "No problem found" means these tests on these pages.
