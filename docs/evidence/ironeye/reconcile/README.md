# IronEye reconciliation: #13 + #14 on the hardened preview branch

> **History, not the current branch.** This describes `claude/m8-ironeye-reconcile` (PR #16), whose UI was the one
> before the owl. It is kept unchanged as evidence. What of it lives on in the owl version is in
> [docs/reconciliation-matrix.md](../../../reconciliation-matrix.md); results for the owl version are in
> [docs/release-gates.md](../../../release-gates.md) and `PROJECT_STATUS.md`.

The supervisor's review of PR #14 (2026-12-10) asked for one reviewable branch that:
- starts from the preview branch (#11, `412cce7`) and keeps all nine hardening commits;
- ports #14's useful UI and preference-race fixes without reverting any control;
- documents conflicts and compares the two designs for the owner;
- passes full CI.

Branch `claude/m8-ironeye-reconcile` does this. The exact head SHA and CI run are recorded in `PROJECT_STATUS.md`.
Nothing is deployed, merged, spent or charged.

## Base
The branch starts from `claude/m7-ironeye` (#13, `2353a0e`). #13 already sits on `412cce7`, and its CI passed
there. All nine hardening commits are ancestors of this branch:
`6df993a`, `82c616e`, `3f96c4a`, `bb890f4`, `5c3c8dc`, `5c65380`, `a6aa851`, `eb83c38` and `412cce7`
(checked with `git merge-base --is-ancestor`).

#14 (`84c8fe3`) was **not** merged. It starts from `a2cafb9`, which is older than those nine commits, and touches
the same backend files in about 20 places. Its useful parts were ported by hand, each with a test.

## Ported from #14

| What | Where | Proof |
|---|---|---|
| **Preference race 1.** A save that finishes after a newer change no longer clears that change's "not yet saved" flag, so a reload can't revert it. | `web/lib/session.tsx` (taken from #14 as-is) | `reconcile.spec.ts`: the save is held in flight, a newer change is made, then the save completes. With the old file restored the test fails (`Expected "1", received null`) |
| **Preference race 2.** A partial or reordered server copy is adopted without being sent back, which could have overwritten a newer choice from another device. | same | `reconcile.spec.ts`: the session reply is replaced with a partial copy. With the old file restored the test fails ("echoed the server copy back") |
| **`GET /api/auth/session`.** 200 with `null` when signed out, so public pages make no 401 request. | `backend/siteveriq/api.py` | `test_showcase.py::test_session_endpoint_is_quiet_when_signed_out` |
| **Live demo API** (`/api/showcase`), adapted. It now returns the same shape as the committed landing snapshot, so one component shows either. | `backend/siteveriq/showcase.py`, `web/app/welcome/Demo.tsx` | `test_showcase.py` (7 tests), `reconcile.spec.ts` live-demo test. Details below |
| **Arabic sign-in/sign-up overflow at 360 px.** This bug existed on #13 too: 31 px. The card's width resolved against its own text. | `web/app/globals.css` (`.auth-main`, `.auth-card`, `.auth-form`) | `reconcile.spec.ts` checks EN and AR at 360, 390 and 430 px |
| **Ctrl/⌘K command palette.** WAI-ARIA combobox; focus returns on Escape. Hidden on phones, where it crowded the header. | `web/components/CommandPalette.tsx` | `reconcile.spec.ts`: keyboard open, filter, navigate, an action, focus return, axe on the dialog |
| **Phone header layout.** Brand and actions share the top row; the title gets the full width below. | `web/app/globals.css` (≤760 px) | Comparison screenshots below |

### Live demo: how #14's API and #13's snapshot were reconciled
- **Off by default.** Only `SITEVERIQ_SHOWCASE=true` turns it on. When off, both routes answer 404 and `/api/health`
  reports `showcase: false`. The preview container sets it, and its start-up health gate now also requires
  `showcase: true`. Nothing else sets it.
- **Synthetic only (new).** The recorded run must target an allowed private target, which is the built-in demo
  shop. A marker pointing at any other run answers 404. Removing the check makes `test_showcase_is_synthetic_only`
  fail (checked).
- **Nothing private.**
  - No e-mail addresses, organization or user ids, run ids, or submitted form values.
  - Paths only. This branch adds stripping of the origin from finding text: the e2e leak check found
    `post http://127.0.0.1:8100/checkout` in one finding's text.
  - Evidence keeps an allow-list of comparison fields.
- **Verified screenshots only.** A tampered file is not served, not counted as intact, and not offered as a finding's
  screenshot. Removing the hash check makes `test_showcase_screenshots_are_hash_checked_and_scoped` fail (checked).
- **No cross-tenant access.** Another organization's run and its artifacts stay 401 (signed out) and 404 (other
  tenant) through the normal API (`test_showcase_never_opens_another_tenant`).
- **The landing page** shows the committed export of a real run, which also works on web-only hosts with no API.
  When the API offers a live demo, the page shows that run instead, labelled "Live from this preview's seeded demo
  run", with screenshots served by `/api/showcase/artifacts/`.

## Not ported (left for the owner's choice)

| #14 feature | Why not here |
|---|---|
| `iron` palette, `#086a7e`/`#38d9ef` values, JetBrains Mono, split-screen sign-in, grouped sidebar with labels, overview scan strip, sticky step timeline beside findings | These are the visual direction itself, and #13 already has its own (`ironeye` palette, icon rail, run-page timeline). Mixing both would give neither. The screenshots below compare them side by side. |
| Renamed User-Agents, demo-shop strings and report file names (`ironeye-<id>.json`) | #13 keeps protocol identifiers and file names for compatibility. It renames only text people read. |
| `web/vercel.json`, `web/.env.example`, `deploy/api/Dockerfile`, `docs/deployment.md`, `scripts/local-stack.sh`, configurable e2e ports | Deployment preparation for a hosting choice the owner has not made yet. Nothing is deployed. |
| Pointer tilt on the landing lens | #13's lens animation already stops under reduced motion. Tilt is design taste, not a fix. |

## Conflicts and how they were resolved
- **Palette id.** #14 uses `iron`, #13 uses `ironeye`. This branch keeps `ironeye`, already stored by the #13 code and
  tests. Switching later needs a one-line migration in `prefs.py` sanitize.
- **Live demo source.** #14 reads from the API; #13 reads from a committed snapshot. Both are kept, under one
  response shape (see above).
- **Sign-out redirect.** Both branches fixed this race differently. #13's fix is kept: only a fresh visit goes to the
  landing page.
- **Hardening.** #14 lacks the nine commits. None of its changes were applied over them: every ported file was
  re-read against the hardened code. `session.tsx` and the showcase module touch no billing, domain or monitoring
  code.

## Found and fixed while reconciling
1. Arabic sign-in/sign-up overflow at 360 px, described above. It was present on #13.
2. **Team page invite form overflowed by 2 px** in Arabic at 360 px. This was found by #14's capture script run
   against this branch. Same cause as item 1: an `auto` grid column sized by its content. Fixed in `.auth-form`.
   Covered by a new test over every signed-in page at 360 px in Arabic.
3. Showcase finding text quoted the demo shop's full URL. Fixed, and covered in pytest and e2e.
4. The settings label "Dark (forest glow in Forest)" was left over from when Forest was the default palette. It now
   reads "Dark" / "داكن".

## Screenshot comparison
`compare/` has 24 side-by-side images: PR #14's committed screenshots (left) and this branch (right).
- **Method.** #14's own capture script (`web/scripts/capture.mjs` from `84c8fe3`) ran unchanged against this branch,
  with the same settings as #14's set: 1× scale, real Chromium, `isMobile` at phone widths, 844/900 px tall.
- **Coverage.** 360 and 1440 px, English dark and Arabic light; pages welcome, login, overview, run, monitoring and
  settings.
- **The data differs.** Each side uses its own seeded instance of the same synthetic demo shop, so dates and run
  durations differ.
- **The full sweep** has 112 screenshots at 360, 390, 1024 and 1440 px, English dark and Arabic light, across 14
  pages, for this branch. It reported **0** problems: no error status, no horizontal overflow, no console errors.
  The first run of that sweep found the Team page overflow (item 2).

## Functional evidence

| | #13 | #14 | This branch |
|---|---|---|---|
| Hardening commits | all 9 | none (base `a2cafb9`) | all 9 |
| Backend tests | 243 passed (CI) | 202 passed (owner's machine, per the PR) | 250 passed locally; CI 242 + 8 passed (run 50538039447 on `5fff4e9`) |
| Browser tests | 34 passed (CI) | 38 passed (owner's machine, per the PR) | 41 passed locally and in CI (run 50538039447 on `5fff4e9`) |
| Preference races | both present | both fixed | both fixed, with failing-first tests |
| Arabic auth overflow at 360 px | present (31 px) | fixed | fixed, with a test |
| Live demo | committed snapshot | API, default off | both, one shape, default off, synthetic only |
| Command palette | no | yes | yes (desktop and tablet) |

## Preview container check (2026-12-19)
The container in `deploy/preview/` was built from this branch and run locally with the password gate. Two fake
credentials (`ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`) were injected, together with `SITEVERIQ_AI_PROVIDER=anthropic`,
to test that they are removed.
- **Health:** `fixture_only: true, signup: false, ai: false, showcase: true`.
- **Without the password, or with a wrong one:** `401` on `/`, `/welcome`, `/api/health`, `/api/showcase` and the
  showcase screenshots. Every response carries `WWW-Authenticate` (realm "IronEye preview") and
  `X-Robots-Tag: noindex, nofollow`.
- **With the password:**
  - `/api/showcase` is live: 28 steps, 28/28 screenshots hash-verified, 8/8 seeded defects caught, 4 monitoring
    recommendations, and no addresses, emails, run IDs or org fields.
  - A run against `https://example.com` is refused (fixture-only), and sign-up is refused.
- **Landing page at 390 px through the gate:**
  - shows the live provenance ("28/28 screenshots verified"), caught 8/8, and the viewer image loads
  - no failed requests, no horizontal overflow
  - screenshot: `preview-live-demo-390.jpg`
- **Credentials:** none of the four service processes (start script, API, demo shop, web) holds either key.
- **Fixed in the process:**
  - `start.sh` used `unset`, which left the injected keys in the start script's own process environment (pid 1,
    readable in `/proc/1/environ`). It now re-runs itself without them.
  - The image lacked `web/public`, so the committed demo snapshot and its screenshots returned 404 before the live
    showcase loaded.

## Hosting status (checked on 2026-12-19, read-only)
- **Vercel.** The Vercel project linked to this repository builds the **web app only**. It has no environment
  variables, so there is no API behind it and no full stack. Every deployment except custom domains is behind Vercel
  Authentication: only signed-in members of the owner's Vercel team can open it. Password protection is off.
  Nothing there was changed by this work, and its pages could not be opened from this environment.
- **Full stack.** The only full-stack preview is the container in `deploy/preview/`. It runs fixture-only, behind
  its password gate, with sign-up closed, no AI or payment keys, and now the showcase on. It runs locally only and
  is not hosted anywhere.

## CI record of PR #16
Moved here from the `PROJECT_STATUS.md` of that branch, unchanged.

### CI
A commit cannot record its own CI result, so every run below is for an **earlier** commit than the one that adds
it. The run for the newest head is linked in a PR #16 comment. All runs: <https://github.com/3laasaber/siteveriq/actions?query=branch%3Aclaude%2Fm8-ironeye-reconcile>.

| Tested SHA | What changed in it | Run | backend | web |
|---|---|---|---|---|
| `5fff4e9` | last code change of the reconciliation (preview start script, Dockerfile) | [50538039447](https://github.com/3laasaber/siteveriq/actions/runs/50538039447) | unit 242 passed; browser E2E 8 passed | typecheck, build; 41 passed (Chromium, axe) |
| `1c1d38d` | docs only (`PROJECT_STATUS.md`, evidence README) | [50538698278](https://github.com/3laasaber/siteveriq/actions/runs/50538698278) | unit 242 passed; browser E2E 8 passed | typecheck, build; 41 passed |

The supervisor checked run 50538698278 on its own (PR #16 comment, 2026-12-20). The web job's artifact
`ui-e2e-results` was kept for 7 days at that time. From the next commit on, JUnit files are uploaded for 30 days
(see `docs/release-gates.md`). The `UnicodeEncodeError` tracebacks in the web log are the demo shop's seeded
checkout defect, which the scanner is expected to catch.

**Ancestry.** Checked with `git merge-base --is-ancestor <commit> 1c1d38d`, which succeeds for all eleven commits
below:
- the nine commits in `a2cafb9..412cce7`: `6df993a`, `82c616e`, `3f96c4a`, `bb890f4`, `5c3c8dc`, `5c65380`,
  `a6aa851`, `eb83c38`, `412cce7`
- `2353a0e` (#13)

GitHub's compare API reports `1c1d38d` as `ahead` by 4 and `behind` by 0 against `412cce7`, and `ahead` by 3 and
`behind` by 0 against `2353a0e`.

What CI does not cover:
- the preview container (checked locally only; see above)
- real iPhone Safari
- the live AI API
- Stripe's servers
- any hosted deployment

The Vercel project builds the web app only, with no API, behind Vercel Authentication. It is not the full stack.

### Supervisor follow-up (PR #16 comment, 2026-12-20)
- **Release-gate matrix.** `docs/release-gates.md`: each gate as pass (CI), local only, or unverified, with its
  tests and what is missing.
- **WebKit in CI.** New job: desktop Safari profile for the user-facing flows, iPhone profile for the phone
  layouts. It is WebKit on Linux, not a real iPhone.
- **Concurrent tenant regression.** `test_concurrent_tenants_never_see_each_others_data` runs six organizations
  in parallel. It was confirmed to fail when run lookups skip the organization check.
- **Per-test evidence.** CI now uploads JUnit artifacts.
- **Test plans only (not run):**
  - `docs/test-plans/payments-stripe-test-mode.md`
  - `docs/test-plans/ai-credentialed.md`

  Both need the owner's approval and credentials.
