"""Twenty-five local web applications with known faults, used to measure an independent site tester.

Every lab module exposes ``create_app(fixed: bool = False)``. Both states have the same screens;
``fixed=True`` repairs every fault listed in ``answers/<lab>.json`` and serves as the false-alarm control.

Private material (never show it to the agent under test): this package's source and ``answers/``.
Public material: the running site and ``accounts.json``.

Scoring: a finding matches an answer when ``re.search(match.url_regex, <path and query of the finding>)``
succeeds and, for every group in ``match.any_keywords``, at least one entry occurs in the finding's text
(case-insensitive). ``neutral.json`` lists observations that are true of a local HTTP server in either
state; they are neither a detection nor a false alarm.
"""

LABS = ("store", "lms", "admin", "saas", "roles", "clinic", "rental", "forum", "finance",
        "events", "jobs", "kitchen", "depot",
        "library", "estate", "gym", "helpdesk",
        "school", "freight", "council", "pipeline",
        "energy", "survey", "museum", "expenses")


def load(name: str):
    from importlib import import_module

    if name not in LABS:
        raise ValueError(f"unknown lab: {name}")
    return import_module(f"labs.{name}").create_app
