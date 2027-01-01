# The local runner

A scan can run on a computer of the customer instead of the IronEye server. The browser, the AI model and the memory of
earlier scans stay on that computer. The website shows the scan live and controls it as usual. The runner can also reach
sites that are not on the internet, such as `http://localhost:3000`.

Code: `backend/siteveriq/companion.py` (on the computer) and `backend/siteveriq/device_api.py` (on the server).
Tests: `backend/tests/test_devices.py` and `web/e2e/computers.spec.ts`.

## Use

```
pip install ./backend && python -m playwright install chromium     # Python 3.11 or newer
ironeye-runner pair https://your-server       # asks for consent, then for the code from Settings → Your computers
ironeye-runner allow http://localhost:3000    # only for sites of this computer or its network
ironeye-runner limit --minutes 20 --memory-mb 1500
ironeye-runner run
```

For scans led by AI, Ollama has to run on the computer with the model named in `SITEVERIQ_AGENT_MODEL`. Without it the
website offers the scans without AI for that computer and says what is missing. It never chooses for the customer.

## Rules

| Question | Answer |
| --- | --- |
| Who connects to whom? | The runner calls the server. No port is opened on the computer. |
| How is it paired? | A code of 8 letters, made by an administrator, for one use within 10 minutes. The person at the computer has to agree first. Ten wrong codes block an address for 15 minutes. |
| How does it sign in? | A 256-bit secret of its own. The server keeps only a hash; the computer keeps it in a file that only its user can read (Linux, macOS) or in the user's profile (Windows). |
| Is the connection encrypted? | `https` is required. `http` is accepted only for a server on the same computer. |
| Which sites? | Public sites follow the same proof of ownership as on the server and are only read. Private addresses are tested only when they were opened on that computer with `allow`; it refuses to open a public website, and checks the address again before each scan. The server cannot open anything. |
| What is sent? | Steps, findings, pictures, the live view and the numbers of the scan. Not the model's questions, the memory or other files. |
| What can the runner do on the server? | Fill the one scan it was given. Every field is checked, names of pictures are fixed, only JPEG is taken, and there are limits on sizes and numbers. Another computer or another organization gets an error. |
| The connection breaks? | The scan goes on for up to 80 seconds and everything is sent afterwards. A message that arrives twice counts once. After 90 silent seconds the server ends the scan and says why. |
| Removal? | At once: the running scan ends on both sides and the secret is worthless. |
| Limits of the browser? | Linux and macOS: its own process group and resource limits. Windows: a job object that limits its memory and ends it together with the runner. |

## Proof with the real model

`python -m labs.runner_proof --out DIR --seconds 600 --limit-gb 8` starts a server, the synthetic shop and the real runner
program, pairs them, and lets the local model (`qwen3-vl:4b-instruct`, CPU only) lead a scan. Runner, browser and model share
one memory limit of 8 GB. Result of 29 December 2026 with the code of `dbd70b2`
([raw result](evidence/runner/paired-8gb-dbd70b2.json)), one run on Linux with 4 processor cores:

| What | Measured |
| --- | --- |
| Peak memory | Model 5,605 MB, runner and browser 924 MB, together 6,480 MB. Nothing was ended for lack of memory. The limit was touched, because Linux fills free memory with files it has read; those give way. An operating system of its own is not in these numbers. |
| The scan | 417 seconds, 77 tests, 122 steps, 11 questions to the model (9,673 tokens in, 1,072 out), no API cost, ended by its step limit |
| The goal the model pursued | 1 tried, **not reached** |
| Connection cut for 25 seconds | The scan went on. No step is missing or there twice, all 124 pictures arrived intact, and the recording is there |
| Another organization | Does not see the computer. Starting a scan on it, and reading, steering or stopping this scan, its report, pictures and recording: all 404 |
| Computer removed during a second scan | That scan ended with the reason `device_removed`, the program ended after 0.5 seconds, and its old secret is refused (401) |

This shows that it works within 8 GB on this machine. It says nothing about speed on another computer, and one run is no
statistic.

## Not done yet

* Signed updates. The runner says when its version differs from the server's, and an outdated protocol is refused, but it
  does not update itself.
* An installer. It is installed with `pip`.
* Checking a single repaired problem again, and scheduled scans, run on the server only.
* Models that cost money run on the server only, where the budget is enforced.
