# The edition for one computer

The whole product on the customer's own computer: dashboard, scans, live browser, reports. No server of ours, no account, no card,
no key, no database elsewhere, no open port to the network. Cost for us and for the customer: nothing per month.

Code: `backend/siteveriq/local/` (the program), `local/` (how the file to download is made, and the proof).
Short guide for customers: [English](../local/START%20HERE.txt), [بالعربية](../local/%D8%A7%D8%A8%D8%AF%D8%A3%20%D9%85%D9%86%20%D9%87%D9%86%D8%A7.txt).

**State: a candidate for trying out, not a release.** The file is not signed, and nobody outside this project has used it.

## What the customer gets

One file, `IronEye-Windows.zip` or `IronEye-Linux.tar.gz`. Extract it and start it. It holds everything: Python, the browser for
scans, the pages, a practice shop and the licences. Nothing is installed in the system and nothing is downloaded. Docker and Node.js
are not used. "Uninstall" removes the program and keeps the scans, unless the person types DELETE.

| Needed when | What |
|---|---|
| Building the file (us, CI) | Node.js, Python, the package index, Playwright's download server |
| Running it (customer) | Windows 10 or newer, or Linux with glibc, 64-bit Intel or AMD. On a Linux without a desktop a few system libraries: the start names them |
| Only for a website on the internet | The internet, to reach that website |
| Only for the optional model | Ollama with the model, and about 6.5 GB of free memory at that moment |

## How it is closed

- It listens on 127.0.0.1. Requests under any other name are refused, so a web page cannot reach it through a name of its own (DNS rebinding). Requests that change something must come from its own pages.
- Nobody knows a password. The icon reads a secret from a file that only this user can read, and gets a code that signs in once, within two minutes.
- A program that runs as the same user can do what this user can do. That is not prevented.
- It takes over no keys or settings of other programs, and the paid models are not part of the file.
- Sites on the internet are only read, after proof that they are yours. Forms are sent only on the practice shop and on private addresses that the person opens by name.

## What is kept, and for how long

Everything is in one folder: `%LOCALAPPDATA%\IronEye` or `~/.local/share/ironeye`. Pictures and recordings go after 30 days, or what the
person sets. A single scan can be deleted; the activity log keeps one line that says so. "Delete everything" removes the folder.
"Download all data" gives a copy. "Copy for others" is built only from results, numbers and our own sentences.
The folder is not encrypted: use the encryption of the system (BitLocker, LUKS).

## Proof

`local/prove.py` uses the finished file like a customer, from outside: through the window, the files and the network of the computer. The
CI job `local` builds the file, extracts it under an Arabic name with a space, leaves no other Python on the path, cuts the program off
from the internet and then goes through 33 steps on Windows and 34 on Linux: start, sign in, scan the faulty shop, watch, pause, take
over, give back, report with 16 areas and PDF in two languages, close, start again, repair the shop, scan again in Arabic, cancel a scan,
delete one, delete everything, uninstall.

Measured on GitHub's machines (4 processors, 16 GB) with commit `5465076`, [run 53242846277](https://github.com/3laasaber/siteveriq/actions/runs/53242846277):

| | Windows | Linux |
|---|---|---|
| Steps that did what they should | 33 of 33 | 34 of 34 |
| File to download / extracted | 178.0 / 451.4 MB | 195.5 / 529.5 MB |
| Start, first and second time | 3.2 s, 2.3 s | 1.9 s, 1.0 s |
| Scan of the faulty shop | 159 s, 22 problems, score 62 | 159 s, 22 problems, score 62 |
| Scan after the repair | 122 s, 3 problems, score 98 | 118 s, 3 problems, score 98 |
| The 16 areas | 6 measured, 3 in part, 7 need a connection | the same |
| Memory when idle, usual / most | 101 / 127 MB | 84 / 109 MB |
| Memory during a scan, usual / most | 652 / 714 MB | 1,035 / 1,096 MB |
| Processor time of everything | 137 s | 132 s |
| Data after one scan, after two | 17.2, 26.8 MB | 18.3, 27.7 MB |
| Calls of a model, cost | 0, $0 | 0, $0 |
| Bytes sent while it was used | not counted, blocked | 0 |

The raw results are in [docs/evidence/local](evidence/local). The pictures there come from a run in a container, not from these machines.
The first runs failed and showed real faults, which are repaired: an empty page while a person had the browser, a data folder that Windows
did not delete completely, and page files that the program did not find on Windows.

- On Linux the only way out is a cable that nobody answers on and whose bytes are counted (`local/apart.sh`). Three attempts on purpose sent 888 bytes; the whole use of the program sent 0.
- On Windows the firewall blocks every program in the folder, and the same attempts are refused. Bytes are not counted there.
- The memory is the sum over all processes, and counts what the browser's processes share more than once.
- The 7 areas without a value need a connection to the customer's own systems. They stand as not connected, never as passed.

## The optional model

Off at the start. Turning it on asks Ollama on this computer for the model and looks at the free memory. When something is missing it stays
off, the page says what, and scans follow fixed rules. Names that Ollama would send to its own servers ("…cloud") are refused.
When memory runs short later, the choice "with the local model" says so and cannot be started. Nothing switches over silently.

## What does not work, or not yet

- **The file is not signed.** Windows shows "unknown publisher". A certificate costs money, so it is the owner's decision.
- No version for Mac or for ARM. No automatic update: a new version is a new folder, and the data stays; the database is copied first.
- Scheduled scans and monitoring stop while the program is closed or the computer is off. For a watch that goes on, a machine of the customer's own that is always on can run the connector alone ([connector.md](connector.md)).
- One scan at a time. One account.
- The optional list on the internet is a separate piece of work and not part of this branch.
