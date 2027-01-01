"""Engine 02 — Authorized Security Assessment.

Deterministic security checks over HTTP responses and page observations.
Every finding is evidence-based with a confidence level.
Checks are non-destructive and read-only.
"""

from __future__ import annotations

import re
import ssl
import socket
from datetime import datetime, timezone
from html import unescape
from typing import Any
from urllib.parse import urlsplit

from .scope import Target


# ---------------------------------------------------------------------------
# Security header analysis
# ---------------------------------------------------------------------------

SECURITY_HEADERS = {
    "strict-transport-security": {
        "severity": "high",
        "msg": "missing_hsts",
        "detail": "HTTP Strict Transport Security (HSTS) header is missing. "
                  "Browsers may connect over insecure HTTP.",
        "fix": 'Add header: Strict-Transport-Security: max-age=31536000; includeSubDomains',
    },
    "content-security-policy": {
        "severity": "high",
        "msg": "missing_csp",
        "detail": "Content Security Policy header is missing. "
                  "The site is more vulnerable to XSS attacks.",
        "fix": "Add a Content-Security-Policy header restricting script and object sources.",
    },
    "x-content-type-options": {
        "severity": "medium",
        "msg": "missing_xcto",
        "detail": "X-Content-Type-Options header is missing. "
                  "Browsers may MIME-sniff responses into executable types.",
        "fix": "Add header: X-Content-Type-Options: nosniff",
    },
    "x-frame-options": {
        "severity": "medium",
        "msg": "missing_xfo",
        "detail": "X-Frame-Options header is missing. "
                  "The site may be embedded in malicious iframes (clickjacking).",
        "fix": "Add header: X-Frame-Options: DENY or SAMEORIGIN",
    },
    "referrer-policy": {
        "severity": "low",
        "msg": "missing_referrer_policy",
        "detail": "Referrer-Policy header is missing. "
                  "Full URLs may leak in referrer headers to third parties.",
        "fix": "Add header: Referrer-Policy: strict-origin-when-cross-origin",
    },
    "permissions-policy": {
        "severity": "low",
        "msg": "missing_permissions_policy",
        "detail": "Permissions-Policy header is missing. "
                  "Browser features like camera and microphone are not restricted.",
        "fix": "Add a Permissions-Policy header restricting unnecessary browser features.",
    },
}

HSTS_MIN_AGE = 180 * 86_400  # the "6 months" that hosting panels offer
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


def analyze_security_headers(headers: dict[str, str], url: str) -> list[dict]:
    """Check HTTP response headers for security best practices."""
    findings: list[dict] = []
    lower_headers = {k.lower(): v for k, v in headers.items()}

    # Browsers ignore HSTS on plain HTTP, so there the fault is the missing HTTPS itself. Loopback never leaves
    # this machine and counts as secure in browsers.
    page = urlsplit(url)
    plain_http = page.scheme == "http"
    if plain_http and page.hostname not in LOOPBACK_HOSTS:
        findings.append({
            "engine": "security", "category": "tls", "kind": "no_https", "severity": "high",
            "title": "The site is served without HTTPS",
            "detail": "The page was opened over plain HTTP.",
            "fix": "Install a certificate and redirect http:// to https://.",
            "url": url, "evidence": {"scheme": "http"}, "confidence": "verified",
        })

    for header_name, info in SECURITY_HEADERS.items():
        if header_name == "strict-transport-security" and plain_http:
            continue
        if header_name not in lower_headers:
            findings.append({
                "engine": "security",
                "category": "headers",
                "kind": info["msg"],
                "severity": info["severity"],
                "title": f"Missing {header_name}",
                "detail": info["detail"],
                "fix": info["fix"],
                "url": url,
                "evidence": {"checked_header": header_name, "present": False},
                "confidence": "verified",
            })

    # HSTS quality checks
    hsts = lower_headers.get("strict-transport-security", "")
    if hsts:
        age_match = re.search(r"max-age=(\d+)", hsts)
        if age_match:
            age = int(age_match.group(1))
            if age < HSTS_MIN_AGE:
                findings.append({
                    "engine": "security",
                    "category": "headers",
                    "kind": "weak_hsts",
                    "severity": "medium",
                    "title": "HSTS max-age too short",
                    "detail": f"HSTS max-age is {age}s ({age // 86400} days). "
                              f"Minimum recommended is {HSTS_MIN_AGE}s (6 months).",
                    "fix": "Set max-age to at least 31536000 (1 year).",
                    "url": url,
                    "evidence": {"header": "strict-transport-security", "value": hsts, "max_age": age},
                    "confidence": "verified",
                })

    # CSP quality checks
    csp = lower_headers.get("content-security-policy", "")
    if csp:
        rules = {d.split()[0].lower(): d.lower() for d in csp.split(";") if d.strip()}
        scripts = rules.get("script-src", rules.get("default-src", ""))
        if "'unsafe-inline'" in scripts and not re.search(r"'(nonce|sha\d+)-", scripts):  # browsers ignore it beside a nonce or a hash
            findings.append({
                "engine": "security",
                "category": "headers",
                "kind": "csp_unsafe_inline",
                "severity": "medium",
                "title": "CSP allows unsafe-inline scripts",
                "detail": "The Content-Security-Policy includes 'unsafe-inline' for scripts, "
                          "which weakens XSS protection.",
                "fix": "Replace 'unsafe-inline' with nonce-based or hash-based script loading.",
                "url": url,
                "evidence": {"header": "content-security-policy", "unsafe_inline": True},
                "confidence": "verified",
            })
        if "'unsafe-eval'" in csp:
            findings.append({
                "engine": "security",
                "category": "headers",
                "kind": "csp_unsafe_eval",
                "severity": "medium",
                "title": "CSP allows unsafe-eval",
                "detail": "The Content-Security-Policy includes 'unsafe-eval', "
                          "allowing dynamic code execution.",
                "fix": "Remove 'unsafe-eval' from the CSP and refactor code to avoid eval().",
                "url": url,
                "evidence": {"header": "content-security-policy", "unsafe_eval": True},
                "confidence": "verified",
            })

    # Deprecated X-XSS-Protection
    if "x-xss-protection" in lower_headers:
        val = lower_headers["x-xss-protection"]
        if val.strip() != "0":
            findings.append({
                "engine": "security",
                "category": "headers",
                "kind": "deprecated_xss_protection",
                "severity": "low",
                "title": "Deprecated X-XSS-Protection header",
                "detail": "X-XSS-Protection is deprecated and can introduce vulnerabilities "
                          "in older browsers. Use CSP instead.",
                "fix": "Set X-XSS-Protection: 0 and rely on Content-Security-Policy.",
                "url": url,
                "evidence": {"header": "x-xss-protection", "value": val},
                "confidence": "verified",
            })

    # Server header information disclosure
    server = lower_headers.get("server", "")
    if server and re.search(r"\d+\.\d+", server):
        findings.append({
            "engine": "security",
            "category": "headers",
            "kind": "server_version_disclosure",
            "severity": "low",
            "title": "Server version disclosed",
            "detail": f"The Server header reveals version information: {server}. "
                      "This helps attackers identify known vulnerabilities.",
            "fix": "Configure the web server to omit version numbers from the Server header.",
            "url": url,
            "evidence": {"header": "server", "value": server},
            "confidence": "verified",
        })

    # X-Powered-By disclosure
    powered_by = lower_headers.get("x-powered-by", "")
    if powered_by:
        findings.append({
            "engine": "security",
            "category": "headers",
            "kind": "powered_by_disclosure",
            "severity": "low",
            "title": "Technology stack disclosed via X-Powered-By",
            "detail": f"X-Powered-By: {powered_by}. "
                      "This reveals the technology stack to attackers.",
            "fix": "Remove the X-Powered-By header.",
            "url": url,
            "evidence": {"header": "x-powered-by", "value": powered_by},
            "confidence": "verified",
        })

    return findings


