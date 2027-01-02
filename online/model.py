"""How much of a free plan would 200 customers use who scan once a day? Plays 30 days against the real parts of Supabase in containers on
this computer, through the same calls that the program and the page make, and measures. No project, no key and no internet are used.

    PYTHONPATH=backend python online/model.py --out result.json [--people 200] [--days 30]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
from tests.online_stack import Stack  # noqa: E402

LIST = ["/rest/v1/devices?select=id,name,sent_at,removed_at&order=paired_at",
        "/rest/v1/summaries?select=site,scanned_at,score,checked,high,medium,low&order=scanned_at.desc&limit=100"]  # as in site/list.js


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=int, default=200)
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    for f in LIST:
        assert f in (HERE / "site" / "list.js").read_text(), "the page asks for something else now"
    s = Stack(f"iyemodel{os.getpid()}")
    try:
        size = lambda: int(s.sql("select pg_database_size('postgres')"))  # noqa: E731
        empty, began = size(), time.time()

        def part() -> dict:
            out = {"calls": len(s.calls), "sent_to_it_bytes": sum(c[1] for c in s.calls), "egress_bytes": sum(c[2] for c in s.calls)}
            s.calls.clear()
            return out

        def join(n: int) -> dict:
            token = s.sign_up(f"customer{n}@example.test")
            code = s.rpc("new_pairing", token=token)[1]["code"]
            return {"session": token, "token": s.rpc("pair", {"code": code, "name": f"Computer {n}"})[1]["token"]}

        def scan(job) -> int:
            person, day = job
            at = time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime(began - (a.days - 1 - day) * 86400))
            one = {"id": str(uuid.uuid4()), "site": "My website", "scanned_at": at, "score": 74, "checked": 93, "measured": 9, "high": 2, "medium": 5, "low": 3}
            status, _ = s.rpc("send", {"token": person["token"], "seq": (day + 1) * 10, "items": [one]})
            if day % 10 == 3:  # now and then an answer is lost, and the same summary comes again
                assert s.rpc("send", {"token": person["token"], "seq": (day + 1) * 10 + 1, "items": [one]}) == (200, {"received": 1, "added": 0})
            return status

        def look(person) -> bool:
            return all(s.ask("GET", f, token=person["session"])[0] == 200 for f in LIST)

        with ThreadPoolExecutor(6) as pool:
            people = list(pool.map(join, range(a.people)))
            joined = part()
            sent = []
            for day in range(a.days):
                s.sql("update private.device_keys set sent_today = 0")  # the next day
                sent += pool.map(scan, [(p, day) for p in people])
            syncing, seconds = part(), time.time() - began
            looked = all(pool.map(look, people))  # with a full month in the list: the largest answer
            looking = part()
        rows = {t: int(s.sql(f"select count(*) from {t}")) for t in ("auth.users", "public.devices", "public.summaries")}
        table = int(s.sql("select pg_total_relation_size('public.summaries')"))
        per_look = looking["egress_bytes"] / a.people
        got = {
            "people": a.people, "days": a.days, "accepted": sum(x == 200 for x in sent), "refused": sum(x != 200 for x in sent), "every_look_answered": looked, "seconds": round(seconds),
            "rows": rows, "database_growth_mb": round((size() - empty) / 1e6, 1), "summaries_bytes_each_with_index": round(table / rows["public.summaries"]),
            "joining": joined, "syncing": syncing, "one_look_at_a_full_month_bytes": round(per_look),
            "estimates": {  # computed from the measured numbers above
                "egress_mb_a_month_when_everybody_looks_once_a_day": round((joined["egress_bytes"] + syncing["egress_bytes"] * 30 / a.days + per_look * a.people * 30) / 1e6, 1),
                "database_mb_after_400_days": round(table / rows["public.summaries"] * a.people * 400 / 1e6),
                "heartbeats": 0, "calls_while_nobody_does_anything": 0,
            },
            "note": "Bytes include the heads of requests, and 200 bytes for the heads of each answer. TLS and the gateway of the real service add to that. The database of an empty real project is not counted.",
        }
        a.out.write_text(json.dumps(got, indent=1) + "\n")
        print(a.out.read_text())
    finally:
        s.close()


if __name__ == "__main__":
    main()
