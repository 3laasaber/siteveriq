# The online list (optional)

The edition for one computer ([local-edition.md](local-edition.md)) needs nothing online. Somebody who wants to see the last scores on a
phone can turn on an online list: static pages, and a small database at Supabase. **Nothing of it is set up or published.** No project was
made, no existing project was touched, and every number here comes from containers on a test computer.

| Part | Where |
|---|---|
| Pages for downloading and for the list, Arabic and English | `online/site/`, put together by `online/build.py` |
| Tables, rules and functions for an empty project | `online/supabase/migrations/` |
| The side on the computer | `backend/siteveriq/local/online.py`, page "This computer" |
| Tests | `tests/test_local_online.py`, `test_online_database.py`, `test_online_pages.py`, CI job `online` |

## Why the product itself is not put on Cloudflare Pages

Pages serves files. IronEye's dashboard asks an API at every step, and that API drives a browser, runs scans for minutes and keeps
pictures: none of this is a file. Signing in, live view, reports and the 16 areas come from the same API. The dashboard can be built as
files (the edition for one computer does it), but they are of use only beside the program. So the full dashboard stays on the computer,
and online there are two small pages without server code and without Pages Functions.

The downloads (178 MB for Windows, 196 MB for Linux) are larger than the 25 MiB that Pages takes in one file. They have to lie elsewhere,
for example as files of a GitHub release. That is a publication, so it is the owner's decision.

## What is sent

After a scan of a website that the person ticked: a random number, the name that the person gave the website, the hour, the score, how much
was checked, how many areas have a score, and how many high, medium and low problems there are. No address, page, text, picture, finding or
report. The page shows these values, filled in with the last scan, before the person agrees. The name of the computer is sent once.

- **Off** until the person pastes a line from the list, sees where it leads and agrees. While off nothing is sent (tested: no call).
- **One way.** The computer begins every call. An answer can only say "taken" or "not taken"; nothing in it is carried out.
- **Codes** work once, for five minutes, and only the newest does. A computer gets its own key, which can add summaries and nothing else. Keys and codes are stored in the database only as SHA-256 values.
- **Repeated calls** are refused by a growing number. The same summary sent again stays one row.
- **Removing** a computer in the list ends its key at once. Turning off on the computer can also delete what it had sent.
- **No timers.** Something is sent after a scan, at the start when something waits, or on a button. Scans within a quarter of an hour go in one call. After a failure the next try is at the earliest 1, 6 and then 24 hours later, and only with the next scan, start or button. At most 500 summaries wait.
- **Outage or empty quota:** the message says so, and scans and reports on the computer go on. Nothing is upgraded, and there is no paid way around it.
- **Keys that may do everything** (`sb_secret_…`, `service_role`) are refused by the page builder and by the program.

## Who can see what

Each table has row level security: a signed-in person reads and deletes only their own rows and cannot write any. Everything else goes
through six functions, each open to exactly one role (a test reads this from the database). Tested with two accounts against the real
database, sign-in and table services: neither can read, change, remove or delete anything of the other, and without signing in there is nothing.

Whoever runs the project can read the whole database, as with every hosted database.

## Does it fit into the free plans?

Played: 200 accounts, each with one computer and one scan a day for 30 days, one summary in ten sent twice
([model.json](evidence/online/model.json), `online/model.py`; CI repeats it).

| | Measured or estimated | Free plan, as documented on 2 January 2027 |
|---|---|---|
| Summaries | measured: 6,000 accepted, 0 refused, 600 repeated without a second row | no limit on rows or calls is named |
| Database | measured: 3.0 MB growth; 244 bytes for a summary with its indexes. Estimated after 400 days, when old ones begin to go: 20 MB | 500 MB |
| Data out | measured: 1.5 MB for all answers to computers, 4 kB for one look at a full month. Estimated when everybody looks once a day: 26 MB a month | 5 GB a month |
| Accounts that sign in | 200 | 50,000 a month |
| Calls while nobody does anything | measured: 0 (no heartbeat) | |
| Files of the pages | under 30, all below 1 MB | 20,000 files, 25 MiB each, 500 builds a month; requests for files are free |

What the estimate leaves out: TLS, the heads that the real gateway adds, and the size of an empty project. Even ten times these numbers stay far below the limits.

What does not fit, or has to be known:

- **Emails.** Without a mail server of your own, Supabase sends 2 emails an hour, and only to members of the project. Confirming addresses and resetting passwords for customers needs one. This blocks opening the list to customers.
- **A free project is paused after a week without use.** The computers then keep their summaries and say that the list cannot be reached. Somebody has to start the project again by hand.
- **Above the quota** the service answers 402 after a period of grace. The program treats that as an outage.
- Two free projects for each account at Supabase.

Sources: [Supabase pricing](https://supabase.com/pricing), [egress](https://supabase.com/docs/guides/platform/manage-your-usage/egress),
[billing questions](https://supabase.com/docs/guides/platform/billing-faq), [email](https://supabase.com/docs/guides/auth/auth-smtp),
[Cloudflare Pages limits](https://developers.cloudflare.com/pages/platform/limits/), [requests for files](https://developers.cloudflare.com/pages/functions/pricing/).
They were read through a search service, because the test computer cannot open these pages. Read them again before deciding.

## Setting it up (only with the owner's approval)

1. Make an empty Supabase project for this purpose only, and run the file in `online/supabase/migrations/` in it.
2. Connect a mail server of your own, and keep the confirmation of addresses on.
3. `python online/build.py --out pages --project https://….supabase.co --key sb_publishable_…`
4. Put the folder `pages` on Cloudflare Pages as plain files.

## Not done

- Never tried on the real Supabase or Cloudflare. Differences of the hosted service can show only there, above all in deleting an account (the function removes the row in `auth.users`) and in the heads of `_headers`.
- No "forgot password" on the page, because it needs the mail server.
- Settings are not synchronized, only summaries.
- No protection against somebody who creates many accounts, beyond the limits of Supabase's sign-in and the limits for each account.
