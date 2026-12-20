# IronEye: project status

Last updated: 20 December 2026. Only results that were measured on the owner's computer are recorded here.

## Tests

| Suite | Result |
|---|---|
| Backend, without a browser | 627 passed, 0 failed |
| Backend, with a real browser | 12 passed, 0 failed |
| Web interface (Playwright, with accessibility checks) | 43 passed, 0 failed |

The last full web run had 43 passes. After it, only the direction of Arabic paragraphs in the assistant changed, and the product, AI, run and landing tests were repeated.

The tests run in Linux containers. All scans were of the synthetic shop in this repository. **No external website has been scanned.**

## Checked by hand on Windows

| Action | Result |
|---|---|
| Update | Backs up, rebuilds, restarts; existing account kept |
| Backup | Archive saved in `backups` |
| Restore, good archive | Data returned to the earlier state, database integrity check passed |
| Restore, damaged archive | Refused; current data untouched |
| Demo and demo reset | Ready in about 25 seconds, first real scan included shortly after |
| Local activation | New account confirmed from `/inbox` without a mail service |
| Password gate for online showing | Every page and API route answers 401 without the password |
| Opening the Cloudflare address | **Not tested.** It needs the owner's decision |

## Moving to another computer

| Check | Result |
|---|---|
| Windows: export, then setup from the transfer folder as a new installation | Passed. Both test accounts signed in with their old passwords; every file matched its checksum and every row count was equal |
| Windows: import over existing data | Passed. The existing data was backed up first |
| Damaged file or unfinished folder | Refused; current data untouched |
| Linux: setup, start, stop, status, backup, restore, export, demo | Passed on a separate Docker 28 engine in an Alpine Linux container. Setup and the daily commands ran with no internet |
| Demo with no network at all | Passed. A new scan ran, the score went from 0 to 100 after the repair, and the pages made no outside request |
| Choosing the AI model in Settings | Passed, in English and Arabic |
| Falling back to the processor without a graphics card | Passed |
| Running the model on a graphics card | **Not tested.** This computer has no usable card |
| Installing Docker itself from Setup (winget or apt) | **Not tested.** Docker was already installed |
| A full Linux desktop such as Ubuntu, and the Dell Precision 5550 | **Not tested** |

## Repair scenario (synthetic shop, faults put there on purpose)

| | Before | After |
|---|---|---|
| Overall | 0 | 100 |
| Function | 29 | 100 |
| Security | 45 | 100 |
| Speed | 100 | 100 |

20 problems were no longer found, none were new, and 1 informational note remained. A scan took about 23 seconds.

## Local AI model

`gemma3:4b` (compressed, Q4_K_M, 3.4 GB) on the processor of this computer (i7-7700), asked about the scan of the synthetic shop:

| Measure | Result |
|---|---|
| First words, model already loaded | 15 to 16 seconds in two questions |
| Whole answer | 38 to 56 seconds |
| First question after a start | Longer, because the model is read from disk. Opening the assistant page now starts loading it |
| Memory | Up to about 4 GB while loaded; it leaves memory after 10 minutes without questions |
| Internet access of the model container | None, checked |
| Moving the model to another computer | Every file matched its checksum and the model was listed again |

Early answers put problems in the wrong order and changed reviewed code. Both were corrected: the model now receives the problems in order of importance and is told not to write code when the page shows reviewed code. It is a small model and can still word things badly, for example calling a "high" problem "critical". The page says that AI wrote the answer and that it needs review.

## Resource use

Idle: the app uses about 90 MB and the demo about 165 MB. Limits: 3 GB for the app, 2 GB for the demo, 4.5 GB for the AI model.

## Known limits

- Scans and monitoring run only while the computer and Docker are running.
- Payments are in test mode. No real payment has been taken.
- There are no customers yet.
- Scheduled-scan results are sent by mail only. Slack, Discord and webhooks are not offered, because addresses typed by users could be used to reach internal services.
- The speed check did not find a fault in the test shop, so its score does not show an improvement.
- The score covers what IronEye checks. It is not a security certificate and does not replace a penetration test.
- Terms, privacy text and pricing need a lawyer's and the owner's review before any commercial use.
