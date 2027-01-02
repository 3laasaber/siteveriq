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
| The habits (`habits.py`) | What people take for granted on any site: see "What people take for granted" below |

Each account gets a share of the time and steps. What one of them leaves is used afterwards by whoever had not finished.

An order is followed step by step: a page that a sent form leads to is tested before anything else, so the scan reaches the
payment page. Tests that the time of one account did not reach are done by the next account on the same page.

## Goals: the model at the browser

Beside the tests, the model tries to reach each of its missions by itself, like a person would (`journey.py`). A person can add goals while
the scan runs, and those come first. Each goal has a browser session of its own:

1. **Observe.** The model gets the page as it is now, what is new on it, and what its earlier steps really did.
2. **Decide.** It answers with one step (click, type, choose, tick, send a form, go back, done, stuck, problem) and with what should happen.
3. **Act.** The code checks the step against the same limits as every test and performs it. A step that is not allowed is refused with the reason.
4. **Verify.** The code checks on the page whether the expectation came true, and tells the model.
5. **Adapt.** The next step starts from that. Three steps in a row that lead nowhere, or 14 steps, end the goal.

A goal counts as reached only when the words that the model names as proof are on the page. When the model gives no usable answer, the
goal ends and says so; no prepared step takes its place. Steps that reached a goal are remembered for the same page.

## Tests: the model picks, the code runs

In a test the model never gets a free command. It picks from a numbered list of tests that the code built for that page, so it cannot
leave the site, exceed the limits or press something the code calls destructive.

## Forms with rules of their own

