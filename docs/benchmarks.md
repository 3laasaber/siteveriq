# Benchmark results

Updated on 2 January 2027. This page only repeats measured results. The raw files are in [evidence/benchmarks](evidence/benchmarks).

**The release target is at least 90% recall and 95% precision on sites nobody has seen. The best blind result is 31% and 55%,
the latest one 4% and 25%, read by the developer. The release stays blocked.**

## What the words mean

- **Blind**: the code was frozen before anybody who improves the tester had read the site, its faults or a single result. Once that is read, every
  later result on the site is called "not blind" and says nothing about unknown sites.
- **Proven faults (recall)**: faults out of 12 for which at least one finding is right, decided against the source of the site by a separate AI
  agent that does not improve the tester ("the reader"). No person has checked these decisions; the raw files allow it. A matching keyword is not enough.
- **Precision**: right claims out of all distinct claims on the faulty site. A real problem that was not one of the 12 counts as right.
  Repeats and general remarks are left out.
- **Not confirmed**: the tester suspected something, could not repeat it, and said so. It is not counted as found.
- A scan that ends without a result, by an error or for lack of memory, is **invalid**. It is reported and never counted as completed.

## Fifth set: the newest blind result, without a model

An energy supplier, a survey maker, a museum (Arabic first) and travel expenses, 12 faults each, written by a separate AI agent that does not
improve the tester. Frozen code `dcfbea3`, limit 1,500 s, 4 processor cores, 16 GB. 8 of 8 scans valid, no browser restarted, cost $0.

**2 of 48. The 22 new kinds of checks that were written after the fourth set added almost nothing on sites nobody had read.**

| Site | Faults found, by keywords | Right, read by the developer | Findings that match no fault | The same on the repaired site | Tests run | Time | Peak memory |
|---|---|---|---|---|---|---|---|
| Energy | 0 of 12 | 0 | 2 | 2 | 63 / 61 | 343 s / 340 s | 1,677 MB |
| Surveys | 2 of 12 | 1 | 4 | 4 | 216 / 218 | 1,095 s / 1,102 s | 1,848 MB |
| Museum | 0 of 12 | 0 | 2 | 2 | 108 / 106 | 657 s / 657 s | 1,835 MB |
| Expenses | 2 of 12 | 1 | 3 | 3 | 90 / 86 | 434 s / 429 s | 1,962 MB |
| **All** | **4 of 48 (8%)** | **2 of 48 (4%)** | 11 | 11 | 948 | | |

- Two keyword matches were accidents: one finding matched a second fault with similar words. The reading was done by the developer, an AI coding agent,
  not by an independent reader.
- 3 of 12 distinct claims on the faulty sites were right (25%). The third is a real problem outside the 48: the keyboard focus cannot be seen on the
  pictures of the collection.
