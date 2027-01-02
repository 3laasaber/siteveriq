"""What search engines and translations read, compared over all pages of a scan. Only contradictions that the site itself shows are
faults; advice about wording belongs to the suggestions of the report (areas.py). Nobody can read a ranking from this."""

from __future__ import annotations

import re
from collections import defaultdict
from urllib.parse import urldefrag, urljoin, urlsplit

from .checks import _finding

LANG = re.compile(r"^(?:x-default|[a-z]{2,3}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|\d{3}))?)$", re.I)
ENOUGH_LETTERS = 200  # fewer say little about the language of a page


def _plain(url: str) -> str:
    return urldefrag(url)[0].rstrip("/")


def no_sitemap(origin: str) -> dict:
    return _finding("seo_sitemap_missing", "info", "seo_sitemap_missing", {}, origin + "/", None, {}, "sitemap") | {"engine": "search", "category": "search"}


def analyze(pages: list[dict], answers: dict[str, int | None]) -> list[dict]:
    """`pages`: the entries of RunContext.looked. `answers`: what the links of the site answered."""
    out, pages = [], [p for p in pages if p["facts"].get("search") and not p["role"]]
    answers = {_plain(u): s for u, s in answers.items()}
    by_url = {_plain(p["url"]): p for p in pages}

    def add(kind: str, severity: str, params: dict, page: dict, evidence: dict, *fp) -> None:
        out.append(_finding(kind, severity, kind, params, page["url"], page["step"], evidence, *fp))

    # The same page in two states or languages may share a title; two addresses with other headings are two pages.
    for field, kind in (("title", "seo_title_duplicate"), ("description", "seo_description_duplicate")):
        groups: dict[tuple, dict[str, dict]] = defaultdict(dict)
        for p in pages:
            s = p["facts"]["search"]
            text = s["title"] if field == "title" else p["facts"].get("description") or ""
            own = _plain(s["canonicals"][0]) if s["canonicals"] else _plain(p["url"]).split("?")[0]
            if text and s["h1"]:
                groups[(s["lang"][:2].lower(), text)].setdefault(own, p)
        for (_, text), same in groups.items():
            different = {tuple(p["facts"]["search"]["h1"]): p for p in same.values()}
            if len(different) > 1:
                several = sorted(urlsplit(p["url"]).path for p in different.values())
                add(kind, "low" if field == "title" else "info", {"text": text[:120], "count": len(several), "paths": ", ".join(several[:5])}, next(iter(different.values())), {"pages": several[:20]}, text)

    aims: dict[str, list[dict]] = defaultdict(list)
    for p in pages:
        s, here = p["facts"]["search"], _plain(p["url"])
        path = urlsplit(p["url"]).path
        for x in s["jsonld"]["broken"][:1]:
            add("seo_data_broken", "low", {"path": path, "error": x["error"]}, p, x, path)
        if len({_plain(c) for c in s["canonicals"]}) > 1:
            add("seo_canonical_wrong", "medium", {"path": path, "target": ", ".join(s["canonicals"])}, p, {"canonicals": s["canonicals"], "why": "several"}, path)
        elif s["canonicals"]:
            aim = _plain(s["canonicals"][0])
            if (answers.get(aim) or 0) >= 400:
                add("seo_canonical_wrong", "medium", {"path": path, "target": s["canonicals"][0]}, p, {"canonicals": s["canonicals"], "why": "error", "status": answers[aim]}, path)
            elif aim.split("?")[0] != here.split("?")[0]:
                aims[aim].append(p)
        for a in s["alternates"]:
            code, aim = (a["lang"] or "").strip(), _plain(urljoin(p["url"], a["href"]))
            why = "code" if not LANG.match(code) else "error" if (answers.get(aim) or 0) >= 400 else ""
            other = by_url.get(aim)
            if not why and other and aim != here and here not in {_plain(urljoin(other["url"], x["href"])) for x in other["facts"]["search"]["alternates"]}:
                why = "one_way"
            if why:
                add("seo_language_link", "low", {"path": path, "code": code or "-", "target": a["href"]}, p, {"why": why, **a}, why, path)
                break
        letters, lang = s["letters"], s["lang"][:2].lower()
        total = letters["arabic"] + letters["latin"]
        if total >= ENOUGH_LETTERS and (lang == "ar" and letters["arabic"] < total * 0.1 or lang in ("en", "fr", "de", "es") and letters["latin"] < total * 0.1):
            share = round(100 * (letters["arabic"] if lang == "ar" else letters["latin"]) / total)
            add("content_language", "medium", {"path": path, "lang": s["lang"], "percent": share}, p, {"letters": letters, "lang": s["lang"]}, path)
    for aim, sent in aims.items():  # several pages with headings of their own, all called copies of one: they disappear from search
        heads = {tuple(p["facts"]["search"]["h1"]) for p in sent if p["facts"]["search"]["h1"]}
        if len(heads) > 1:
            several = sorted(urlsplit(p["url"]).path for p in sent)
            add("seo_canonical_wrong", "medium", {"path": ", ".join(several[:4]), "target": aim}, sent[0], {"pages": several[:20], "why": "merged"}, aim)
    return out
