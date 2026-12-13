"""Dependency vulnerability tracking via public CVE databases.

Extracts technology/version info from scan findings (Server header, X-Powered-By,
meta generator tags) and checks them against the OSV.dev API (free, no key required).

This is a best-effort check: it only works when scans detect version strings, and
only covers vulnerabilities indexed by OSV.  Never claim complete coverage.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.request import urlopen, Request
from urllib.error import URLError

OSV_API = "https://api.osv.dev/v1/query"

# Maps common Server/X-Powered-By values to OSV ecosystem + package name
KNOWN_PACKAGES: dict[str, tuple[str, str]] = {
    "apache": ("Apache", "httpd"),
    "nginx": ("nginx", "nginx"),
    "openresty": ("nginx", "openresty"),
    "php": ("Packagist", "php"),
    "express": ("npm", "express"),
    "django": ("PyPI", "django"),
    "flask": ("PyPI", "flask"),
    "rails": ("RubyGems", "rails"),
    "asp.net": ("NuGet", "Microsoft.AspNetCore.App"),
    "tomcat": ("Maven", "org.apache.tomcat:tomcat"),
    "jetty": ("Maven", "org.eclipse.jetty:jetty-server"),
    "node.js": ("npm", "node"),
    "openssl": ("OSS-Fuzz", "openssl"),
    "wordpress": ("WordPress", "wordpress"),
    "drupal": ("Packagist", "drupal/core"),
    "joomla": ("Packagist", "joomla/joomla-cms"),
}

VERSION_RE = re.compile(r"(\d+(?:\.\d+)+(?:[a-zA-Z0-9._-]*))")


def extract_technologies(findings: list[dict]) -> list[dict]:
    """Extract technology/version pairs from scan findings.

    Looks at evidence from:
    - server_disclosure (Server header)
    - powered_by_disclosure (X-Powered-By header)
    """
    techs: list[dict] = []
    seen = set()

    for f in findings:
        kind = f.get("kind", "")
        ev = f.get("evidence") or {}
        if isinstance(ev, str):
            try:
                ev = json.loads(ev)
            except (json.JSONDecodeError, TypeError):
                ev = {}

        value = ""
        if kind in ("server_disclosure", "powered_by_disclosure"):
            value = ev.get("value", "")
        elif kind == "tech_disclosure":
            value = ev.get("value", "")

        if not value:
            continue

        value_lower = value.lower()
        for tech_key, (ecosystem, package) in KNOWN_PACKAGES.items():
            if tech_key in value_lower:
                version_match = VERSION_RE.search(value)
                if version_match:
                    version = version_match.group(1)
                    key = f"{package}@{version}"
                    if key not in seen:
                        seen.add(key)
                        techs.append({
                            "name": package,
                            "version": version,
                            "ecosystem": ecosystem,
                            "source": value,
                            "finding_kind": kind,
                        })
    return techs


def query_osv(package: str, version: str, ecosystem: str) -> list[dict]:
    """Query OSV.dev for known vulnerabilities affecting package@version.

    Returns a list of vulnerability summaries. Network errors return an empty list
    rather than raising — this is advisory, not blocking.
    """
    payload = json.dumps({
        "version": version,
        "package": {"name": package, "ecosystem": ecosystem},
    }).encode()

    req = Request(
        OSV_API,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
    except (URLError, TimeoutError, json.JSONDecodeError, OSError):
        return []

    vulns = []
    for v in data.get("vulns", []):
        severity = "info"
        cvss_score = None

        for sev in v.get("severity", []):
            score_str = sev.get("score", "")
            try:
                s = float(score_str) if score_str else None
            except (ValueError, TypeError):
                s = None
            if s is not None:
                cvss_score = s
                if s >= 9.0:
                    severity = "high"
                elif s >= 7.0:
                    severity = "high"
                elif s >= 4.0:
                    severity = "medium"
                else:
                    severity = "low"

        aliases = v.get("aliases", [])
        cve_id = next((a for a in aliases if a.startswith("CVE-")), None)

        vulns.append({
            "id": v.get("id", ""),
            "cve": cve_id,
            "summary": v.get("summary", "")[:200],
            "severity": severity,
            "cvss_score": cvss_score,
            "published": v.get("published", ""),
            "references": [r.get("url") for r in (v.get("references") or [])[:3]],
        })

    return vulns


def check_dependencies(findings: list[dict]) -> dict:
    """Run vulnerability check on all detected technologies.

    Returns:
        {
            "technologies": [...],  # detected tech with versions
            "vulnerabilities": [...],  # grouped by technology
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
        vulns = query_osv(tech["name"], tech["version"], tech["ecosystem"])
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
        "total_vulns": total,
        "high_count": high,
        "medium_count": medium,
        "low_count": low,
    }
