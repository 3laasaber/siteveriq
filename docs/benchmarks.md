# Benchmark results

Updated on 29 December 2026. This page only repeats measured results. The raw files are in [evidence/benchmarks](evidence/benchmarks).

**The release target is at least 90% recall and 95% precision on sites nobody has seen. The best blind result is 31% and 55%.
The release stays blocked.**

## What the words mean

- **Blind**: the code was frozen before anybody who improves the tester had read the site, its faults or a single result. Once that is read, every
  later result on the site is called "not blind" and says nothing about unknown sites.
- **Proven faults (recall)**: faults out of 12 for which at least one finding is right, decided against the source of the site by a separate AI
  agent that does not improve the tester ("the reader"). No person has checked these decisions; the raw files allow it. A matching keyword is not enough.
- **Precision**: right claims out of all distinct claims on the faulty site. A real problem that was not one of the 12 counts as right.
  Repeats and general remarks are left out.
- **Not confirmed**: the tester suspected something, could not repeat it, and said so. It is not counted as found.
- A scan that ends without a result, by an error or for lack of memory, is **invalid**. It is reported and never counted as completed.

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

**Reading a site and writing rules for it works. It did not make the tester better on the next unknown site**: 14 and then 15 of 48.

## Goals pursued by the local model

One scan each of the shop that the agent was developed on, so **not blind**, with `qwen3-vl:4b-instruct` on 4 processor cores, limit 1,200 s, cost $0.
A goal counts as reached when words that were not on the page at the start prove it.

| Code | Goals reached | Questions | Tokens in / out | Time | Peak memory | Not reached |
|---|---|---|---|---|---|---|
| `c96e4c9` | 1 of 3 | 31 | 33,648 / 3,048 | 968 s | 2,211 MB | Walked in circles in the bag; invented discount codes. Two more goals were never tried and 232 s were not used |
| `115db12` | 4 of 5 | 38 | 30,552 / 3,575 | 1,200 s | 2,113 MB | The discount code: it kept moving between an empty bag and the list of products |

One of the four is weak: "Navigate to the bag and view items" was accepted with the words "Your bag is empty". The memory is that of the browser and
the scan, without the model.

## Open

- A third set (library, estate agent, gym, help desk) exists and has not been read or measured. It will be used for the matched comparison: the
  same frozen commit, the same sites and the same limits, once without and once with the local model.
- No blind result exists for the version in which the model pursues goals step by step.
- The limit of 256 MB for stored prompts has not been shown to hold over repeated long runs.
- Cloud and mixed modes were not measured. They cost money and need the owner's approval.

## How to repeat

```
cd backend
python -m labs.bench events jobs kitchen depot --without-ai --jobs 2 --seconds 1200 --out results
```