A form that refuses ordinary data says nothing yet about the site. The agent reads the message ("Enter an amount, for example
48.20", "It cannot be in the future"), corrects the data and sends it again, at most twice. What the code cannot read is put to
the model, once per form; its answer is checked (no real addresses, passwords, cards or code) before it is typed.

Until a form has taken ordinary data, "the wrong value was refused" proves nothing, unless the message names that field. Such a
test ends as **not decided** and is counted in the report. This applies to approved local copies only: elsewhere no form is sent.

## The rules that a site writes about itself

A site often says what it promises: "Members are at least 16 years old", "at most three viewings at the same time", "between 9:00 and
17:00". `agent/house.py` reads such sentences, in English and Arabic: ages, amounts, numbers of things at once, opening hours, closed
days, and values that are confidential. Pages named "rules", "terms" and the like are read early.

- Each rule is tried on the forms it is about, with otherwise good data that breaks this one rule. Taking it is a problem.
- A value on a page that breaks a rule, or that the site calls confidential, is a problem too.
- The model may read up to three such pages in a scan. A rule of the model counts only if its sentence and its number stand on the page.
- A rule for one kind of account ("an agent can give ...") is tried only as that kind of account. Advertising ("save up to $30"), questions
  and words such as "usually" are not rules.

The report quotes the sentence. Tests that need several steps of this kind are in `agent/trials.py`, together with others that need more
than one action: a control pressed twice, a file beside every row, a calculator field by field, a list of one's own from which one entry is
taken out again. A rule is tried until the site has answered once; the same try in another language or account is left out.

## What must stay the same

Some faults show only when two places are compared. These checks need no model and no rule of the site (`tests/test_changes.py` has a wrong and
a right version of each):

| Checked | How a false claim is avoided |
|---|---|
| An amount that was changed and saved, in the lists that name the same record | Only the same record: by its address, or by its title when there is no link |
| A choice from the first step of an order, after the last step | Only an entry that is new in the list and that the steps named |
| Several lists, or a list of ticks, saved with one button | Something else in the same form was kept, so the form does store |
| The same times with the 12 and the 24 hour clock | Only when most times are the same in both |
| The state of a record in two languages | Only when two records have changed places |
| A total that leaves out a tax named above it | Not when the tax can also be part of the prices |
| The name of a test account on a page for visitors | Only beside words such as "on loan to" or "booked by" |

## What people take for granted

`habits.py` tries what no site writes down because everybody expects it. All of it is general: no check knows a site. Sending something happens
only on test sites and private addresses; a public site is only read.

| Checked | How a false claim is avoided |
|---|---|
| A table sorts in both directions; fast typing shows the last word's results; the last page of a list can be found too; one choice does not undo another | The order, or the result, is compared with the page's own entries |
| A field that was emptied stays empty; 0 is not lost; a change does not add a second entry; what "failed" is not stored | The form, or the list, is opened again. When the form was not taken the test says "unclear" |
| 2,5 is not 25; pounds are not kilograms; the last of three rows is imported | Three sends are compared with each other. A refusal is fine |
| PHOTO.JPG is taken like photo.jpg | Only when the same form takes the other name |
| A form works after a change of mind | Only when it works without the detour |
| Edit and delete can be reached without a mouse; the Tab key does not jump between two columns; what moves by itself can be stopped | Measured in the browser, 10 s for movement |
| Both languages name the same time; steps run in the direction of reading; "today" is not late | Only one differing time among several equal ones |
| A total does not grow when more rows are shown; a filter by month minds the year | Same page, same control |
| Nobody's address in a message to many; a hidden name stays hidden | The address is not the reader's own and not public; the name is looked for as a visitor |

Fields that appear only after a choice ("a part of one day" asks for the hours) are filled in as well. When a form answers that these days are
taken, all its days move by a week.

Three things keep such a scan honest and whole:

- **Two languages.** Pages that were read in one language are read once in the other, at most 16 of them. A test planned in one language is run in
  that language: when the site has switched meanwhile, the agent goes back with the site's own link first.
- **Once per person.** When a form can be used only once by each account, wrong values are tried first and somebody else of the same kind proves
  them. If nobody is left, what was taken has to stand on the site in a new session too, and not as a part of the example next to the field.
- **Our own mistakes.** An error in one of our checks costs that check, not the scan. The report counts them ("Checks that failed by
  themselves"); after more than five the scan ends as failed.

## Cases worked out from the site's own rules

Five sets of unseen sites have shown the limit of prepared checks: they cannot know that this museum gives its discount from ten *paying* visitors. So a
model that is strong enough reads what the site says about itself and writes cases for it (`agent/cases.py`): the sentence, the steps and what the last page
has to show. Code carries them out.

1. Every visitor first reads the site. Nothing is changed before the cases have run.
2. The model gets the sentences in which the site says how it works, and the pages with their controls. It writes up to eight cases per round.
3. Code refuses a case whose sentence does not stand on the site or whose account does not exist. Every step passes the same policy as all others: this site
   only, nothing destructive, invented people only.
4. When a control is not there, the model sees the page and writes the rest of the steps anew, at most three times. Otherwise the case ends as **not decided**.
5. The model compares the last page with the rule. "Wrong" needs words copied from the page. The case is then done again in a new session, or, when it can be
   done only once, its result is read again there. A second look by the model decides.

Only on approved local copies, and only with `SITEVERIQ_AGENT_CASES`, which is off for local models. **It has been tested with prepared answers in place of a
model, never with a real one.** Whether it finds more on unseen sites is not known: that needs calls that cost money.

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

A local model needs from seconds to minutes per answer. Questions go to a queue in the background, the ones that decide what happens
next before opinions about earlier results (`thinker.py`), and the browser keeps testing. Each answer is used as soon as it arrives. The report counts tests chosen by the model and tests run for coverage apart.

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

## Which AI

The person who starts a scan chooses among what the server has (`mode`):

| Mode | Who answers |
|---|---|
| `local` | A model on this computer or its private network. Free, nothing leaves it |
| `cloud` | A paid service, within the scan's own cost limit |
| `hybrid` | Understanding the site, goals and second looks go to the cloud model; the many small questions stay local. When one fails, the other does not take over |
| `none` | No AI: rules, browser and calculations. The report says so |

`POST /api/agent/check` asks a model two real questions, one with a picture, and reports what it did. A paid model can be tested only by the
operator. The report counts calls, tokens and cost for each model (`usage.ai_models`).

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SITEVERIQ_AGENT_PROVIDER` | `none` (local setup: `ollama`) | `none`, `ollama`, `openai` or `anthropic` |
| `SITEVERIQ_AGENT_SECOND_PROVIDER` | empty | A second one, so that a person can choose, or use both |
| `SITEVERIQ_OPENAI_URL`, `SITEVERIQ_OPENAI_MODEL` | OpenAI's address, empty | Any service with OpenAI's chat completions, also LM Studio, llama.cpp or vLLM on this computer |
| `SITEVERIQ_OPENAI_API_KEY` or `SITEVERIQ_OPENAI_API_KEY_FILE` | empty | Not needed for a service on this computer |
| `SITEVERIQ_OPENAI_PRICE_IN_PER_MTOK`, `SITEVERIQ_OPENAI_PRICE_OUT_PER_MTOK` | empty | Dollars per million tokens. A paid service is refused without them, because its cost could not be limited |
| `SITEVERIQ_AGENT_GOALS` | `1` | `0`: the model only picks tests |
| `SITEVERIQ_AGENT_MODEL` | `qwen3-vl:4b-instruct` | Must be able to read pictures, unless they are `off` |
| `SITEVERIQ_AGENT_VISION` | `first` with Ollama, `always` with Anthropic | When the model gets page pictures: `off`, `first` (understanding the site and second looks) or `always` (every page plan too) |
| `SITEVERIQ_AGENT_OPINIONS` | `0` with Ollama, `1` with Anthropic | Whether the model's opinions can become findings |
| `SITEVERIQ_AGENT_CASES` | `0` with Ollama, `3` with Anthropic | Rounds of cases that the model works out from the site's own rules |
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
