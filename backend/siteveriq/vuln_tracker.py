"""Known vulnerabilities of the products a site names in its headers.

Extracts product and version from the Server and X-Powered-By findings of a scan and asks the OSV.dev API
(free, no key required).

This is a best-effort check: it only works when scans detect version strings, and
only covers vulnerabilities indexed by OSV.  Never claim complete coverage: Linux distributions also fix old
versions without changing the number, so a match is a reason to check, not proof.
"""

from __future__ import annotations

import json
import re
from http.client import HTTPException
from urllib.request import Request, urlopen

OSV_API = "https://api.osv.dev/v1/query"
MAX_PAGES = 5

# Product token in a header (lower case) -> OSV ecosystem and package name; both are matched exactly by OSV.dev.
# Ecosystems: https://ossf.github.io/osv-schema/#defined-ecosystems. Servers and runtimes are not language packages;
# the Bitnami ecosystem covers them under these names (directories of github.com/bitnami/vulndb/data).
KNOWN_PACKAGES: dict[str, tuple[str, str]] = {
    "apache": ("Bitnami", "apache"),
    "nginx": ("Bitnami", "nginx"),
    "openresty": ("Bitnami", "openresty"),
    "php": ("Bitnami", "php"),
    "tomcat": ("Bitnami", "tomcat"),
    "node.js": ("Bitnami", "node"),
    "wordpress": ("Bitnami", "wordpress"),
    "joomla": ("Bitnami", "joomla"),
    "express": ("npm", "express"),
    "django": ("PyPI", "django"),
    "flask": ("PyPI", "flask"),
    "rails": ("RubyGems", "rails"),
    "jetty": ("Maven", "org.eclipse.jetty:jetty-server"),
    "drupal": ("Packagist", "drupal/core"),
}

# "nginx/1.18.0", "Jetty(9.4.31.v20200723)", "Joomla! 4.2.1". A distribution suffix ("-4ubuntu2") is left out.
PRODUCT_RE = re.compile(r"([A-Za-z][\w.\-]*)!?[/ (]v?(\d+(?:\.\w+)+)")


class LookupFailed(Exception):
    """OSV.dev gave no usable answer, so nothing is known about this product."""


def extract_technologies(findings: list[dict]) -> list[dict]:
    """Product/version pairs from the server_version_disclosure and powered_by_disclosure findings."""
    techs: list[dict] = []
    seen = set()

    for f in findings:
        kind = f.get("kind", "")
        if kind not in ("server_version_disclosure", "powered_by_disclosure"):
            continue
        ev = f.get("evidence") or {}
        if isinstance(ev, str):
            try:
                ev = json.loads(ev)
            except (json.JSONDecodeError, TypeError):
                ev = {}

        value = ev.get("value", "")
        for product, version in PRODUCT_RE.findall(value):
            ecosystem, package = KNOWN_PACKAGES.get(product.lower(), (None, None))
            if package and (package, version) not in seen:
                seen.add((package, version))
                techs.append({
                    "name": package,
                    "version": version,
                    "ecosystem": ecosystem,
                    "source": value,
                    "finding_kind": kind,
                })
    return techs


def _severity(vuln: dict) -> str:
    """The rating the database itself gives. The CVSS field is a vector, not a number."""
    label = str((vuln.get("database_specific") or {}).get("severity", "")).lower()
    return {"critical": "high", "high": "high", "moderate": "medium", "medium": "medium", "low": "low"}.get(label, "info")


def query_osv(package: str, version: str, ecosystem: str) -> list[dict]:
    """Known vulnerabilities affecting package@version. Raises LookupFailed when OSV.dev did not answer properly."""
    query: dict = {"version": version, "package": {"name": package, "ecosystem": ecosystem}}
    found: list[dict] = []
    for _ in range(MAX_PAGES):
        req = Request(OSV_API, data=json.dumps(query).encode(), headers={"Content-Type": "application/json"},
                      method="POST")
        try:
            with urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
        except (OSError, HTTPException, ValueError) as exc:
            raise LookupFailed(exc.__class__.__name__) from exc
        if not isinstance(data, dict):
            raise LookupFailed("unexpected answer")
        found += data.get("vulns") or []
        if not data.get("next_page_token"):
            break
        query["page_token"] = data["next_page_token"]
    else:
        raise LookupFailed("answer too long")

    return [{
        "id": v.get("id", ""),
        "cve": next((a for a in v.get("aliases", []) if a.startswith("CVE-")), None),
        "summary": (v.get("summary") or v.get("details") or "")[:200],
        "severity": _severity(v),
        "published": v.get("published", ""),
        "references": [r.get("url") for r in (v.get("references") or [])[:3]],
    } for v in found]


def check_dependencies(findings: list[dict]) -> dict:
    """Run vulnerability check on all detected technologies.

    Returns:
        {
            "technologies": [...],  # detected tech with versions and status "checked" or "failed"
            "vulnerabilities": [...],  # grouped by technology
            "failed_count": int,  # technologies about which nothing is known
            "total_vulns": int,
            "high_count": int,
            "medium_count": int,
            "low_count": int,
        }
    """
    techs = extract_technologies(findings)
    results: list[dict] = []
    total = high = medium = low = 0

    for tech in techs:
        try:
            vulns = query_osv(tech["name"], tech["version"], tech["ecosystem"])
            tech["status"] = "checked"
        except LookupFailed as exc:
            tech["status"], tech["error"] = "failed", str(exc)
            continue
        if vulns:
            results.append({
                "technology": f"{tech['name']}@{tech['version']}",
                "ecosystem": tech["ecosystem"],
                "source_header": tech["source"],
                "vulnerabilities": vulns,
                "count": len(vulns),
            })
            for v in vulns:
                total += 1
                s = v["severity"]
                if s == "high":
                    high += 1
                elif s == "medium":
                    medium += 1
                else:
                    low += 1

    return {
        "technologies": techs,
        "vulnerabilities": results,
        "failed_count": sum(t["status"] == "failed" for t in techs),
        "total_vulns": total,
        "high_count": high,
        "medium_count": medium,
        "low_count": low,
    }
