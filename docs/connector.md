# The connector: a small program on the customer's server

It keeps looking at one site while nobody is there: no dashboard open, no laptop, no scan. It is separate from the local
runner ([local-runner.md](local-runner.md)), which runs scans with a browser. The connector has no browser and no AI model.

Code: `backend/siteveriq/connector/` (the program, Python's standard library only), `backend/siteveriq/connector_api.py`
(IronEye's side), `deploy/connector/` (container), `web/app/monitoring/server/` (setup and its page).
[دليل الربط بالعربية](connector-ar.md)

## Alone, without IronEye's server

Leave `IRONEYE_SERVER` empty, and the connector needs no account, no code and no server of ours. It looks, counts and keeps the last
2,000 events in its own folder, also over a restart. Nobody is told: a person reads them on that machine with
`docker compose exec connector python -m ironeye_connector history`. Changes are off, because nobody could approve them. Set the
address later and `enrol`, and it joins and keeps its history. `tests/test_connector_container.py` runs it in a network that has no
way out, kills it during an outage, and finds the outage once in its history.

It works while the machine that it runs on is on. A computer that is switched off watches nothing.

## What runs where

| Place | Runs there | Secrets there |
|---|---|---|
| Customer's server | The connector: looks, counts, keeps unsent messages, carries out approved changes | Its own token for IronEye (file readable only by it). The provider's token, in a file that the customer puts there |
| Customer's computer, optional | The local runner: scans with a real browser, and the local AI model | Its own pairing token |
| IronEye's server | Accounts, proof of ownership, approvals, reports, alerts, mails | Only hashes of the connectors' tokens and codes. Never the provider's token of a connector |
| Provider at the edge (Cloudflare) | The header rules themselves | – |

## Who trusts whom

```mermaid
flowchart LR
  subgraph C[Customer's server]
    K[Connector<br>no open port, not root, read-only container]
    F[(State, 0600)]
    T[/Provider's token file/]
    H[Health page of the application]
    L[Local rules: mode, allowed headers, STOP file]
  end
  subgraph I[IronEye]
    A[API]
    D[(Approvals, events, hashes)]
    P[Owner or admin]
  end
  E[Provider's API]
  S[Public site]
  K -- "HTTPS, begun here:<br>states and numbers" --> A
  A -- "answer: settings within limits,<br>approved header by name, take back" --> K
  P --> A --> D
  K -- "one GET per look" --> S
  K --> H
  K -- "one rule, own mark" --> E
  T --> K
  L -- "narrows every order" --> K
  F <--> K
```

- Nothing connects to the connector. It cannot be told a command, a path or an address. It knows four header names with fixed
  values. An order outside the local rules is refused on the customer's server, also if IronEye itself were in the wrong hands.
- It sends: whether each thing is well, status codes, times, two counters, days of the certificate, values of six security
  headers, phases of its own changes. It never sends page contents, the health page, logs, cookies or a token.
- An enrolment code works once, for 10 minutes, for one organization and one proved site. The token is replaced every 30 days;
  the old one ends when the new one is first used. Every message carries a growing number, so a copy is refused.
- When the proof of ownership ends, it may go on watching and take changes back, and gets no new order.

## When something is told

Every interval (60 s) it looks. A problem is told after 3 bad looks in a row and is over after 2 good ones; the same
problem is not told again within 15 minutes of its end. All four can be set within limits. The share of failed requests needs
50 requests. Less is "not known", and so is everything when the program has been silent for three intervals.

The page shows three statements that never stand for each other: the program runs, the provider is connected, a change is in
place and checked. None of them is called "protected".

## Changes

`monitor` only looks, `propose` also says which header would help, `guard` carries out what a person approved.

**`guard` is for the closed test only.** This version refuses a provider address outside a private network, so it cannot write to
a real Cloudflare account. It has never been tried on one.

```mermaid
stateDiagram-v2
  [*] --> queued: approved
  queued --> refused: not allowed here, site not well, customer's own rule, too old
  queued --> applying: written down, then sent
  applying --> verifying: rule found by its mark
  applying --> not_applied: no trace of it
  verifying --> active: header seen twice, pages answer as before
  verifying --> undoing: pages changed, or no effect
  active --> undoing: taken back, site down within an hour, removed
  active --> changed: somebody edited or removed the rule
  not_applied --> undoing: it arrived late after all
  undoing --> undone: rule gone
  undoing --> undoing: provider does not answer, told once, tried at every look
  undoing --> changed: somebody edited the rule
```

Each step is saved before it is done. After a crash or a lost answer the connector looks for the rule with its own mark instead
of repeating the call. It never edits or deletes a rule without that mark, nor its own after somebody changed it.

**The gap of auto defense after a restart** ([auto-defense.md](auto-defense.md)): there the provider's token is only in
IronEye's memory, so after a restart it must be typed in again before a change can be taken back. Here the token is a file that
the customer owns (a Docker or Kubernetes secret, or a file from their vault). It is read for each use, so a new token takes effect at
once, and taking back goes on after every restart without anybody typing.

## What goes on when something is off

| Off | Goes on | Stops |
|---|---|---|
| Customer's laptop, browser tabs, scans | Everything here | – |
| IronEye | Watching, taking a change back that failed its check, `stop-changes`, `undo` | Mails and the page, until it is back. Then every message arrives once |
| The connector or its server | Rules that are in place stay at the provider | Watching. IronEye says "silent" after three intervals and a minute, and mails once. An outage of the site is then seen only by IronEye's own monitoring from outside, if that is switched on |
| The provider's API | Watching, and the rules that are in place | New changes and taking back. The incident stays open and is tried again at every look |

## Which way fits

| Hosting | Way |
|---|---|
| Own server or VPS with Docker | This connector, and IronEye's monitoring from outside beside it: one alone does not notice its own end |
| Managed or static hosting, no server access | IronEye's monitoring from outside: address, certificate, DNS, headers. It cannot see the application's health or error rate |
| Site behind Cloudflare | One of the two, and auto defense with a token for that zone only, which has so far only been tried against a stand-in. No DNS change and no global key is needed |

A script in the page cannot protect the server behind it, so none is offered.

## For operators

| Want | Do (in `deploy/connector`) |
|---|---|
| Install | `docker compose build`, `docker compose run --rm connector enrol`, `docker compose up -d` |
| See what it knows | `docker compose exec connector python -m ironeye_connector status` |
| **Emergency: no more changes** | `docker compose exec connector python -m ironeye_connector stop-changes` (works without IronEye; `allow-changes` lifts it) |
| Take all its changes back | the same with `undo` |
| Upgrade | `git pull`, `docker compose build`, `docker compose up -d`. The state stays in its volume |
| Disconnect | Button in IronEye, or the same with `leave`. It takes its changes back and then does nothing |
| Uninstall | Disconnect, wait until the log says "Removed", `docker compose down -v` |
| Back up | Not needed. An older copy of the state is noticed by its number; a lost one needs a new code |
| IronEye shows "silent" | `docker compose ps`, `docker compose logs --tail 50`. Watching goes on without IronEye; up to 500 messages are kept, and how many were lost is told |
| A change cannot be taken back | Look whether the token file is valid. By hand: delete the provider's rule whose description begins with "IronEye" |

## What it costs

Measured on 2 January 2027 in the delivered container with its limits, in monitor mode with a health page, next to other work on a
4-core x86-64 machine. One run.

| | Look every 60 s (10 min) | Look every 30 s (5 min) |
|---|---|---|
| Processor, share of one core | 0.85 % | 0.99 % |
| Memory of the container | 15 MB | 15 MB |
| Highest memory since its start | 34 MB | 34 MB |
| Sent, a day | 4.3 MB | 8.3 MB |
| Received, a day | 3.0 MB | 5.8 MB |

Disk: 70 MB for the image, 6 KB of state, at most 3 MB of logs. Looking twice as often hardly changes the processor's share, because
most of it is Docker's own health check, which starts a second Python once a minute. While a change is being made and checked it looks every 5 seconds; that was not measured apart.

The traffic per day is extended from those minutes, without encryption, and for a very small page. A larger front page
adds its size (at most 64 KB are read) to each look: up to 95 MB a day at 60 s. A server that is already there has no further cost. Renting one only for this is
a price of the hosting company, not measured here.

## What was tested, and what was not

| State | What |
|---|---|
| Tested, real HTTP, provider stand-in (`tests/test_connector.py`) | Lost header to approved change and back, a change that breaks the site, one without effect, restart between change and check, lost answer and late arrival, wrong provider token while taking back, somebody else's edit, customer's own rule, clean control with no message and no write, outage without the dashboard with every message once, silence, removal, orders outside the local rules, codes, copies of messages, token change, other organizations, no proof |
| Tested in its container with real time (`tests/test_connector_container.py`, CI job `connector`) | Join, dashboard gone, header lost, container killed and started, one alert, approval, check, removal takes the rule back; not root, read-only, no port, no Docker socket |
| Tested in a browser (`web/e2e/server.spec.ts`) | Setup to removal with the real program, in English, and the pages in Arabic on a phone |
| Simulated | The provider (`labs/edge.py`) |
| Not available | A published image, signed upgrades, other providers, logs or traffic of the edge, arm64 was not built |
| Not verified | Real Cloudflare, a real customer's server, weeks of running |
