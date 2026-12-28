# What became of pull request 16 in the owl version

Pull request 17 (the owl version, `3d9943e`) and pull request 16 (`claude/m8-ironeye-reconcile`, `ecda632`) both start from
pull request 13 (`2353a0e`). The owl version is the base. This page lists every change of the 8 commits that exist only on
pull request 16. Where two designs or texts compete, the owl version wins.

**Ported:** in this branch, changed where the owl code differs. **Already present:** pull request 17 had it. **Superseded:**
pull request 17 does it another way. **Not ported:** left out, with the reason. **Pending:** needs a file that another engineer
owns now.

| Result | Rows |
|---|---|
| Ported | 32 |
| Already present | 2 |
| Superseded | 4 |
| Not ported | 1 |
| Pending | 0 |

The 8 commits: `d3857c1` reconciliation, `5fff4e9` preview container, `1c1d38d` status, `a679454` CI and tenants,
`b098af2` gates and plans, `4563857` line endings, `ab75260` and `ecda632` landing page without an API.

## Backend

| Change (commit) | Result | Notes |
|---|---|---|
| `showcase.py`: `GET /api/showcase` and its screenshots (`d3857c1`) | Ported | Also returns the score, which the owl landing page's data has. A bare host in a finding's text is now hidden too, not only a full address |
| `config.py`: `SITEVERIQ_SHOWCASE`, off by default (`d3857c1`) | Ported | New here: `preflight` refuses it on a public deployment |
| `api.py`: routes, and `showcase` in `/api/health` (`d3857c1`) | Ported | |
| `api.py`: `GET /api/auth/session`, 200 with `null` when signed out (`d3857c1`) | Ported | |
| `tests/test_showcase.py`, 7 tests (`d3857c1`) | Ported | Extended for the score and the bare host |
| `test_tenancy.py`: six organizations in parallel (`a679454`) | Ported | Extended to the protection, comparison and dashboard routes. Fails when the run lookup skips the organization check (tried) |

## Preview, deployment and CI

| Change (commit) | Result | Notes |
|---|---|---|
| `Dockerfile` copies `web/public` (`5fff4e9`) | Already present | The same line, one place higher |
| `start.sh` removes injected keys from its own process (`5fff4e9`) | Ported | New test in `test_preview_mode.py`. It fails with the old script (tried). The local demo image uses the same script |
| `start.sh`: `SITEVERIQ_SHOWCASE=true`, health check requires it, product name (`d3857c1`) | Ported | Also in `scripts/local_preview.py`, which copies this script for Windows |
| `deploy/preview/README.md`: health answer (`d3857c1`) | Ported | |
| `.gitattributes`: `*.sh` (`4563857`) | Already present | |
| `.gitattributes`: `Dockerfile` (`4563857`) | Ported | Also `*.Dockerfile`, for `deploy/local/demo.Dockerfile` |
| `ci.yml`: WebKit job (`a679454`) | Ported | **Never run on this code.** WebKit is not installed in the container |
| `ci.yml`: JUnit files, kept for 30 days (`a679454`) | Ported | |
| `playwright.config.ts`: WebKit and iPhone projects, JUnit, showcase on (`a679454`, `d3857c1`) | Ported | `product.spec.ts` of the owl version was added to the WebKit list |

## Web

| Change (commit) | Result | Notes |
|---|---|---|
| `api.ts`: `ApiUnreachable`, a readable error in place of "HTTP 404" (`ecda632`) | Ported | Also for the owl version's own requests (assistant, schedules) and for the pages that showed a raw error (demo, new scan, scan, resend confirmation) |
| `api.ts`: `session`, `showcase` (`d3857c1`) | Ported | |
| `session.tsx`: status `unavailable` (`ecda632`) | Ported | |
| `session.tsx`: a late save no longer hides a newer change (`d3857c1`) | Ported | The bug was in the owl version: the test fails with its file |
| `session.tsx`: a partial server copy is not sent back (`d3857c1`) | Ported | Same |
| `Shell.tsx`: `/` goes to `/welcome` when signed out or when no API is deployed (`ab75260`, `ecda632`) | Ported | In the final form of `ecda632`: a failed or cancelled check stays where it is |
| `Shell.tsx`, `CommandPalette.tsx`, `Icon.tsx`, texts: Ctrl or ⌘ K (`d3857c1`) | Ported | It adds to the owl design and takes its colours. It lists the owl version's pages, and the demo page only in demo mode |
| `Demo.tsx`, `snapshot.ts`, text: live demo on the landing page (`d3857c1`) | Ported | Only the full record at the bottom. It asks for the live scan only where `/api/health` offers it, so other visitors cause no 404 |
| Live demo as the landing page's main demo (`d3857c1`) | Superseded | In the owl version the main demo is the owl's walk. It keeps the recorded scan, because only that holds the close-ups she points at |
| `globals.css`: sign-in, sign-up and team form fit 360 px in Arabic (`d3857c1`) | Ported | The owl version was 31 px too wide: the test fails with its file |
| `globals.css`: phone header, title in full width (`d3857c1`) | Ported | Layout only |
| `globals.css`: command palette (`d3857c1`) | Ported | The fade it refers to did not exist in pull request 16; it does now, and stops under reduced motion |
| `i18n.ts`: "Dark" without "forest glow" (`d3857c1`) | Ported | |
| `landing.spec.ts`: no API, cancelled check, readable sign-in error (`ab75260`, `ecda632`) | Ported | Uses the owl headline and opens the full record first |
| `landing.spec.ts` checks for the old headline "Prove every bug" | Superseded | The owl version has another headline |
| `reconcile.spec.ts`, 7 tests, including the wait for the palette's fade (`d3857c1`, `b098af2`) | Ported | The 360 px test also opens the assistant, dashboard, schedules and activity log |

## Documents and evidence

| Change (commit) | Result | Notes |
|---|---|---|
| `docs/release-gates.md` (`b098af2`) | Ported | Rewritten for this branch: local results, and no gate counted as passed |
| `docs/test-plans/payments-stripe-test-mode.md` (`b098af2`) | Ported | Unchanged. Not run |
| `docs/test-plans/ai-credentialed.md` (`b098af2`) | Ported | A step for the assistant was added. Not run |
| `docs/architecture.md`: live demo (`d3857c1`) | Ported | Adapted, with the meaning of the session states |
| `docs/evidence/ironeye/reconcile/`: write-up and 25 pictures (`d3857c1`, `5fff4e9`, `1c1d38d`, `b098af2`) | Ported | Marked as history: the pictures show the design before the owl |
| `PROJECT_STATUS.md`: CI runs and follow-up of pull request 16 (`1c1d38d`, `b098af2`) | Superseded | Pull request 17 rewrote the page. The record moved to the end of the evidence write-up |
| `PROJECT_STATUS.md`: milestone table and long section (`d3857c1`, `5fff4e9`) | Superseded | The write-up holds the same facts, and the text stays in Git history |
| `PROJECT_STATUS.md`: hosting status as of 19 December (`d3857c1`) | Not ported | It describes a Vercel project that was not checked again. The dated text is in the evidence write-up |

## Files that others own now

`orchestrator.py`, `worker/*`, `security_checks.py`, `vuln_tracker.py` and `rate_limit.py` were not touched. Pull request 16
does not change any of them, so nothing is pending.
