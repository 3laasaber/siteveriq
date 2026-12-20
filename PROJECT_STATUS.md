# IronEye: project status

Last updated: 20 December 2026. Only results that were measured on the owner's computer are recorded here.

## Tests

| Suite | Result |
|---|---|
| Backend, without a browser | 616 passed, 0 failed |
| Backend, with a real browser | 12 passed, 0 failed |
| Web interface (Playwright, with accessibility checks) | 42 passed, 0 failed |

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

## Repair scenario (synthetic shop, faults put there on purpose)

| | Before | After |
|---|---|---|
| Overall | 0 | 100 |
| Function | 29 | 100 |
| Security | 45 | 100 |
| Speed | 100 | 100 |

20 problems were no longer found, none were new, and 1 informational note remained. A scan took about 23 seconds.

## Local AI model

Not tested yet: the download (about 3.4 GB for Ollama, then 3.3 GB for `gemma3:4b`) was still running when this was written. Until it is installed the assistant answers from fixed rules and says so; that path is tested.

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
