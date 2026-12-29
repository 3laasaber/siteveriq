# Live scan contract (API ↔ web)

All routes need a signed-in member of the run's organization; another organization gets 404. A run that is not
running answers 409 on `live`, `control` and `input`.

## `GET /api/runs/{id}/live` (server-sent events, one JSON object per `data:` line)

Every event has `type`, `at` (unix seconds) and, except `hello`, `ping`, `denied`, `seq`. A viewer who joins later
first receives `hello`, then the kept history (plan, mission, action, thinking, suspect, finding, note), then the open tabs and the last picture.

| type | fields |
|---|---|
| `hello` | `state` |
| `frame` | `url` (the page in the picture), `jpeg` (base64; the page as Chromium painted it, 1280×800 scaled). Only sent when the page changes |
| `cursor` | `kind` move/down/up, `x`, `y` as fractions of the picture. The real pointer; headless Chromium does not draw one, so the web app does |
| `tabs` | `tabs` [{title, url without its values}], `active`: the browser's open tabs and which one is in the picture. Sent again to a viewer who joins later. At most 5, all on the scanned site; opening an address closes the others |
| `target` | `box` {x,y,w,h} fractions: the element about to be used |
| `thinking` | `about` (understand, step, page, form, judge, review, access, next), `model`, `phase` start/done, `seconds` |
| `plan` | `site` {type, purpose}, `missions` [Mission] |
| `mission` | a Mission that changed. `by: "person"` when somebody added it; `goal` {reached, steps, by (which account), result} once the model tries to reach it |
| `action` | `step`, `phase` start/done, `test` (true for a whole test, whose clicks and typing follow as actions of their own), `kind`, `label`, `reason`, `expect`, `value` (test data; never a password), `ok`, `observed`, `mission` (id), `goal` (true for a step towards a goal) |
| `net` | one request of the page: `method`, `url` (without its values), `status`, `kind`, `ms`. At most 20 a second together with `console` |
| `console` | `text`: an error the page itself reported |
| `use` | about every 3 seconds: `calls`, `tokens`, `cost_usd` of the AI, `memory_mb` of the browser |
| `suspect` | `id`, `title`, `expected`, `observed`, `status` suspected/checking/confirmed/rejected, `severity`, `reason` |
| `finding` | `fingerprint`, `severity`, `kind`, `text` {en,ar:{title,detail}}, `step` |
| `state` | `state` running/paused/user_control: the browser has really reached that state |
| `wanted` | `state` requested but maybe not reached yet (show "pausing…") |
| `note` | `text` |
| `ping` | every 2 s without other events; `quiet_s` seconds since the worker last sent anything |
| `end` | `status` · `denied`: the viewer lost access |

Mission: `{id, title, why, status: pending|running|passed|problem|blocked|skipped, result, page}`.

A silent page is normal while the model thinks (`thinking` phase start without done). The feed is *stalled* when no
event at all, `ping` included, arrives for 6 seconds: show "disconnected" and reconnect.

## Control

- `POST /control` `{action: pause|resume|takeover|release}` → `{wanted, state, mine}`; 409 when another person holds control.
- `POST /guide` `{goal}` or `{skip: "test"|"goal"}`: a further goal for the agent (at most 5 in one scan) or something to leave out. It changes
  what is tried, never what is allowed. 409 when the scan has no AI to listen.
- `POST /input` `{kind: click|move|text|key|scroll|back|tab|close_tab, x, y, text, key, dy, tab}`; only for the person in control, only in state
  `user_control`. Keys: Enter, Escape, Tab, Backspace, Delete, arrows, Home, End, PageUp, PageDown, Space.
- Stop is the existing `POST /cancel`. Pauses of more than 15 minutes in total stop the run (`paused_too_long`). Time under a
  person's control uses up the run's own time; when it is gone, control ends with the note `control_limit`.
- `note` `live_read_only`: the browser stopped a request that would have changed a live site.

## Recording

`GET /api/runs/{id}/recording` (after the run, when `run.recording` is true): NDJSON of the same events, at most four
pictures a second. Must be labelled as a recording, never as live. Past 40 MB only the 25 seconds before each problem keep their
pictures, up to 120 MB; the other events are always kept.

`GET /api/runs/{id}/clip/{fingerprint}` (after the run): `{again_at, events}`, the part of the recording in which this problem was
found and, from `again_at` on, repeated. 404 when there is none. A finding's `evidence.spot` is its place on a picture (fractions).

## Run detail additions (`GET /api/runs/{id}`)

- `live` `{state}` while running, else null; `recording` boolean
- `planner` can be `agent`
- `agent` (null for other planners): `{model: {provider, name}, site: {type, purpose}, missions: [Mission],
  map: {nodes: [{id, url, title, shot, visits, tests, problems}], edges: [{from, to, label}]},
  suspects: [{id, title, expected, observed, status, severity, reason}]}`
- a finding's `evidence.proof`: `measured` (a fixed check computed it), `reproduced` (seen again in a fresh session) or
  `ai_reviewed` (judged by the model, seen again, and confirmed on a second look). Suspects that were not confirmed are
  not findings and do not affect the score.

## Starting an agent scan (`POST /api/runs`)

`planner: "agent"`, `lang: en|ar` (language of the texts the model writes), `goal` (optional, ≤300 characters: what the
owner cares about most), `accounts` (optional, ≤4): `[{role, username, password, login_url?}]`. Passwords are kept in
memory for this run only: never stored, logged, streamed or sent to the model. `GET /api/config` → `agent:
{available, provider, model, local, reason, max_seconds, max_steps}`. `usage.ai_calls_saved` counts the questions answered from memory.
More: [agent.md](agent.md).