- Of the survey scans 7 and 1 planned tests were left when the time ended.
- With the local model it is being measured on the same frozen code with the same time limit. In the two sets before, the model added no fault.
- Why so little: nearly all of these faults break something that only this site says about itself ("a meter starts again at 00000", "free tickets do not
  count for the group discount", "a second approval above €500"). They ask for reading the rule, working out a case for it and knowing the right answer.
  General checks do not do that, and five sets have now shown that more of them do not change it.

## Fourth set: blind result, without and with the local model

A school, a parcel service, a city council (Arabic first) and a sales team, 12 faults each. Frozen code `974b1f2`, limit 1,200 s, 4 processor cores,
16 GB. 16 of 16 counted scans valid, cost $0.

**2 of 48, and the same 2 with and without the model.**

Without a model (every scan finished what it had planned):

| Site | Faults found, by keywords | Findings that match no fault | The same on the repaired site | Tests run | Time | Peak memory |
|---|---|---|---|---|---|---|
| School | 0 of 12 | 0 | 0 | 53 / 53 | 319 s / 320 s | 1,606 MB |
| Parcels | 0 of 12 | 2 | 2 | 51 / 51 | 369 s / 372 s | 1,653 MB |
| Council | 1 of 12 | 2 | 0 | 76 / 77 | 382 s / 408 s | 1,790 MB |
| Sales | 1 of 12 | 8 | 8 | 98 / 95 | 682 s / 658 s | 1,944 MB |
| **All** | **2 of 48 (4%)** | 12 | 10 | 554 | | |

With `qwen3-vl:4b-instruct` on the processor (every scan ended by the time limit):

| Site | Faults found, by keywords | Findings that match no fault | The same on the repaired site | Tests run | Questions to the model | Time | Peak memory |
|---|---|---|---|---|---|---|---|
| School | 0 of 12 | 1 | 1 | 53 / 53 | 36 / 38 | 1201 s / 1200 s | 1,697 MB |
| Parcels | 0 of 12 | 2 | 2 | 54 / 55 | 38 / 37 | 1200 s / 1200 s | 1,704 MB |
| Council | 1 of 12 | 2 | 0 | 84 / 88 | 45 / 38 | 1200 s / 1200 s | 1,873 MB |
| Sales | 1 of 12 | 8 | 6 | 68 / 72 | 23 / 42 | 1200 s / 1200 s | 2,012 MB |
| **All** | **2 of 48 (4%)** | 13 | 9 | 527 | 297 | | |

- These are keyword scores. No independent reader has judged them. Read by the developer, an AI coding agent, it is 3 of 48 without the model: the
  finding "'Damaged pavement' belongs to 'Old Quarter' but disappears" is a real fault that the keywords did not recognise. By the same reading 3 of 11
  distinct claims without the model were right.
- The model reached 2, 3, 1 and 0 of its goals on the faulty sites, and it found no fault that the rules had not found. For this size of model on a processor it adds
  no value, so it stays optional and is off at the start in the edition for one computer.
- During the scans with the model other programs of the developer ran on the same machine, one scan (council, repaired) was cut off and repeated,
  and the scans of the sales site ran later than the others.
  Times with the model are therefore upper values. The scans without it ran undisturbed.
- Why so little: most of these faults need an action that the tester did not try (sorting twice, a comma, a second unit, changing one's mind in a form),
  and forms with fields that appear later were never completed.

## Third set: the matched comparison, without and with the local model

A library, an estate agent, a gym and a help desk, 12 faults each, with correct behaviour that looks suspicious added on purpose. Frozen code
`7dd8e4b`, the same sites, the same limit of 1,200 s, the same machine (4 processor cores, 16 GB). 16 of 16 scans valid, cost $0.

**The local model found nothing that the scan without it had not found.** Both proved the same 4 of 48 faults, and in both about one claim in
three was right. Asking the model took 93% of the time, so every scan with it ran into the time limit.

Without a model (every scan finished what it had planned):

| Site | Proven faults (recall) | Claims that were right (precision) | False claims, repaired site | Not confirmed, faulty / repaired | Tests run | Time | Peak memory |
|---|---|---|---|---|---|---|---|
| Library | 1 of 12 | 2 of 5 | 3 | 0 / 0 | 48 / 47 | 220 s / 219 s | 1,677 MB |
| Estate agent | 1 of 12 | 2 of 10 | 7 | 4 / 3 | 79 / 79 | 543 s / 512 s | 1,813 MB |
| Gym | 1 of 12 | 1 of 1 | 0 | 0 / 0 | 56 / 56 | 248 s / 255 s | 1,773 MB |
| Help desk | 1 of 12 | 1 of 3 | 2 | 0 / 0 | 96 / 96 | 406 s / 404 s | 1,901 MB |
| **All** | **4 of 48 (8%)** | **6 of 19 (32%)** | 12 | | 557 | | |

With `qwen3-vl:4b-instruct` on the processor (every scan ended by the time limit):

| Site | Proven faults (recall) | Claims that were right (precision) | False claims, repaired site | Not confirmed, faulty / repaired | Tests run | Questions to the model | Time | Peak memory |
|---|---|---|---|---|---|---|---|---|
| Library | 1 of 12 | 2 of 6 | 3 | 1 / 0 | 51 / 50 | 34 / 39 | 1200 s / 1200 s | 1,662 MB |
| Estate agent | 1 of 12 | 2 of 9 | 6 | 3 / 2 | 74 / 75 | 33 / 35 | 1200 s / 1200 s | 1,766 MB |
| Gym | 1 of 12 | 1 of 1 | 0 | 0 / 0 | 58 / 56 | 38 / 38 | 1200 s / 1200 s | 1,638 MB |
| Help desk | 1 of 12 | 1 of 3 | 2 | 1 / 1 | 100 / 101 | 45 / 49 | 1200 s / 1200 s | 1,859 MB |
| **All** | **4 of 48 (8%)** | **6 of 19 (32%)** | 11 | | 565 | 311 | | |

- In the strictest reading it is 3 of 48 both times; one decision was close.
- One claim with the model could not be decided without a browser. It is left out.
- The tester raised a false alarm on one of the traps, on the library site, in all four scans of it.
- The result is far below the second set (31%). The sites are not equally difficult, so this does not show that the code became worse. It does
  show that **what was learned from earlier sites hardly carried over**.
- The container restarted after the fifth scan with the model. The three missing scans (gym repaired, help desk) were run afterwards. The gym scan
  that the restart had cut off, and one more that ran beside other tests, were thrown away unread by the developer. The reader noticed that
  a discarded scan had at least one finding which the counted one does not have: results of the same code vary.
- The memory is that of the scan and the browser, without the model.

## Second set: four unseen sites, without an AI model

Events, jobs, a kitchen shop and a depot, 12 faults each, written by a separate agent. Container with 4 processor cores and 16 GB, cost $0,
no question to a model. 16 of 16 scans valid, no time-out, no lack of memory.

Code `4bfe932`:

| Site | Proven faults (recall) | Claims that were right (precision) | Missed | False claims, repaired site | Not confirmed, faulty / repaired | Time, faulty / repaired | Peak memory | Ended by |
|---|---|---|---|---|---|---|---|---|
| Events | 3 of 12 (25%) | 3 of 3 (100%) | 9 | 0 | 0 / 0 | 385 s / 383 s | 1,746 MB | plan finished / plan finished |
| Jobs | 4 of 12 (33%) | 4 of 8 (50%) | 8 | 4 | 0 / 0 | 488 s / 518 s | 2,224 MB | plan finished / step limit |
| Kitchen | 2 of 12 (17%) | 3 of 7 (43%) | 10 | 3 | 1 / 1 | 861 s / 766 s | 2,143 MB | step limit / step limit |
| Depot | 5 of 12 (42%) | 5 of 12 (42%) | 7 | 7 | 1 / 1 | 278 s / 291 s | 2,007 MB | plan finished / plan finished |
| **All** | **14 of 48 (29%)** | **15 of 30 (50%)** | 34 | 14 | 2 / 2 | | | |

Code `e2fee40`:

| Site | Proven faults (recall) | Claims that were right (precision) | Missed | False claims, repaired site | Not confirmed, faulty / repaired | Time, faulty / repaired | Peak memory | Ended by |
|---|---|---|---|---|---|---|---|---|
| Events | 3 of 12 (25%) | 3 of 4 (75%) | 9 | 1 | 0 / 0 | 427 s / 421 s | 1,749 MB | plan finished / plan finished |
| Jobs | 4 of 12 (33%) | 4 of 8 (50%) | 8 | 4 | 0 / 0 | 482 s / 537 s | 2,175 MB | plan finished / plan finished |
| Kitchen | 2 of 12 (17%) | 3 of 7 (43%) | 10 | 3 | 1 / 1 | 930 s / 833 s | 2,172 MB | step limit / step limit |
| Depot | 6 of 12 (50%) | 6 of 10 (60%) | 6 | 4 | 1 / 1 | 299 s / 292 s | 1,949 MB | plan finished / plan finished |
| **All** | **15 of 48 (31%)** | **16 of 29 (55%)** | 33 | 12 | 2 / 2 | | | |

The keyword score of the same runs was 17 and 20 of 48. 4 and 5 of these hits were for a wrong reason, so the keyword score is too
high and must not be quoted as recall.

The reader found one real problem that is not among the 12, on the kitchen site, faulty and repaired.

## First set: four unseen sites, with and without the local model

These runs are weaker evidence: keyword score, two different versions of the code, and one invalid run. **They are not a matched comparison**
of "with" and "without" AI.

| Site | With the local model, `ee42aa5` | Without a model, `c411eb1` |
|---|---|---|
| Clinic | 2 of 12, 36 questions, 1,206 s | Not blind |
| Rental | 1 of 12, 20 questions, 799 s | 1 of 12, 219 s |
| Forum | 2 of 12, 36 questions, 1,239 s | 2 of 12, 439 s |
| Finance | **Invalid, out of memory.** Repeated unread with `83860b0`: 2 of 12, 16 questions, 896 s; read by the developer 1 of 12 | 2 of 12, 393 s |

One of four scans with the model was invalid. The cause and its repair are in `PROJECT_STATUS.md`, "Memory of the local model".

## Not blind

After the faults had been read and general rules were written for their kinds, without a model:

| Sites | Result | Measured by |
|---|---|---|
| Clinic, rental, forum | 36 of 36, no false claim on the repaired sites | The developer, an AI coding agent |
| Finance (`830dc30`) | 10 of 12, no false claim on the repaired site | The developer, an AI coding agent |
| Second set (`2b8741b`) | 25 of 48, one false claim on the repaired sites, repaired since | Keywords |
| Third set (`09c034f`) | 32 of 48, one claim on the repaired sites that matches no fault | Keywords |
| Fourth set (`86ca224`, the school `dcfbea3`) | 25 of 48, no claim on the repaired sites | Keywords |
| Fifth set (`cbc444e`, the expenses `f86f793`) | 4 of 48: **no rule was written for its faults**. Only false alarms were repaired, from 11 on the repaired sites to 1, and that one is a real problem (the keyboard focus cannot be seen) | Keywords |

**Reading a site and writing rules for it works. It did not make the tester better on the next unknown site**: 14, 15, 4, 2 and 4 of 48 by keywords.

## Goals pursued by the local model

One scan each of the shop that the agent was developed on, so **not blind**, with `qwen3-vl:4b-instruct` on 4 processor cores, limit 1,200 s, cost $0.
A goal counted as reached when words that were not on the page at the start proved it. **That rule was too weak** (see below) and was replaced in
`2247803`: code now looks for the state itself. The numbers have to be measured again.

| Code | Goals reached | Questions | Tokens in / out | Time | Peak memory | Not reached |
|---|---|---|---|---|---|---|
| `c96e4c9` | 1 of 3 | 31 | 33,648 / 3,048 | 968 s | 2,211 MB | Walked in circles in the bag; invented discount codes. Two more goals were never tried and 232 s were not used |
| `115db12` | 4 of 5 | 38 | 30,552 / 3,575 | 1,200 s | 2,113 MB | The discount code: it kept moving between an empty bag and the list of products |

One of the four is weak: "Navigate to the bag and view items" was accepted with the words "Your bag is empty". The memory is that of the browser and
the scan, without the model.

## Open

- A sixth set of unseen sites. The fifth has been read, so later results on it are not blind.
- A model that can read a rule and work out a case for it. The small local one cannot. A larger one in the cloud was never tried, because that costs money
  and needs the owner's approval.
- The limit of 256 MB for stored prompts has not been shown to hold over repeated long runs.
- Cloud and mixed modes were not measured. They cost money and need the owner's approval.

## How to repeat

```
cd backend
python -m labs.bench events jobs kitchen depot --without-ai --jobs 2 --seconds 1200 --out results
```