# ---------------------------------------------------------------------------
# Cookie security analysis
# ---------------------------------------------------------------------------

COOKIE_FLAGS = {
    "secure": {
        "severity": "high",
        "msg": "cookie_no_secure",
        "detail": "Cookie is sent over unencrypted HTTP connections.",
        "fix": "Add the Secure flag to this cookie.",
    },
    "httponly": {
        "severity": "medium",
        "msg": "cookie_no_httponly",
        "detail": "Cookie is accessible to JavaScript, increasing XSS risk.",
        "fix": "Add the HttpOnly flag to this cookie.",
    },
    "samesite": {
        "severity": "medium",
        "msg": "cookie_no_samesite",
        "detail": "Cookie has no SameSite attribute, increasing CSRF risk.",
        "fix": "Add SameSite=Lax or SameSite=Strict to this cookie.",
    },
}

SESSION_COOKIE_PATTERNS = re.compile(
    r"sess|session|sid|token|auth|jwt|csrf|_id|connect\.sid|PHPSESSID|JSESSIONID|ASP\.NET",
    re.I,
)


def analyze_cookies(cookies: list[dict], url: str) -> list[dict]:
    """Check cookies for security attributes.

    Each cookie dict has at minimum: name, value, secure, httpOnly, sameSite.
    """
    findings: list[dict] = []
    is_https = url.startswith("https://")

    for cookie in cookies:
        name = cookie.get("name", "")
        is_session = bool(SESSION_COOKIE_PATTERNS.search(name))

        if is_https and not cookie.get("secure"):
            sev = "high" if is_session else "medium"
            findings.append({
                "engine": "security",
                "category": "cookies",
                "kind": "cookie_no_secure",
                "severity": sev,
                "title": f"Cookie '{name}' missing Secure flag",
                "detail": COOKIE_FLAGS["secure"]["detail"],
                "fix": COOKIE_FLAGS["secure"]["fix"],
                "url": url,
                "evidence": {"cookie": name, "flag": "Secure", "is_session_cookie": is_session},
                "confidence": "verified",
            })

        if is_session and not cookie.get("httpOnly"):
            findings.append({
                "engine": "security",
                "category": "cookies",
                "kind": "cookie_no_httponly",
                "severity": "medium",
                "title": f"Session cookie '{name}' missing HttpOnly flag",
                "detail": COOKIE_FLAGS["httponly"]["detail"],
                "fix": COOKIE_FLAGS["httponly"]["fix"],
                "url": url,
                "evidence": {"cookie": name, "flag": "HttpOnly", "is_session_cookie": True},
                "confidence": "verified",
            })

        samesite = cookie.get("sameSite", "").lower()
        if is_session and samesite not in ("strict", "lax"):
            findings.append({
                "engine": "security",
                "category": "cookies",
                "kind": "cookie_no_samesite",
                "severity": "medium",
                "title": f"Session cookie '{name}' missing SameSite attribute",
                "detail": COOKIE_FLAGS["samesite"]["detail"],
                "fix": COOKIE_FLAGS["samesite"]["fix"],
                "url": url,
                "evidence": {"cookie": name, "flag": "SameSite", "value": samesite or "none"},
                "confidence": "verified",
            })

    return findings


# ---------------------------------------------------------------------------
# TLS / Certificate analysis
# ---------------------------------------------------------------------------

