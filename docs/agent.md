# The autonomous agent

Start a scan with `planner: "agent"`. Code: `backend/siteveriq/agent/`.

## Who does what

| Part | Decides |
|---|---|
| The model (`brain.py`, `model.py`) | What the site is for, the missions, which tests matter on each page, the test data, whether a result makes sense, whether two customers' pages should be separate |
| The code (`runner.py`, `actions.py`) | What is allowed, every click and key press, the order when the model has not answered yet, all limits |
| The oracles (`oracles.py`) | Whether a result is wrong, where it can be calculated: search, filters, sorting, pages, sums, discounts, saved data, chosen options |
| The outcomes (`outcomes.py`) | Whether what the page shows afterwards keeps to the page's own rules: limits it names, periods already booked, a discount from a certain length, extras taken out again, a declined card, votes, hidden data, public answers with secret fields |
| The facts (`facts.py`) | Whether two places agree: every row of a table is compared with the page it opens, column by column, also after something was changed. It knows nothing about the kind of site |
| The inputs (`inputs.py`) | What a field takes: from its name, its example, and the message with which the site refused the last try |
| The rules (`rules.py`) | Whether a form keeps what it says beside its fields: a shortest length, a repeated e-mail or password, a choice that is required |
| The flows (`flows.py`) | Whether pages agree along a way: a total that changes before paying, a step that forgets what was typed, a basket that loses lines, a change that is only announced |

Each account gets a share of the time and steps. What one of them leaves is used afterwards by whoever had not finished.

An order is followed step by step: a page that a sent form leads to is tested before anything else, so the scan reaches the
payment page. Tests that the time of one account did not reach are done by the next account on the same page.

The model never gets a free command. It picks from a numbered list of tests that the code built for that page, so it cannot
leave the site, exceed the limits or press something the code calls destructive.

## Forms with rules of their own

A form that refuses ordinary data says nothing yet about the site. The agent reads the message ("Enter an amount, for example
48.20", "It cannot be in the future"), corrects the data and sends it again, at most twice. What the code cannot read is put to
the model, once per form; its answer is checked (no real addresses, passwords, cards or code) before it is typed.

Until a form has taken ordinary data, "the wrong value was refused" proves nothing, unless the message names that field. Such a
test ends as **not decided** and is counted in the report. This applies to approved local copies only: elsewhere no form is sent.

## How a problem becomes a finding

1. A test or the model raises a suspicion.
2. The agent opens a **new** browser session and repeats the steps. If that fails, it tries once more after the changes made
   earlier in the scan, such as a filled cart.
3. Only a problem that shows again becomes a finding. The others are listed as unconfirmed suspicions and do not touch the score.

`evidence.proof` says how it was proven: `measured` (read from the page), `reproduced` (repeated in a new session) or
`ai_reviewed` (a judgement by the model, with a quote that the code found on the page).

A problem that only a local model believes in, without a measurement, is never a finding: small models often call normal
behaviour a fault and then agree with themselves. It is listed as an opinion to look at. `SITEVERIQ_AGENT_OPINIONS=1` (the
default with Anthropic) lets such opinions count after a second look.

## The browser does not wait for the model

A local model needs from seconds to minutes per answer. Questions go to a queue in the background, and the browser keeps
testing. Each answer is used as soon as it arrives. The report counts tests chosen by the model and tests run for coverage apart.

## What it learns

- **Per organization** (`agent_memory`): plans, results that were fine and reviewed answers. They are reused while the page
  has the same structure and nearly the same text, at most five times, and only for the same model, language and goal. Stored
  as hashes and short plans, never page text, except the invented form data that a site accepted: it is typed again next time,
  with dates kept as a distance from today. Deleting a domain deletes its memory.
- **Across customers** (`agent_skill`): two numbers per kind of test, how often it ran and how often it found something. No
  site, page or customer is recorded. Kinds that find more run earlier.

Every test still runs in every scan. Only the questions to the model are saved. The model itself is not trained.

## Limits

- On a site that is not an approved local copy, forms are not sent, test accounts are refused, and the browser itself stops every
  request that could change something, also while a person controls it.
- Test accounts are given per scan, held in memory, never stored, logged, streamed or sent to the model.
- A page that freezes the browser costs that page: the browser is started again, twice at most, and the report names the page. A
  site that always does it ends as a failed scan.
- When time or steps end before the planned tests do, the scan says so instead of "every planned test was done".
- Steps, seconds, tokens and cost have hard limits outside the model. Pause, stop and taking over work during the scan.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SITEVERIQ_AGENT_PROVIDER` | `none` (local setup: `ollama`) | `none`, `ollama` or `anthropic` |
| `SITEVERIQ_AGENT_MODEL` | `qwen3-vl:4b-instruct` | Must be able to read pictures, unless they are `off` |
| `SITEVERIQ_AGENT_VISION` | `first` with Ollama, `always` with Anthropic | When the model gets page pictures: `off`, `first` (understanding the site and second looks) or `always` (every page plan too) |
| `SITEVERIQ_AGENT_OPINIONS` | `0` with Ollama, `1` with Anthropic | Whether the model's opinions can become findings |
| `SITEVERIQ_AGENT_MAX_SECONDS` | `3600` | Longest scan |
| `SITEVERIQ_AGENT_MAX_STEPS` | `400` | Most steps in one scan |

The plan has its own limits for a scan led by the AI: trial 120 steps and 15 minutes, Starter 200 and 20, Pro 300 and 25.
The server applies the stricter of the plan's and the operator's limits. On an installation of your own, raise the trial's with
`SITEVERIQ_TRIAL_AGENT_STEPS` and `SITEVERIQ_TRIAL_AGENT_SECONDS`. Every agent scan counts as one scan of the plan, and its
model cost counts against the plan's AI budget.

Paused time does not use up a scan's time, up to 15 minutes in the whole scan. Time under a person's control does.

## Measuring it

`python -m labs.bench store lms admin saas roles --out DIR` scans five synthetic sites with known defects. The agent is never
told what they are. Scoring uses keywords, and findings that match no known defect are listed for a person to judge.
Add `--without-ai` to measure what is found with no model. The first runs on the learning, administration, task board and
client portal labs were blind. The agent was then improved from what it had missed there, so later results on these five
sites are not blind. The numbers are in [PROJECT_STATUS.md](../PROJECT_STATUS.md), "Agent benchmark".
