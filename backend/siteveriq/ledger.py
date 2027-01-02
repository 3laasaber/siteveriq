"""What a scan tried, one line for each kind of thing: how many, how each one ended, and why the rest was left.

The report by areas answers "was this quality checked?". This answers "of everything that was found here, how much was used?". An entry is
counted once, when it ends. "ok" says that it was tried and no fault was seen, which is less than a proof that there is none."""

from __future__ import annotations

from collections import Counter

VERSION = 1
MAX_ITEMS = 80

GROUPS = {
    "pages": ("Pages", "الصفحات"),
    "links": ("Link addresses asked for an answer", "عناوين الروابط التي طُلب منها رد"),
    "accounts": ("Kinds of visitors", "أنواع الزوار"),
    "goals": ("Journeys with a goal", "رحلات لها هدف"),
    "forms": ("Forms, with right and wrong entries", "النماذج بإدخال صحيح وخاطئ"),
    "lists": ("Search, filters, sorting, pages of lists", "البحث والتصفية والترتيب وصفحات القوائم"),
    "controls": ("Buttons, menus, tabs", "الأزرار والقوائم والتبويبات"),
    "amounts": ("Calculators, bags, limits", "الحاسبات والسلال والحدود"),
    "sequences": ("Going back, pressing twice, several in a row", "الرجوع والضغط مرتين وعدة خطوات متتالية"),
}
RESULTS = {
    "ok": ("Tried, no fault seen", "جُرّب ولم يظهر خطأ"),
    "problem": ("Problem", "مشكلة"),
    "unclear": ("Unclear", "غير واضح"),
    "blocked": ("Not allowed", "غير مسموح"),
    "stopped": ("Stopped or timed out", "توقف أو انتهى وقته"),
    "left_out": ("Left out", "تُرك"),
    "untried": ("Not tried", "لم يُجرّب"),
}
WHY = {
    "read_only": ("A live site is only read: nothing is sent.", "الموقع الحقيقي يُقرأ فقط ولا يُرسل إليه شيء."),
    "destructive": ("It looks as if it deletes or ends something.", "يبدو أنه يحذف شيئًا أو ينهيه."),
    "sensitive": ("It asks for a password or payment data.", "يطلب كلمة مرور أو بيانات دفع."),
    "person": ("A person left it out or used the browser here.", "تركه شخص أو استخدم المتصفح هنا."),
    "browser": ("The browser stopped answering here and was started again.", "توقف المتصفح هنا وأُعيد تشغيله."),
    "broke": ("The check itself failed here. This says nothing about the site.", "تعطل الفحص نفسه هنا، وهذا لا يقول شيئًا عن الموقع."),
    "gone": ("It could not be found again on the page.", "لم يُعثر عليه مرة أخرى في الصفحة."),
    "alike": ("Pages of the same kind were opened instead.", "فُتحت صفحات من النوع نفسه بدلًا منها."),
    "max_seconds": ("The time of the scan was used up.", "انتهى وقت الفحص."),
    "max_steps": ("The steps of the scan were used up.", "انتهت خطوات الفحص."),
    "ai_budget": ("The budget for the AI model was used up.", "انتهت ميزانية نموذج الذكاء."),
    "no_sign_in": ("Signing in did not work.", "لم ينجح تسجيل الدخول."),
    "no_answer": ("There was no answer.", "لم يصل رد."),
    "dead": ("The address answers with an error, so there is no page to look at.", "العنوان يرد بخطأ، فلا توجد صفحة لفحصها."),
    "no_page": ("It was opened and showed no page of this site.", "فُتح ولم يعرض صفحة من هذا الموقع."),
    "not_chosen": ("The scan finished without choosing it.", "انتهى الفحص كله دون أن يختاره."),
    "ended": ("The scan ended before this.", "انتهى الفحص قبل ذلك."),
    "undecided": ("What was seen does not decide whether it is right.", "ما ظهر لا يكفي للحكم عليه."),
    "not_reached": ("The goal was not reached, and no fault was proved.", "لم يُبلغ الهدف ولم يثبت خطأ."),
}
GROUP_OF = {
    **dict.fromkeys(("form", "bad", "markup", "letters", "untick", "marks", "decline", "empty", "zero", "lines", "upload", "turn", "stored", "once", "unnamed", "swap", "return", "path"), "forms"),
    **dict.fromkeys(("search", "filter", "sort", "range", "pages", "days", "column", "tile", "far"), "lists"),
    **dict.fromkeys(("calc", "limit", "bag", "many", "comma", "unit"), "amounts"),
    **dict.fromkeys(("back", "twice", "collect", "case"), "sequences"),
    "goal": "goals",
}


def group_of(kind: str) -> str:
    return GROUP_OF.get(kind, "controls")


def left_because(stop_reason: str) -> str:
    """Why something is still open when a scan stops for this reason."""
    return stop_reason if stop_reason in WHY else "not_chosen" if stop_reason in ("no_more_actions", "tested_what_was_planned") else "ended"


class Ledger:
    def __init__(self):
        self.ends: dict[tuple[str, str], dict] = {}

    def put(self, group: str, key: str, result: str, why: str = "", label: str = "", url: str = "", role: str = "") -> None:
        """How one thing ended. Told again, the later end counts, except that a proved problem stays one."""
        assert group in GROUPS and result in RESULTS and (not why or why in WHY), (group, result, why)
        if result != "problem" and self.ends.get((group, key), {}).get("result") == "problem":
            return
        self.ends[(group, key)] = {"group": group, "result": result, "why": why, "label": label[:120], "url": url[:300], "role": role}

    def has(self, group: str, key: str) -> bool:
        return (group, key) in self.ends

    def data(self) -> dict:
        rows = []
        for g in GROUPS:
            mine = [e for e in self.ends.values() if e["group"] == g]
            if mine:
                reasons = Counter((e["result"], e["why"]) for e in mine if e["why"])
                rows.append({"group": g, "total": len(mine), "results": dict(Counter(e["result"] for e in mine)), "reasons": [{"result": r, "why": w, "n": n} for (r, w), n in reasons.most_common()]})
        open_ = [e for e in self.ends.values() if e["result"] != "ok"]
        return {"version": VERSION, "rows": rows, "items": open_[:MAX_ITEMS], "more": max(0, len(open_) - MAX_ITEMS)}


def read(events: list[dict]) -> dict | None:
    """For the report. None for scans from before it was counted, and never a guess in its place."""
    got = next((e["data"]["tried"] for e in reversed(events) if "tried" in e["data"]), None)
    if not got or got.get("version") != VERSION:
        return None
    two = lambda pair: {"en": pair[0], "ar": pair[1]}  # noqa: E731
    rows = [r | {"name": two(GROUPS[r["group"]])} for r in got["rows"] if r["group"] in GROUPS]
    return {"rows": rows, "items": got["items"], "more": got["more"], "results": {k: two(v) for k, v in RESULTS.items()}, "why": {k: two(v) for k, v in WHY.items()}}