def analyze_tls(target: Target, timeout: float = 10.0) -> list[dict]:
    """Check TLS certificate and configuration of a validated target.

    Returns findings about certificate issues. This is a non-destructive,
    read-only check using a standard TLS handshake. It connects only to the
    address scope validation accepted: the name is never resolved again.
    Raises OSError when no connection could be made: that is not a finding.
    """
    findings: list[dict] = []
    url = target.origin

    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((target.addresses[0], target.port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=target.host) as ssock:
                cert = ssock.getpeercert()
                protocol = ssock.version()

                # Certificate expiry
                if cert:
                    not_after_str = cert.get("notAfter", "")
                    if not_after_str:
                        not_after = datetime.strptime(not_after_str, "%b %d %H:%M:%S %Y %Z")
                        not_after = not_after.replace(tzinfo=timezone.utc)
                        now = datetime.now(timezone.utc)
                        days_remaining = (not_after - now).days

                        if days_remaining < 0:
                            findings.append({
                                "engine": "security",
                                "category": "tls",
                                "kind": "cert_expired",
                                "severity": "critical",
                                "title": "SSL certificate has expired",
                                "detail": f"Certificate expired {abs(days_remaining)} days ago on {not_after_str}.",
                                "fix": "Renew the SSL certificate immediately.",
                                "url": url,
                                "evidence": {"not_after": not_after_str, "days_remaining": days_remaining},
                                "confidence": "verified",
                            })
                        elif days_remaining < 14:
                            findings.append({
                                "engine": "security",
                                "category": "tls",
                                "kind": "cert_expiring_soon",
                                "severity": "high",
                                "title": f"SSL certificate expires in {days_remaining} days",
                                "detail": f"Certificate expires on {not_after_str}. "
                                          "Renew before it expires to avoid downtime.",
                                "fix": "Renew the SSL certificate.",
                                "url": url,
                                "evidence": {"not_after": not_after_str, "days_remaining": days_remaining},
                                "confidence": "verified",
                            })
                        elif days_remaining < 30:
                            findings.append({
                                "engine": "security",
                                "category": "tls",
                                "kind": "cert_expiring",
                                "severity": "medium",
                                "title": f"SSL certificate expires in {days_remaining} days",
                                "detail": f"Certificate expires on {not_after_str}.",
                                "fix": "Plan SSL certificate renewal.",
                                "url": url,
                                "evidence": {"not_after": not_after_str, "days_remaining": days_remaining},
                                "confidence": "verified",
                            })

                # Weak TLS protocol
                if protocol and protocol in ("TLSv1", "TLSv1.1"):
                    findings.append({
                        "engine": "security",
                        "category": "tls",
                        "kind": "weak_tls_protocol",
                        "severity": "high",
                        "title": f"Weak TLS protocol: {protocol}",
                        "detail": f"The server uses {protocol} which is deprecated and insecure.",
                        "fix": "Configure the server to use TLS 1.2 or TLS 1.3 only.",
                        "url": url,
                        "evidence": {"protocol": protocol},
                        "confidence": "verified",
                    })

    except ssl.SSLCertVerificationError as e:
        findings.append({
            "engine": "security",
            "category": "tls",
            "kind": "cert_verification_failed",
            "severity": "critical",
            "title": "SSL certificate verification failed",
            "detail": f"Certificate verification error: {e}",
            "fix": "Ensure the SSL certificate is valid and properly configured.",
            "url": url,
            "evidence": {"error": str(e)},
            "confidence": "verified",
        })

    return findings


# ---------------------------------------------------------------------------
# Mixed content and insecure resource loading
# ---------------------------------------------------------------------------

def analyze_mixed_content(page_url: str, resources: list[dict]) -> list[dict]:
    """Check for mixed content on HTTPS pages.

    resources: list of {url: str, type: str} loaded by the page.
    """
    findings: list[dict] = []

    if not page_url.startswith("https://"):
        return findings

    for res in resources:
        res_url = res.get("url", "")
        if res_url.startswith("http://"):
            res_type = res.get("type", "unknown")
            severity = "high" if res_type in ("script", "stylesheet", "iframe") else "medium"
            findings.append({
                "engine": "security",
                "category": "mixed_content",
                "kind": "mixed_content",
                "severity": severity,
                "title": f"Mixed content: {res_type} loaded over HTTP",
                "detail": f"An HTTPS page loads a {res_type} over insecure HTTP: {res_url[:120]}",
                "fix": f"Change the resource URL to HTTPS or use protocol-relative URLs.",
                "url": page_url,
                "evidence": {"resource_url": res_url, "resource_type": res_type},
                "confidence": "verified",
            })

    return findings


# ---------------------------------------------------------------------------
# Sensitive information exposure
# ---------------------------------------------------------------------------

SENSITIVE_FILES = [
    (".env", "Environment configuration file"),
    (".git/config", "Git repository configuration"),
    (".git/HEAD", "Git repository metadata"),
    ("wp-config.php", "WordPress configuration"),
    (".htaccess", "Apache configuration"),
    ("web.config", "IIS configuration"),
    ("phpinfo.php", "PHP information page"),
    (".DS_Store", "macOS directory metadata"),
    ("Thumbs.db", "Windows thumbnail cache"),
    (".svn/entries", "Subversion metadata"),
    ("composer.json", "PHP dependency manifest"),
    ("package.json", "Node.js dependency manifest"),
    (".npmrc", "npm configuration (may contain tokens)"),
    ("Dockerfile", "Docker build instructions"),
    ("docker-compose.yml", "Docker composition"),
    (".dockerenv", "Docker environment indicator"),
    ("server-status", "Apache server status"),
    ("elmah.axd", ".NET error log"),
    ("trace.axd", ".NET trace log"),
]

# Pages that may be meant for the public, such as a sign-in form.
ADMIN_PAGES = [
    ("debug", "Debug endpoint"),
    ("_debug", "Debug endpoint"),
    ("admin", "Admin panel"),
    ("administrator", "Admin panel"),
    ("wp-admin", "WordPress admin"),
    ("wp-login.php", "WordPress login"),
    ("phpmyadmin", "phpMyAdmin database admin"),
    ("adminer.php", "Adminer database admin"),
    ("cpanel", "cPanel hosting admin"),
    ("webmail", "Webmail interface"),
    ("manager/html", "Tomcat manager"),
    ("admin/login", "Admin login page"),
    ("_admin", "Admin panel"),
    ("dashboard", "Dashboard"),
    ("panel", "Control panel"),
    ("console", "Server console"),
]

SENSITIVE_PATHS = SENSITIVE_FILES + ADMIN_PAGES

# What the real thing contains. Other files count when the answer has content and is not an HTML page.
FILE_SIGNATURES = {
    ".env": re.compile(r"^\s*(?:export\s+)?\w+\s*=", re.M),
    ".git/config": re.compile(r"^\s*\[\w+", re.M),
    ".git/HEAD": re.compile(r"^(?:ref:|[0-9a-f]{40})"),
    "wp-config.php": re.compile(r"<\?php|DB_PASSWORD"),  # source code: a server that runs it prints nothing
    "phpinfo.php": re.compile(r"phpinfo\(\)|PHP Version"),
    "server-status": re.compile(r"Apache Server Status"),
    "elmah.axd": re.compile(r"Error Log for"),
    "trace.axd": re.compile(r"Application Trace"),
    "console": re.compile(r"Interactive Console|Werkzeug"),
}
HTML_PAGE = re.compile(r"\s*(?:<!--.*?-->\s*)*<(?:!doctype html|html|head|body)\b", re.I | re.S)
PASSWORD_FIELD = re.compile(r"<input\b[^>]*\btype\s*=\s*[\"']?password\b", re.I)

SENSITIVE_CONTENT_PATTERNS = [
    (re.compile(r"(?:password|passwd|pwd)\s*[:=]\s*\S+", re.I), "Password in page source"),
    (re.compile(r"(?:api[_-]?key|apikey|secret[_-]?key)\s*[:=]\s*['\"]?\w{16,}", re.I), "API key in page source"),
    (re.compile(r"(?:aws_access_key_id|aws_secret_access_key)\s*=", re.I), "AWS credentials in page source"),
    (re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"), "Private key in page source"),
    (re.compile(r"(?:mysql|postgres|mongodb)://\w+:\w+@"), "Database connection string in page source"),
]


def is_exposed_file(item: dict) -> bool:
    """True when the address itself returns the sensitive content, not a redirect, an HTML page or an empty answer."""
    body, signature = item.get("body"), FILE_SIGNATURES.get(item["path"])
    if item.get("redirected"):
        return False
    if body is None:  # the content was not read: only the declared type is known
        return item["path"] not in dict(ADMIN_PAGES) and "html" not in item.get("content_type", "")
    if signature:
        return bool(signature.search(body))
    return item["path"] not in dict(ADMIN_PAGES) and bool(body.strip()) and not HTML_PAGE.match(body)


def analyze_exposed_paths(accessible_paths: list[dict]) -> list[dict]:
    """Tell really exposed files (high) from admin pages and sign-in forms that merely answer (notes).

    accessible_paths: list of {path, status, content_type, redirected, body}. The body is only looked at here,
    never stored: it may hold secrets.
    """
    findings: list[dict] = []
    sensitive_lookup = dict(SENSITIVE_PATHS)
    pages: dict[str, list[dict]] = {"admin_login_reachable": [], "admin_page_reachable": []}

    for item in accessible_paths:
        path, status, body = item.get("path", ""), item.get("status", 0), item.get("body")
        if status >= 400 or path not in sensitive_lookup:
            continue
        seen = {"path": path, "status": status, "content_type": item.get("content_type", ""),
                "redirected": bool(item.get("redirected"))}
        if is_exposed_file(item):
            findings.append({
                "engine": "security",
                "category": "exposure",
                "kind": "sensitive_path_exposed",
                "severity": "high",
                "title": f"Sensitive file accessible: /{path}",
                "detail": f"{sensitive_lookup[path]} is publicly accessible (HTTP {status}).",
                "fix": f"Block access to /{path} in the web server configuration.",
                "url": path,
                "evidence": seen,
                "confidence": "suspected" if body is None else "verified",
            })
        elif path in dict(ADMIN_PAGES):
            if PASSWORD_FIELD.search(body or ""):
                pages["admin_login_reachable"].append(seen)
            elif not seen["redirected"]:
                pages["admin_page_reachable"].append(seen)

    for kind, title, detail, fix, confidence in (
        ("admin_login_reachable", "Admin sign-in page is open to the public",
         "These addresses show a sign-in form to any visitor: {paths}.",
         "Limit the page to known addresses or add two-step sign-in if the public does not need it.", "verified"),
        ("admin_page_reachable", "Admin-style address answers without a sign-in form",
         "These addresses answer, and no password field was seen in their HTML: {paths}. The page may be public on "
         "purpose, or show its sign-in form with JavaScript.",
         "Open each address in a private window and confirm that nothing is shown before signing in.", "suspected"),
    ):
        if pages[kind]:
            paths = ", ".join("/" + p["path"] for p in pages[kind])
            findings.append({
                "engine": "security", "category": "exposure", "kind": kind, "severity": "info", "title": title,
                "detail": detail.format(paths=paths), "fix": fix, "url": pages[kind][0]["path"],
                "evidence": {"paths": paths, "pages": pages[kind]}, "confidence": confidence,
            })

    return findings


def analyze_page_source_secrets(html: str, url: str) -> list[dict]:
    """Scan page HTML for accidentally exposed secrets."""
    findings: list[dict] = []

    for pattern, description in SENSITIVE_CONTENT_PATTERNS:
        matches = pattern.findall(html[:500_000])  # limit scan size
        if matches:
            # Redact the actual value
            sample = matches[0][:40] + "..." if len(matches[0]) > 40 else matches[0]
            findings.append({
                "engine": "security",
                "category": "exposure",
                "kind": "secret_in_source",
                "severity": "critical",
                "title": description,
                "detail": f"Found what appears to be sensitive data in the page source.",
                "fix": "Remove sensitive data from client-visible code. Use environment variables.",
                "url": url,
                "evidence": {"pattern": description, "matches_count": len(matches)},
                "confidence": "suspected",
            })

    return findings


# ---------------------------------------------------------------------------
# Form security analysis
# ---------------------------------------------------------------------------

def analyze_form_security(forms: list[dict], page_url: str, cookies: list[dict] | None = None) -> list[dict]:
    """Analyze forms for security issues.

    cookies: the browser's cookies for this site, when known. Another site can only misuse a form if the browser sends
    a cookie along, which SameSite=Lax or Strict prevents for POST.

    forms: list of {action: str, method: str, fields: [{name, type}], has_csrf: bool}
    """
    findings: list[dict] = []
    is_https = page_url.startswith("https://")

    for i, form in enumerate(forms):
        action = form.get("action", "")
        method = (form.get("method", "get")).lower()
        fields = form.get("fields", [])
        has_csrf = form.get("has_csrf", False)

        # Form submits to HTTP from HTTPS page
        if is_https and action.startswith("http://"):
            findings.append({
                "engine": "security",
                "category": "forms",
                "kind": "form_insecure_action",
                "severity": "high",
                "title": f"Form submits to insecure HTTP",
                "detail": "A form on an HTTPS page submits data over insecure HTTP.",
                "fix": "Change the form action to use HTTPS.",
                "url": page_url,
                "evidence": {"form_index": i, "action": action[:200], "method": method},
                "confidence": "verified",
            })

        # Sensitive fields without HTTPS
        has_password = any(f.get("type") == "password" for f in fields)
        has_credit_card = any(
            re.search(r"card|credit|cvv|ccnum", f.get("name", ""), re.I)
            for f in fields
        )

        if has_password and not is_https:
            findings.append({
                "engine": "security",
                "category": "forms",
                "kind": "password_over_http",
                "severity": "critical",
                "title": "Password field on non-HTTPS page",
                "detail": "A login/password form is served over insecure HTTP. "
                          "Credentials can be intercepted.",
                "fix": "Serve this page over HTTPS.",
                "url": page_url,
                "evidence": {"form_index": i, "has_password": True},
                "confidence": "verified",
            })

        if has_credit_card and not is_https:
            findings.append({
                "engine": "security",
                "category": "forms",
                "kind": "payment_over_http",
                "severity": "critical",
                "title": "Payment form on non-HTTPS page",
                "detail": "A form with payment fields is served over insecure HTTP.",
                "fix": "Serve payment pages over HTTPS.",
                "url": page_url,
                "evidence": {"form_index": i, "has_credit_card": True},
                "confidence": "verified",
            })

        # POST form without CSRF token
        safe = bool(cookies) and all(str(c.get("sameSite") or c.get("same_site") or "").lower() in ("lax", "strict") for c in cookies)
        if method == "post" and not has_csrf and (has_password or has_credit_card or len(fields) > 1):
            findings.append({
                "engine": "security",
                "category": "forms",
                "kind": "form_no_csrf",
                "severity": "info" if safe else "medium",
                "title": "POST form without CSRF protection",
                "detail": "A POST form with sensitive fields has no visible CSRF token.",
                "fix": "Add a CSRF token to protect against cross-site request forgery.",
                "url": page_url,
                "evidence": {"form_index": i, "method": "POST", "field_count": len(fields),
                             "form_action": urlsplit(action).path[:200]},
                "confidence": "suspected",
            })

        # Autocomplete on password fields
        for field in fields:
            if field.get("type") == "password" and field.get("autocomplete") != "off":
                name = field.get("name", "password")
                if field.get("autocomplete") not in ("new-password", "current-password"):
                    findings.append({
                        "engine": "security",
                        "category": "forms",
                        "kind": "password_autocomplete",
                        "severity": "low",
                        "title": f"Password field '{name}' allows autocomplete",
                        "detail": "Password may be stored in browser autocomplete.",
                        "fix": 'Set autocomplete="new-password" or "current-password".',
                        "url": page_url,
                        "evidence": {"field": name, "autocomplete": field.get("autocomplete", "unset")},
                        "confidence": "verified",
                    })

    return findings


# ---------------------------------------------------------------------------
# CSP directive-level analysis
# ---------------------------------------------------------------------------

CSP_DANGEROUS_SOURCES = {"*", "data:", "blob:", "http:", "https:"}

def policy_in_page(html: str) -> str:
    """The Content-Security-Policy that a page gives in a <meta> element: browsers obey it like the header."""
    for tag in re.findall(r"<meta\b[^>]*>", html or "", re.I):
        attrs = {k.lower(): unescape(a or b) for k, a, b in re.findall(r"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)}
        if attrs.get("http-equiv", "").lower() == "content-security-policy":
            return attrs.get("content", "")
    return ""


def analyze_csp_directives(csp_value: str, url: str) -> list[dict]:
    """Deep analysis of CSP directives beyond presence/absence."""
    findings: list[dict] = []
    if not csp_value:
        return findings

    directives: dict[str, list[str]] = {}
    for part in csp_value.split(";"):
        part = part.strip()
        if not part:
            continue
        tokens = part.split()
        if tokens:
            directives[tokens[0].lower()] = [t.lower() for t in tokens[1:]]

    # No default-src fallback
    if "default-src" not in directives:
        findings.append({
            "engine": "security", "category": "csp", "kind": "csp_no_default_src",
            "severity": "medium",
            "title": "CSP missing default-src directive",
            "detail": "Without default-src, unspecified resource types have no restriction.",
            "fix": "Add default-src 'self' as a baseline fallback.",
            "url": url, "evidence": {"directive": "default-src", "present": False},
            "confidence": "verified",
        })

    # Wildcard or overly permissive sources in critical directives
    for directive in ("script-src", "default-src", "object-src"):
        sources = directives.get(directive, [])
        dangerous = [s for s in sources if s in CSP_DANGEROUS_SOURCES]
        if dangerous:
            findings.append({
                "engine": "security", "category": "csp",
                "kind": f"csp_permissive_{directive.replace('-', '_')}",
                "severity": "high" if directive == "script-src" else "medium",
                "title": f"CSP {directive} allows dangerous sources",
                "detail": f"The {directive} directive includes {', '.join(dangerous)} which is overly permissive.",
                "fix": f"Restrict {directive} to specific trusted origins.",
                "url": url, "evidence": {"directive": directive, "dangerous_sources": dangerous},
                "confidence": "verified",
            })

    # object-src not restricted (Flash/plugin attacks)
    if "object-src" not in directives and "'none'" not in directives.get("default-src", []):
        findings.append({
            "engine": "security", "category": "csp", "kind": "csp_no_object_src",
            "severity": "medium",
            "title": "CSP does not restrict object-src",
            "detail": "Without object-src 'none', plugin-based attacks (Flash) may still be possible.",
            "fix": "Add object-src 'none' to block plugin content.",
            "url": url, "evidence": {"directive": "object-src", "present": False},
            "confidence": "verified",
        })

    # base-uri not restricted (base tag injection)
    if "base-uri" not in directives:
        findings.append({
            "engine": "security", "category": "csp", "kind": "csp_no_base_uri",
            "severity": "low",
            "title": "CSP does not restrict base-uri",
            "detail": "Without base-uri, an attacker who injects a <base> tag can redirect relative URLs.",
            "fix": "Add base-uri 'self' or base-uri 'none'.",
            "url": url, "evidence": {"directive": "base-uri", "present": False},
            "confidence": "verified",
        })

    # frame-ancestors vs X-Frame-Options
    if "frame-ancestors" not in directives:
        findings.append({
            "engine": "security", "category": "csp", "kind": "csp_no_frame_ancestors",
            "severity": "low",
            "title": "CSP does not set frame-ancestors",
            "detail": "frame-ancestors in CSP is the modern replacement for X-Frame-Options.",
            "fix": "Add frame-ancestors 'self' (or 'none') to prevent clickjacking.",
            "url": url, "evidence": {"directive": "frame-ancestors", "present": False},
            "confidence": "verified",
        })

    return findings


# ---------------------------------------------------------------------------
# CORS misconfiguration analysis
# ---------------------------------------------------------------------------

def analyze_cors(headers: dict[str, str], url: str) -> list[dict]:
    """Analyze CORS headers for dangerous misconfigurations."""
    findings: list[dict] = []
    lower = {k.lower(): v for k, v in headers.items()}
    acao = lower.get("access-control-allow-origin", "")
    if not acao:
        return findings

    acac = lower.get("access-control-allow-credentials", "").lower()

    # Wildcard with credentials — browsers block this, but it's a misconfiguration signal
    if acao == "*" and acac == "true":
        findings.append({
            "engine": "security", "category": "cors", "kind": "cors_wildcard_credentials",
            "severity": "high",
            "title": "CORS: wildcard origin with credentials",
            "detail": "Access-Control-Allow-Origin: * with Allow-Credentials: true is invalid "
                      "but signals a misconfigured CORS policy that may reflect any origin.",
            "fix": "Set an explicit allowed origin list; never combine * with credentials.",
            "url": url, "evidence": {"acao": acao, "acac": acac},
            "confidence": "verified",
        })

    # Null origin allowed with credentials
    if acao == "null" and acac == "true":
        findings.append({
            "engine": "security", "category": "cors", "kind": "cors_null_origin",
            "severity": "high",
            "title": "CORS allows null origin with credentials",
            "detail": "The 'null' origin can be forged via sandboxed iframes. Allowing it with "
                      "credentials enables cross-origin data theft.",
            "fix": "Never allow the null origin with credentials.",
            "url": url, "evidence": {"acao": "null", "acac": acac},
            "confidence": "verified",
        })

    # Overly permissive: any non-self origin with credentials
    if acac == "true" and acao not in ("*", "null"):
        parsed = urlsplit(url)
        own_origin = f"{parsed.scheme}://{parsed.netloc}"
        if acao != own_origin:
            findings.append({
                "engine": "security", "category": "cors", "kind": "cors_third_party_credentials",
                "severity": "medium",
                "title": f"CORS allows credentials to external origin",
                "detail": f"Credentials are shared with {acao}, which is not the page's own origin.",
                "fix": "Verify that this external origin is trusted. Avoid reflecting the Origin header.",
                "url": url, "evidence": {"acao": acao, "own_origin": own_origin, "acac": acac},
                "confidence": "suspected",
            })

    return findings


# ---------------------------------------------------------------------------
# Cookie scope analysis
# ---------------------------------------------------------------------------

def analyze_cookie_scope(cookies: list[dict], page_url: str) -> list[dict]:
    """Check for overly broad cookie domains and paths."""
    findings: list[dict] = []
    parsed = urlsplit(page_url)
    page_host = parsed.hostname or ""

    for cookie in cookies:
        name = cookie.get("name", "")
        domain = cookie.get("domain", "")
        path = cookie.get("path", "/")

        # Cookie set on a parent domain (e.g., .example.com instead of www.example.com)
        if domain.startswith(".") and SESSION_COOKIE_PATTERNS.search(name):
            if page_host != domain.lstrip(".") and page_host.endswith(domain.lstrip(".")):
                findings.append({
                    "engine": "security", "category": "cookies", "kind": "cookie_broad_domain",
                    "severity": "medium",
                    "title": f"Session cookie '{name}' set on broad domain",
                    "detail": f"Cookie domain '{domain}' shares the cookie with all subdomains, "
                              f"increasing the attack surface if any subdomain is compromised.",
                    "fix": f"Set the cookie domain to the specific host ({page_host}).",
                    "url": page_url,
                    "evidence": {"cookie": name, "domain": domain, "page_host": page_host},
                    "confidence": "suspected",
                })

        # Overly broad path on session cookies
        if path == "/" and SESSION_COOKIE_PATTERNS.search(name):
            # This is common and expected for session cookies, so info only
            pass  # do not flag — path=/ is standard for sessions

    return findings


# ---------------------------------------------------------------------------
# Subresource Integrity (SRI) checks
# ---------------------------------------------------------------------------

def analyze_sri(resources: list[dict], url: str) -> list[dict]:
    """Check that third-party scripts and stylesheets use SRI."""
    findings: list[dict] = []
    parsed = urlsplit(url)
    own_origin = f"{parsed.scheme}://{parsed.netloc}"

    for res in resources:
        res_url = res.get("url", "")
        res_type = res.get("type", "")
        has_integrity = res.get("integrity", False)

        if res_type not in ("script", "stylesheet"):
            continue
        if not res_url.startswith("http"):
            continue
        if res_url.startswith(own_origin):
            continue  # same-origin resources don't need SRI

        if not has_integrity:
            findings.append({
                "engine": "security", "category": "sri", "kind": "missing_sri",
                "severity": "medium",
                "title": f"Third-party {res_type} without SRI",
                "detail": f"A {res_type} loaded from {urlsplit(res_url).netloc} has no integrity attribute. "
                          f"If the CDN is compromised, malicious code could execute.",
                "fix": f"Add an integrity attribute with a SHA-256/384/512 hash.",
                "url": url,
                "evidence": {"resource_url": res_url[:200], "resource_type": res_type},
                "confidence": "verified",
            })

    return findings


# ---------------------------------------------------------------------------
# OWASP indicators (passive, evidence-based)
# ---------------------------------------------------------------------------

SQL_ERROR_PATTERNS = [
    re.compile(r"you have an error in your sql syntax", re.I),
    re.compile(r"unclosed quotation mark after the character string", re.I),
    re.compile(r"pg_query\(\).*ERROR", re.I),
    re.compile(r"mysql_fetch_array\(\)", re.I),
    re.compile(r"ORA-\d{5}", re.I),
    re.compile(r"Microsoft OLE DB Provider for SQL Server", re.I),
    re.compile(r"sqlite3\.OperationalError", re.I),
    re.compile(r"SQLSTATE\[\d+\]", re.I),
]

STACK_TRACE_PATTERNS = [
    re.compile(r"Traceback \(most recent call last\)", re.I),
    re.compile(r"at [\w.]+\.java:\d+\)", re.I),
    re.compile(r"Exception in thread", re.I),
    re.compile(r"<b>Fatal error</b>.*on line <b>\d+</b>", re.I),
    re.compile(r"Stack Trace:.*at System\.", re.I | re.S),
]

def analyze_error_disclosure(html: str, url: str) -> list[dict]:
    """Detect SQL errors, stack traces, and debug info in page source (OWASP A05)."""
    findings: list[dict] = []
    sample = html[:500_000]

    for pat in SQL_ERROR_PATTERNS:
        if pat.search(sample):
            findings.append({
                "engine": "security", "category": "owasp", "kind": "sql_error_disclosure",
                "severity": "high",
                "title": "SQL error message exposed in page",
                "detail": "Database error messages visible to users reveal schema info and "
                          "may indicate SQL injection vulnerability (OWASP A03).",
                "fix": "Show generic error pages in production. Log details server-side only.",
                "url": url, "evidence": {"pattern": pat.pattern[:60]},
                "confidence": "verified",
            })
            break  # one finding per page

    for pat in STACK_TRACE_PATTERNS:
        if pat.search(sample):
            findings.append({
                "engine": "security", "category": "owasp", "kind": "stack_trace_disclosure",
                "severity": "medium",
                "title": "Stack trace exposed in page",
                "detail": "Application stack traces reveal internal paths, library versions, and "
                          "code structure (OWASP A05: Security Misconfiguration).",
                "fix": "Disable debug mode in production. Use custom error pages.",
                "url": url, "evidence": {"pattern": pat.pattern[:60]},
                "confidence": "verified",
            })
            break

    return findings


def analyze_open_redirect_risk(url: str, links: list[dict]) -> list[dict]:
    """Detect URL parameters that look like open redirect vectors (OWASP A01)."""
    findings: list[dict] = []
    from urllib.parse import parse_qs, urlsplit as _urlsplit
    parsed = _urlsplit(url)
    params = parse_qs(parsed.query)

    redirect_params = {"redirect", "url", "next", "return", "returnurl", "redirect_uri",
                       "return_to", "redir", "destination", "go", "target", "link", "out"}

    for key, values in params.items():
        if key.lower() in redirect_params:
            for val in values:
                if val.startswith("http://") or val.startswith("https://") or val.startswith("//"):
                    findings.append({
                        "engine": "security", "category": "owasp",
                        "kind": "open_redirect_risk",
                        "severity": "medium",
                        "title": f"Potential open redirect via '{key}' parameter",
                        "detail": f"URL parameter '{key}' contains an external URL. If the server "
                                  f"redirects to this value without validation, it's an open redirect (OWASP A01).",
                        "fix": "Validate redirect targets against an allowlist of internal paths.",
                        "url": url,
                        "evidence": {"param": key, "value": val[:200]},
                        "confidence": "suspected",
                    })
                    break  # one per param

    return findings


# ---------------------------------------------------------------------------
# Aggregate security score
# ---------------------------------------------------------------------------

SEVERITY_WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3}


def security_score(findings: list[dict]) -> int:
    """Calculate a security score from 0 (worst) to 100 (no findings).

    Methodology: start at 100, subtract weighted penalties per finding,
    capped at 0. The score is a summary indicator, not a guarantee.
    """
    penalty = 0
    for f in findings:
        sev = f.get("severity", "low")
        penalty += SEVERITY_WEIGHTS.get(sev, 3)
    return max(0, 100 - penalty)


# ---------------------------------------------------------------------------
# robots.txt analysis
# ---------------------------------------------------------------------------

SENSITIVE_DISALLOW_PATTERNS = [
    re.compile(r"/admin", re.I),
    re.compile(r"/login", re.I),
    re.compile(r"/api/", re.I),
    re.compile(r"/internal", re.I),
    re.compile(r"/private", re.I),
    re.compile(r"/secret", re.I),
    re.compile(r"/backup", re.I),
    re.compile(r"/debug", re.I),
    re.compile(r"/staging", re.I),
    re.compile(r"/test", re.I),
    re.compile(r"/\.env", re.I),
    re.compile(r"/config", re.I),
    re.compile(r"/cgi-bin", re.I),
]


def analyze_robots_txt(body: str, base_url: str) -> tuple[list[dict], list[str]]:
    """Analyze robots.txt content for information disclosure.

    Returns (findings, sitemap_urls).
    """
    findings: list[dict] = []
    if not body or not body.strip():
        findings.append({
            "engine": "security",
            "category": "exposure",
            "kind": "robots_missing",
            "severity": "info",
            "title": "No robots.txt found",
            "detail": "The site has no robots.txt. While optional, it helps control crawler access.",
            "fix": "Consider adding a robots.txt to manage search engine indexing.",
            "url": base_url,
            "evidence": {},
            "confidence": "verified",
        })
        return findings, []

    disallow_lines = []
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("disallow:"):
            path = stripped.split(":", 1)[1].strip()
            if path:
                disallow_lines.append(path)

    exposed_sensitive = []
    for path in disallow_lines:
        for pattern in SENSITIVE_DISALLOW_PATTERNS:
            if pattern.search(path):
                exposed_sensitive.append(path)
                break

    if exposed_sensitive:
        findings.append({
            "engine": "security",
            "category": "exposure",
            "kind": "robots_sensitive_paths",
            "severity": "medium",
            "title": f"robots.txt reveals {len(exposed_sensitive)} sensitive paths",
            "detail": (
                "Disallow entries in robots.txt can reveal internal paths to attackers. "
                f"Found: {', '.join(exposed_sensitive[:5])}"
                + (f" and {len(exposed_sensitive) - 5} more" if len(exposed_sensitive) > 5 else "")
            ),
            "fix": "Use authentication instead of robots.txt to protect sensitive paths.",
            "url": base_url + "/robots.txt",
            "evidence": {"paths": exposed_sensitive[:10], "total": len(exposed_sensitive)},
            "confidence": "verified",
        })

    allow_all = any(
        line.strip().lower() in ("user-agent: *", "allow: /")
        for line in body.splitlines()
    ) and not disallow_lines
    if allow_all:
        findings.append({
            "engine": "security",
            "category": "exposure",
            "kind": "robots_allows_all",
            "severity": "info",
            "title": "robots.txt allows all crawlers unrestricted access",
            "detail": "No Disallow directives found. All site content is indexed.",
            "fix": "Review whether sensitive sections should be restricted from crawlers.",
            "url": base_url + "/robots.txt",
            "evidence": {},
            "confidence": "verified",
        })

    sitemap_lines = [
        line.strip().split(":", 1)[1].strip()
        for line in body.splitlines()
        if line.strip().lower().startswith("sitemap:")
    ]

    return findings, sitemap_lines


# ---------------------------------------------------------------------------
# Sitemap analysis
# ---------------------------------------------------------------------------

def analyze_sitemap(body: str, sitemap_url: str, base_url: str) -> list[dict]:
    """Analyze sitemap XML for information disclosure and structure."""
    findings: list[dict] = []
    if not body or not body.strip():
        return findings

    urls_found = re.findall(r"<loc>\s*(.*?)\s*</loc>", body, re.I)
    if not urls_found:
        return findings

    sensitive_in_sitemap = []
    for url in urls_found:
        for pattern in SENSITIVE_DISALLOW_PATTERNS:
            if pattern.search(url):
                sensitive_in_sitemap.append(url)
                break

    if sensitive_in_sitemap:
        findings.append({
            "engine": "security",
            "category": "exposure",
            "kind": "sitemap_sensitive_urls",
            "severity": "medium",
            "title": f"Sitemap exposes {len(sensitive_in_sitemap)} sensitive URLs",
            "detail": (
                "The sitemap.xml lists URLs that appear to be internal or sensitive. "
                f"Found: {', '.join(sensitive_in_sitemap[:3])}"
                + (f" and {len(sensitive_in_sitemap) - 3} more" if len(sensitive_in_sitemap) > 3 else "")
            ),
            "fix": "Remove internal URLs from the sitemap and restrict access with authentication.",
            "url": sitemap_url,
            "evidence": {"urls": sensitive_in_sitemap[:10], "total_urls": len(urls_found)},
            "confidence": "verified",
        })

    if len(urls_found) > 0:
        findings.append({
            "engine": "security",
            "category": "exposure",
            "kind": "sitemap_enumeration",
            "severity": "info",
            "title": f"Sitemap lists {len(urls_found)} URLs",
            "detail": f"The sitemap provides a directory of {len(urls_found)} pages for search engines.",
            "fix": "Ensure no internal or draft pages appear in the sitemap.",
            "url": sitemap_url,
            "evidence": {"url_count": len(urls_found)},
            "confidence": "verified",
        })

    return findings
