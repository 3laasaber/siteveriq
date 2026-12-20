# IronEye redesign: evidence (issue #12)

All captures are from production builds (`next build` + `next start`) in the development container, using
Chromium through Playwright. They are **not** from a real iPhone or a public host. Nothing is deployed.

## Screenshots
- `before/`: branch `claude/m6-preview-staging`, the preview container, through its password gate.
- `after/`: branch `claude/m7-ironeye`, the local stack (API + demo shop + web), seeded by `siteveriq.demo_seed`.

Each file is named `<lang>-<width>-<page>.jpg`. Captures were taken at device scale factor 2 with reduced motion:
- English at 360, 390, 430 and 1440 px
- Arabic at 390 and 1440 px
- pages: sign-in, overview, run evidence, monitor, billing, plus `/welcome` (new) in `after/`

The demo data is synthetic, but each set comes from its own seeded instance. Timestamps and run ids therefore differ
between before and after.

## Recordings
`recordings/en-390-welcome.webm` and `recordings/ar-1440-welcome.webm` each record one real session:
1. scroll the landing story from top to bottom;
2. click through six steps of the live demo timeline, which swaps the screenshot and findings in the evidence
   viewer.

Script: a Playwright `recordVideo` context, with no edits.

## Performance (390×844, cold cache, 4× CPU throttle, 150 ms latency, 1.6 Mbps down; median of 3)

| Page | Before: LCP | Before: CLS | Before: JS | After: LCP | After: CLS | After: JS |
|---|---|---|---|---|---|---|
| `/welcome` (new landing) | — | — | — | 1952 ms | 0 | 178 KB |
| `/login` | 1948 ms | 0 | 163 KB | 1808 ms | 0 | 179 KB |
| `/` overview (signed in) | 684 ms | 0.003 | 169 KB | 508 ms | 0.003 | 173 KB |
| `/runs/<id>` evidence | 872 ms | 0.010 | 172 KB | 504 ms | 0.009 | 178 KB |

How to read this table:
- **JS** is the compressed transfer size of script resources. The landing's lens and scroll story use CSS 3D and
  layered SVG, not a WebGL library. Shared JavaScript grew by about 6–16 KB for the timeline, the viewer and the
  landing chapters.
- **LCP** is the last `largest-contentful-paint` entry. Signed-in pages render on the client, so their LCP can be
  an early heading rather than the data. Treat these numbers as a check for regressions, not a Lighthouse score.
- **"Before" differs** in two ways: it ran behind the preview's Basic-auth gate inside the container, and on a
  different seeded run. The LCP differences are within what those differences and run-to-run noise can explain.
  They are **not** claimed as a speed-up.

## Accessibility (axe, WCAG 2 A/AA rules)
`web/e2e/landing.spec.ts` checks:
- `/welcome` in light English and dark Arabic: no axe violations
- no horizontal overflow at 360, 390 and 430 px
- that the lens stops with reduced motion
- that the demo timeline works from the keyboard (arrows, Home/End, RTL-aware)

`design.spec.ts` runs axe on the IronEye palette in light, dark and OLED.

## Reference site
The issue asked for Bataa (bataa.app) to be inspected, not copied. It could not be reached from this environment:
- the network proxy answered `403 Forbidden (no rule or network setting allows this host)`;
- a direct fetch failed with `getaddrinfo ENOTFOUND bataa.app`.

Nothing in this redesign is based on it. No comparison with it is claimed.
