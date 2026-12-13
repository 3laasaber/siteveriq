"""Engine 07 – AI Security Assistant: the owl chatbot that explains findings.

Works in two modes:
1. Template-based (always available): pre-written explanations for known finding kinds.
2. AI-enhanced (when provider configured): free-form Q&A about security topics.

Supports:
- Per-finding explanations with bilingual why/fix
- Scan summary with severity breakdown
- Security concept explanations (what-is)
- Fix guidance for specific finding kinds
- Priority recommendations
- General security Q&A
- Conversation history (stateless per request, client manages history)
"""

from __future__ import annotations

from typing import Any


TEMPLATES: dict[str, dict] = {
    "explain": {
        "en": "Here is what this finding means:\n\n**{title}**: {detail}\n\n**Why it matters**: {why}\n\n**How to fix it**: {fix}",
        "ar": "\u0625\u0644\u064a\u0643 \u0645\u0627 \u062a\u0639\u0646\u064a\u0647 \u0647\u0630\u0647 \u0627\u0644\u0646\u062a\u064a\u062c\u0629:\n\n**{title}**: {detail}\n\n**\u0644\u0645\u0627\u0630\u0627 \u0647\u064a \u0645\u0647\u0645\u0629**: {why}\n\n**\u0643\u064a\u0641 \u062a\u0635\u0644\u062d\u0647\u0627**: {fix}",
    },
    "summary": {
        "en": "Your scan found {total} issues: {high} high, {medium} medium, {low} low severity. Focus on the high-severity items first \u2014 they represent the greatest risk to your site.",
        "ar": "\u0648\u062c\u062f \u0641\u062d\u0635\u0643 {total} \u0645\u0634\u0643\u0644\u0629: {high} \u0639\u0627\u0644\u064a\u0629\u060c {medium} \u0645\u062a\u0648\u0633\u0637\u0629\u060c {low} \u0645\u0646\u062e\u0641\u0636\u0629 \u0627\u0644\u062e\u0637\u0648\u0631\u0629. \u0631\u0643\u0651\u0632 \u0639\u0644\u0649 \u0627\u0644\u0639\u0646\u0627\u0635\u0631 \u0639\u0627\u0644\u064a\u0629 \u0627\u0644\u062e\u0637\u0648\u0631\u0629 \u0623\u0648\u0644\u0627\u064b \u2014 \u0641\u0647\u064a \u062a\u0645\u062b\u0644 \u0623\u0643\u0628\u0631 \u062e\u0637\u0631 \u0639\u0644\u0649 \u0645\u0648\u0642\u0639\u0643.",
    },
    "fallback": {
        "en": "I can help explain your scan findings. Try asking:\n- \"What does this finding mean?\"\n- \"How do I fix {kind}?\"\n- \"Give me a summary of my scan\"\n- \"What is HSTS?\"\n- \"What should I fix first?\"\n- \"How secure is my site?\"",
        "ar": "\u064a\u0645\u0643\u0646\u0646\u064a \u0645\u0633\u0627\u0639\u062f\u062a\u0643 \u0641\u064a \u0634\u0631\u062d \u0646\u062a\u0627\u0626\u062c \u0641\u062d\u0635\u0643. \u062c\u0631\u0651\u0628:\n- \"\u0645\u0627\u0630\u0627 \u062a\u0639\u0646\u064a \u0647\u0630\u0647 \u0627\u0644\u0646\u062a\u064a\u062c\u0629\u061f\"\n- \"\u0643\u064a\u0641 \u0623\u0635\u0644\u062d {kind}\u061f\"\n- \"\u0623\u0639\u0637\u0646\u064a \u0645\u0644\u062e\u0635 \u0641\u062d\u0635\u064a\"\n- \"\u0645\u0627 \u0647\u0648 HSTS\u061f\"\n- \"\u0625\u064a\u0647 \u0627\u0644\u0644\u064a \u0623\u0635\u0644\u062d\u0647 \u0627\u0644\u0623\u0648\u0644\u061f\"\n- \"\u0645\u0648\u0642\u0639\u064a \u0622\u0645\u0646 \u0623\u062f \u0625\u064a\u0647\u061f\"",
    },
}

SECURITY_KNOWLEDGE: dict[str, dict[str, str]] = {
    "hsts": {
        "en": "**HSTS (HTTP Strict Transport Security)** tells browsers to always use HTTPS. Without it, attackers can intercept the first HTTP request and redirect users to a fake site (SSL stripping attack).\n\n**How to add it**: Set the `Strict-Transport-Security` header with `max-age=31536000; includeSubDomains`.",
        "ar": "**HSTS** \u064a\u062e\u0628\u0631 \u0627\u0644\u0645\u062a\u0635\u0641\u062d\u0627\u062a \u0628\u0627\u0633\u062a\u062e\u062f\u0627\u0645 HTTPS \u062f\u0627\u0626\u0645\u0627\u064b. \u0628\u062f\u0648\u0646\u0647\u060c \u064a\u0645\u0643\u0646 \u0644\u0644\u0645\u0647\u0627\u062c\u0645\u064a\u0646 \u0627\u0639\u062a\u0631\u0627\u0636 \u0623\u0648\u0644 \u0637\u0644\u0628 HTTP \u0648\u0625\u0639\u0627\u062f\u0629 \u062a\u0648\u062c\u064a\u0647 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645\u064a\u0646 \u0625\u0644\u0649 \u0645\u0648\u0642\u0639 \u0645\u0632\u064a\u0641.\n\n**\u0643\u064a\u0641 \u062a\u0636\u064a\u0641\u0647**: \u0627\u0636\u0628\u0637 \u0631\u0623\u0633 `Strict-Transport-Security` \u0628\u0642\u064a\u0645\u0629 `max-age=31536000; includeSubDomains`.",
    },
    "csp": {
        "en": "**CSP (Content Security Policy)** controls which resources can load on your page. It's your strongest defense against XSS attacks.\n\n**How to add it**: Start with `Content-Security-Policy: default-src 'self'` and gradually whitelist trusted sources.",
        "ar": "**CSP (\u0633\u064a\u0627\u0633\u0629 \u0623\u0645\u0627\u0646 \u0627\u0644\u0645\u062d\u062a\u0648\u0649)** \u062a\u062a\u062d\u0643\u0645 \u0641\u064a \u0627\u0644\u0645\u0648\u0627\u0631\u062f \u0627\u0644\u062a\u064a \u064a\u0645\u0643\u0646 \u062a\u062d\u0645\u064a\u0644\u0647\u0627 \u0639\u0644\u0649 \u0635\u0641\u062d\u062a\u0643. \u0647\u064a \u0623\u0642\u0648\u0649 \u062f\u0641\u0627\u0639 \u0636\u062f \u0647\u062c\u0645\u0627\u062a XSS.\n\n**\u0643\u064a\u0641 \u062a\u0636\u064a\u0641\u0647\u0627**: \u0627\u0628\u062f\u0623 \u0628\u0640 `Content-Security-Policy: default-src 'self'` \u0648\u0623\u0636\u0641 \u0627\u0644\u0645\u0635\u0627\u062f\u0631 \u0627\u0644\u0645\u0648\u062b\u0648\u0642\u0629 \u062a\u062f\u0631\u064a\u062c\u064a\u0627\u064b.",
    },
    "xss": {
        "en": "**XSS (Cross-Site Scripting)** lets attackers inject malicious scripts into your pages. Victims' browsers execute the script, stealing cookies, tokens, or personal data.\n\n**Prevention**: Use CSP headers, sanitize all user input, and encode output.",
        "ar": "**XSS (\u0627\u0644\u0628\u0631\u0645\u062c\u0629 \u0639\u0628\u0631 \u0627\u0644\u0645\u0648\u0627\u0642\u0639)** \u064a\u0633\u0645\u062d \u0644\u0644\u0645\u0647\u0627\u062c\u0645\u064a\u0646 \u0628\u062d\u0642\u0646 \u0633\u0643\u0631\u0628\u062a\u0627\u062a \u0636\u0627\u0631\u0629 \u0641\u064a \u0635\u0641\u062d\u0627\u062a\u0643. \u0645\u062a\u0635\u0641\u062d\u0627\u062a \u0627\u0644\u0636\u062d\u0627\u064a\u0627 \u062a\u0646\u0641\u0630 \u0627\u0644\u0633\u0643\u0631\u0628\u062a \u0648\u062a\u0633\u0631\u0642 \u0627\u0644\u0643\u0648\u0643\u064a\u0632 \u0623\u0648 \u0627\u0644\u062a\u0648\u0643\u0646\u0632 \u0623\u0648 \u0627\u0644\u0628\u064a\u0627\u0646\u0627\u062a \u0627\u0644\u0634\u062e\u0635\u064a\u0629.\n\n**\u0627\u0644\u0648\u0642\u0627\u064a\u0629**: \u0627\u0633\u062a\u062e\u062f\u0645 \u0631\u0624\u0648\u0633 CSP\u060c \u0648\u0646\u0638\u0651\u0641 \u0643\u0644 \u0645\u062f\u062e\u0644\u0627\u062a \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645\u060c \u0648\u0634\u0641\u0651\u0631 \u0627\u0644\u0645\u062e\u0631\u062c\u0627\u062a.",
    },
    "cors": {
        "en": "**CORS (Cross-Origin Resource Sharing)** controls which external sites can make requests to your API. A misconfigured CORS policy can allow attackers to steal data via a victim's browser.\n\n**Best practice**: Only allow specific trusted origins, never use `Access-Control-Allow-Origin: *` with credentials.",
        "ar": "**CORS** \u064a\u062a\u062d\u0643\u0645 \u0641\u064a \u0627\u0644\u0645\u0648\u0627\u0642\u0639 \u0627\u0644\u062e\u0627\u0631\u062c\u064a\u0629 \u0627\u0644\u062a\u064a \u064a\u0645\u0643\u0646\u0647\u0627 \u0625\u0631\u0633\u0627\u0644 \u0637\u0644\u0628\u0627\u062a \u0644\u0640 API \u0627\u0644\u062e\u0627\u0635 \u0628\u0643. \u0633\u064a\u0627\u0633\u0629 CORS \u062e\u0627\u0637\u0626\u0629 \u064a\u0645\u0643\u0646 \u0623\u0646 \u062a\u0633\u0645\u062d \u0644\u0644\u0645\u0647\u0627\u062c\u0645\u064a\u0646 \u0628\u0633\u0631\u0642\u0629 \u0627\u0644\u0628\u064a\u0627\u0646\u0627\u062a.\n\n**\u0623\u0641\u0636\u0644 \u0645\u0645\u0627\u0631\u0633\u0629**: \u0627\u0633\u0645\u062d \u0641\u0642\u0637 \u0628\u0645\u0635\u0627\u062f\u0631 \u0645\u0648\u062b\u0648\u0642\u0629 \u0645\u062d\u062f\u062f\u0629\u060c \u0644\u0627 \u062a\u0633\u062a\u062e\u062f\u0645 `*` \u0645\u0639 \u0628\u064a\u0627\u0646\u0627\u062a \u0627\u0644\u0627\u0639\u062a\u0645\u0627\u062f.",
    },
    "ssl": {
        "en": "**SSL/TLS** encrypts data between the browser and server. Without it, everything \u2014 passwords, credit cards, personal data \u2014 is sent in plain text.\n\n**Best practice**: Use TLS 1.2+ with strong cipher suites. Free certificates are available from Let's Encrypt.",
        "ar": "**SSL/TLS** \u064a\u0634\u0641\u0651\u0631 \u0627\u0644\u0628\u064a\u0627\u0646\u0627\u062a \u0628\u064a\u0646 \u0627\u0644\u0645\u062a\u0635\u0641\u062d \u0648\u0627\u0644\u062e\u0627\u062f\u0645. \u0628\u062f\u0648\u0646\u0647\u060c \u0643\u0644 \u0634\u064a\u0621 \u2014 \u0643\u0644\u0645\u0627\u062a \u0627\u0644\u0645\u0631\u0648\u0631\u060c \u0628\u0637\u0627\u0642\u0627\u062a \u0627\u0644\u0627\u0626\u062a\u0645\u0627\u0646\u060c \u0627\u0644\u0628\u064a\u0627\u0646\u0627\u062a \u0627\u0644\u0634\u062e\u0635\u064a\u0629 \u2014 \u064a\u064f\u0631\u0633\u0644 \u0643\u0646\u0635 \u0639\u0627\u062f\u064a.\n\n**\u0623\u0641\u0636\u0644 \u0645\u0645\u0627\u0631\u0633\u0629**: \u0627\u0633\u062a\u062e\u062f\u0645 TLS 1.2+ \u0645\u0639 \u062e\u0648\u0627\u0631\u0632\u0645\u064a\u0627\u062a \u062a\u0634\u0641\u064a\u0631 \u0642\u0648\u064a\u0629. \u0634\u0647\u0627\u062f\u0627\u062a \u0645\u062c\u0627\u0646\u064a\u0629 \u0645\u062a\u0627\u062d\u0629 \u0645\u0646 Let's Encrypt.",
    },
    "cookies": {
        "en": "**Cookie Security** depends on three flags:\n- **Secure**: Only sent over HTTPS\n- **HttpOnly**: Not accessible from JavaScript (prevents XSS theft)\n- **SameSite**: Controls cross-site sending (prevents CSRF)\n\nAll session cookies should have all three flags set.",
        "ar": "**\u0623\u0645\u0627\u0646 \u0627\u0644\u0643\u0648\u0643\u064a\u0632** \u064a\u0639\u062a\u0645\u062f \u0639\u0644\u0649 \u062b\u0644\u0627\u062b \u0639\u0644\u0627\u0645\u0627\u062a:\n- **Secure**: \u062a\u064f\u0631\u0633\u0644 \u0641\u0642\u0637 \u0639\u0628\u0631 HTTPS\n- **HttpOnly**: \u0644\u0627 \u064a\u0645\u0643\u0646 \u0627\u0644\u0648\u0635\u0648\u0644 \u0625\u0644\u064a\u0647\u0627 \u0645\u0646 JavaScript (\u062a\u0645\u0646\u0639 \u0633\u0631\u0642\u0629 XSS)\n- **SameSite**: \u062a\u062a\u062d\u0643\u0645 \u0641\u064a \u0627\u0644\u0625\u0631\u0633\u0627\u0644 \u0639\u0628\u0631 \u0627\u0644\u0645\u0648\u0627\u0642\u0639 (\u062a\u0645\u0646\u0639 CSRF)\n\n\u0643\u0644 \u0643\u0648\u0643\u064a\u0632 \u0627\u0644\u062c\u0644\u0633\u0629 \u064a\u062c\u0628 \u0623\u0646 \u062a\u062d\u0645\u0644 \u0627\u0644\u0639\u0644\u0627\u0645\u0627\u062a \u0627\u0644\u062b\u0644\u0627\u062b.",
    },
    "robots": {
        "en": "**robots.txt** tells search engine crawlers which pages to skip. It is **not** a security measure \u2014 it's publicly readable, so listing sensitive paths in Disallow actually reveals them to attackers.\n\n**Best practice**: Use authentication to protect sensitive paths, not robots.txt.",
        "ar": "**robots.txt** \u064a\u062e\u0628\u0631 \u0632\u0648\u0627\u062d\u0641 \u0645\u062d\u0631\u0643\u0627\u062a \u0627\u0644\u0628\u062d\u062b \u0628\u0627\u0644\u0635\u0641\u062d\u0627\u062a \u0627\u0644\u062a\u064a \u064a\u062c\u0628 \u062a\u062e\u0637\u064a\u0647\u0627. **\u0644\u064a\u0633** \u0625\u062c\u0631\u0627\u0621 \u0623\u0645\u0646\u064a \u2014 \u0647\u0648 \u0645\u0642\u0631\u0648\u0621 \u0644\u0644\u0639\u0627\u0645\u0629\u060c \u0644\u0630\u0627 \u0625\u062f\u0631\u0627\u062c \u0627\u0644\u0645\u0633\u0627\u0631\u0627\u062a \u0627\u0644\u062d\u0633\u0627\u0633\u0629 \u0641\u064a Disallow \u064a\u0643\u0634\u0641\u0647\u0627 \u0644\u0644\u0645\u0647\u0627\u062c\u0645\u064a\u0646.\n\n**\u0623\u0641\u0636\u0644 \u0645\u0645\u0627\u0631\u0633\u0629**: \u0627\u0633\u062a\u062e\u062f\u0645 \u0627\u0644\u0645\u0635\u0627\u062f\u0642\u0629 \u0644\u062d\u0645\u0627\u064a\u0629 \u0627\u0644\u0645\u0633\u0627\u0631\u0627\u062a \u0627\u0644\u062d\u0633\u0627\u0633\u0629\u060c \u0644\u064a\u0633 robots.txt.",
    },
    "lcp": {
        "en": "**LCP (Largest Contentful Paint)** measures when the main content appears. A slow LCP means users wait too long to see your page, hurting engagement and SEO.\n\n**How to improve**: Optimize images (use WebP/AVIF), preload critical resources, use a CDN, and minimize render-blocking JS/CSS.",
        "ar": "**LCP (\u0623\u0643\u0628\u0631 \u0631\u0633\u0645 \u0644\u0644\u0645\u062d\u062a\u0648\u0649)** \u064a\u0642\u064a\u0633 \u0645\u062a\u0649 \u064a\u0638\u0647\u0631 \u0627\u0644\u0645\u062d\u062a\u0648\u0649 \u0627\u0644\u0631\u0626\u064a\u0633\u064a. LCP \u0628\u0637\u064a\u0621 \u064a\u0639\u0646\u064a \u0627\u0646\u062a\u0638\u0627\u0631 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645\u064a\u0646 \u0637\u0648\u064a\u0644\u0627\u064b.\n\n**\u0643\u064a\u0641 \u062a\u062d\u0633\u0651\u0646\u0647**: \u062d\u0633\u0651\u0646 \u0627\u0644\u0635\u0648\u0631 (\u0627\u0633\u062a\u062e\u062f\u0645 WebP/AVIF)\u060c \u062d\u0645\u0651\u0644 \u0627\u0644\u0645\u0648\u0627\u0631\u062f \u0627\u0644\u062d\u0631\u062c\u0629 \u0645\u0633\u0628\u0642\u0627\u064b\u060c \u0627\u0633\u062a\u062e\u062f\u0645 CDN\u060c \u0648\u0642\u0644\u0651\u0644 JS/CSS \u0627\u0644\u0645\u0639\u064a\u0642 \u0644\u0644\u0631\u0633\u0645.",
    },
    "cls": {
        "en": "**CLS (Cumulative Layout Shift)** measures visual stability. A high CLS means elements jump around as the page loads, causing users to click the wrong thing.\n\n**How to fix**: Set explicit width/height on images and ads, avoid inserting content above existing content, and use `transform` for animations.",
        "ar": "**CLS (\u0627\u0644\u062a\u062d\u0648\u0644 \u0627\u0644\u062a\u0631\u0627\u0643\u0645\u064a \u0644\u0644\u062a\u062e\u0637\u064a\u0637)** \u064a\u0642\u064a\u0633 \u0627\u0644\u0627\u0633\u062a\u0642\u0631\u0627\u0631 \u0627\u0644\u0628\u0635\u0631\u064a. CLS \u0639\u0627\u0644\u064a \u064a\u0639\u0646\u064a \u0623\u0646 \u0627\u0644\u0639\u0646\u0627\u0635\u0631 \u062a\u0642\u0641\u0632 \u0623\u062b\u0646\u0627\u0621 \u0627\u0644\u062a\u062d\u0645\u064a\u0644.\n\n**\u0643\u064a\u0641 \u062a\u0635\u0644\u062d\u0647**: \u062d\u062f\u062f width/height \u0644\u0644\u0635\u0648\u0631 \u0648\u0627\u0644\u0625\u0639\u0644\u0627\u0646\u0627\u062a\u060c \u062a\u062c\u0646\u0628 \u0625\u062f\u0631\u0627\u062c \u0645\u062d\u062a\u0648\u0649 \u0641\u0648\u0642 \u0627\u0644\u0645\u062d\u062a\u0648\u0649 \u0627\u0644\u0645\u0648\u062c\u0648\u062f.",
    },
    "admin": {
        "en": "**Exposed admin panels** (/admin, /wp-admin, /phpmyadmin) are prime targets for brute-force attacks. Even if login is required, the panel's existence helps attackers focus their efforts.\n\n**Best practice**: Restrict admin panels by IP, use a non-standard URL, and always enforce 2FA.",
        "ar": "**\u0644\u0648\u062d\u0627\u062a \u0627\u0644\u0625\u062f\u0627\u0631\u0629 \u0627\u0644\u0645\u0643\u0634\u0648\u0641\u0629** (/admin, /wp-admin) \u0647\u064a \u0623\u0647\u062f\u0627\u0641 \u0631\u0626\u064a\u0633\u064a\u0629 \u0644\u0647\u062c\u0645\u0627\u062a \u0627\u0644\u0642\u0648\u0629 \u0627\u0644\u0639\u0645\u064a\u0627\u0621. \u062d\u062a\u0649 \u0644\u0648 \u0643\u0627\u0646 \u062a\u0633\u062c\u064a\u0644 \u0627\u0644\u062f\u062e\u0648\u0644 \u0645\u0637\u0644\u0648\u0628\u0627\u064b\u060c \u0648\u062c\u0648\u062f \u0627\u0644\u0644\u0648\u062d\u0629 \u064a\u0633\u0627\u0639\u062f \u0627\u0644\u0645\u0647\u0627\u062c\u0645\u064a\u0646.\n\n**\u0623\u0641\u0636\u0644 \u0645\u0645\u0627\u0631\u0633\u0629**: \u0642\u064a\u0651\u062f \u0644\u0648\u062d\u0629 \u0627\u0644\u0625\u062f\u0627\u0631\u0629 \u0628\u0640 IP\u060c \u0627\u0633\u062a\u062e\u062f\u0645 \u0639\u0646\u0648\u0627\u0646 \u063a\u064a\u0631 \u0642\u064a\u0627\u0633\u064a\u060c \u0648\u0641\u0639\u0651\u0644 2FA \u062f\u0627\u0626\u0645\u0627\u064b.",
    },
    "mixed-content": {
        "en": "**Mixed Content** loads HTTP resources (images, scripts) on an HTTPS page. This breaks the security guarantee: an attacker can modify the HTTP resources mid-transit.\n\n**How to fix**: Change all resource URLs to HTTPS, or use protocol-relative URLs (`//example.com/...`).",
        "ar": "**\u0627\u0644\u0645\u062d\u062a\u0648\u0649 \u0627\u0644\u0645\u062e\u062a\u0644\u0637** \u064a\u062d\u0645\u0651\u0644 \u0645\u0648\u0627\u0631\u062f HTTP \u0639\u0644\u0649 \u0635\u0641\u062d\u0629 HTTPS. \u0647\u0630\u0627 \u064a\u0643\u0633\u0631 \u0636\u0645\u0627\u0646 \u0627\u0644\u0623\u0645\u0627\u0646.\n\n**\u0643\u064a\u0641 \u062a\u0635\u0644\u062d\u0647**: \u063a\u064a\u0651\u0631 \u0643\u0644 \u0639\u0646\u0627\u0648\u064a\u0646 \u0627\u0644\u0645\u0648\u0627\u0631\u062f \u0625\u0644\u0649 HTTPS.",
    },
}

CONCEPT_ALIASES: dict[str, str] = {
    "strict transport security": "hsts",
    "content security policy": "csp",
    "cross site scripting": "xss",
    "cross-site scripting": "xss",
    "cross origin": "cors",
    "secure sockets layer": "ssl",
    "tls": "ssl",
    "certificate": "ssl",
    "شهادة": "ssl",
    "كوكيز": "cookies",
    "cookie": "cookies",
    "الكوكيز": "cookies",
    "admin panel": "admin",
    "لوحة الإدارة": "admin",
    "wp-admin": "admin",
    "phpmyadmin": "admin",
    "largest contentful paint": "lcp",
    "layout shift": "cls",
    "cumulative layout": "cls",
    "mixed content": "mixed-content",
    "محتوى مختلط": "mixed-content",
    "robots": "robots",
    "sitemap": "robots",
    "خريطة الموقع": "robots",
}


def _sev_counts(findings: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in findings:
        s = f.get("severity", "info")
        out[s] = out.get(s, 0) + 1
    return out


def _top_issues(findings: list[dict], n: int = 5) -> list[dict]:
    sev_rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
    return sorted(findings, key=lambda f: sev_rank.get(f.get("severity", "info"), 0), reverse=True)[:n]


def answer_question(question: str, context: dict, lang: str = "en") -> dict:
    q = question.lower().strip()
    l = "ar" if lang == "ar" else "en"

    if context.get("finding"):
        f = context["finding"]
        text = f.get("text", {}).get(l, f.get("text", {}).get("en", {}))
        tmpl = TEMPLATES["explain"][l]
        answer = tmpl.format(
            title=text.get("title", f.get("title", "")),
            detail=text.get("detail", f.get("detail", "")),
            why=text.get("why", "This affects your site's security posture." if l == "en" else "هذا يؤثر على الوضع الأمني لموقعك."),
            fix=text.get("fix", "See the recommendation for this finding." if l == "en" else "انظر التوصية لهذه النتيجة."),
        )
        return {"answer": answer, "source": "template", "confidence": 0.95}

    if any(w in q for w in ["summary", "ملخص", "overview", "نظرة", "how many", "كم"]):
        findings = context.get("findings", [])
        by_sev = _sev_counts(findings)
        tmpl = TEMPLATES["summary"][l]
        answer = tmpl.format(
            total=len(findings),
            high=by_sev.get("high", 0),
            medium=by_sev.get("medium", 0),
            low=by_sev.get("low", 0),
        )
        return {"answer": answer, "source": "template", "confidence": 0.9}

    if any(w in q for w in ["priority", "first", "أولاً", "الأول", "أصلح", "fix first", "what should", "إيه الأول"]):
        findings = context.get("findings", [])
        top = _top_issues(findings, 3)
        if not top:
            no_issues = "No issues found — your site looks good!" if l == "en" else "لا توجد مشاكل — موقعك يبدو جيداً!"
            return {"answer": no_issues, "source": "template", "confidence": 0.9}
        lines = []
        for i, f in enumerate(top, 1):
            text = f.get("text", {}).get(l, f.get("text", {}).get("en", {}))
            title = text.get("title", f.get("title", f.get("kind", "")))
            sev = f.get("severity", "info")
            lines.append(f"{i}. **[{sev.upper()}]** {title}")
        header = "Here's what to fix first:" if l == "en" else "إليك ما يجب إصلاحه أولاً:"
        return {"answer": f"{header}\n\n" + "\n".join(lines), "source": "template", "confidence": 0.85}

    if any(w in q for w in ["how secure", "score", "rating", "درجة", "آمن", "تقييم"]):
        findings = context.get("findings", [])
        by_sev = _sev_counts(findings)
        high = by_sev.get("high", 0) + by_sev.get("critical", 0)
        total = len(findings)
        if high == 0 and total <= 3:
            verdict = "Your site's security posture is **strong**. Keep monitoring for new issues." if l == "en" else "الوضع الأمني لموقعك **قوي**. استمر في المراقبة."
        elif high <= 2:
            verdict = f"Your site has **{high} high-severity** issues that need attention. Address those first." if l == "en" else f"موقعك لديه **{high} مشاكل عالية الخطورة** تحتاج اهتمام. عالجها أولاً."
        else:
            verdict = f"Your site has **{high} critical/high issues** — this needs immediate attention." if l == "en" else f"موقعك لديه **{high} مشاكل حرجة/عالية** — يحتاج اهتمام فوري."
        return {"answer": verdict, "source": "template", "confidence": 0.85}

    for alias, key in CONCEPT_ALIASES.items():
        if alias in q:
            if key in SECURITY_KNOWLEDGE:
                return {"answer": SECURITY_KNOWLEDGE[key][l], "source": "template", "confidence": 0.9}

    for key, texts in SECURITY_KNOWLEDGE.items():
        if key in q:
            return {"answer": texts[l], "source": "template", "confidence": 0.9}

    # ── AI-enhanced fallback: try provider if configured ──
    from siteveriq.ai_provider import is_configured, ask as ai_ask
    if is_configured():
        ctx_text = ""
        findings = context.get("findings", [])
        if findings:
            top = _top_issues(findings, 5)
            ctx_text = "\n".join(
                f"- [{f.get('severity','info')}] {f.get('text',{}).get('en',{}).get('title', f.get('kind',''))}"
                for f in top
            )
        result = ai_ask(question, context=ctx_text, lang=lang)
        if result:
            return result

    fallback = TEMPLATES["fallback"][l]
    kind_example = "missing_hsts"
    if context.get("findings"):
        kind_example = context["findings"][0].get("kind", kind_example)
    return {"answer": fallback.format(kind=kind_example), "source": "template", "confidence": 0.3}


def answer_general(question: str, lang: str = "en") -> dict:
    """Answer a general security question without scan context."""
    from siteveriq.ai_provider import is_configured, ask as ai_ask
    result = answer_question(question, {}, lang)
    if result["confidence"] <= 0.3 and is_configured():
        ai_result = ai_ask(question, lang=lang)
        if ai_result:
            return ai_result
    return result


def answer_comparison(question: str, comparison_data: dict, lang: str = "en") -> dict:
    """Answer a 'what changed since last scan?' question using comparison data."""
    l = lang if lang in ("en", "ar") else "en"
    summary = comparison_data.get("summary", {})
    score = comparison_data.get("score_change", {})
    text = comparison_data.get("text", {})

    if l == "en":
        lines = [
            text.get("headline", "Here's what changed since the last scan:"),
            "",
            f"**New issues:** {summary.get('new_issues', 0)}",
            f"**Resolved:** {summary.get('resolved_issues', 0)}",
            f"**Persisted:** {summary.get('persisted_issues', 0)}",
            f"**Got worse:** {summary.get('regressed_issues', 0)}",
            f"**Improved:** {summary.get('improved_issues', 0)}",
        ]
        overall = score.get("overall", {})
        delta = overall.get("delta", 0)
        if delta > 0:
            lines.append(f"\nOverall score improved by **{delta}** points.")
        elif delta < 0:
            lines.append(f"\nOverall score dropped by **{abs(delta)}** points.")
        else:
            lines.append("\nOverall score unchanged.")
    else:
        lines = [
            text.get("headline", "إليك ما تغير منذ الفحص الأخير:"),
            "",
            f"**مشاكل جديدة:** {summary.get('new_issues', 0)}",
            f"**تم حلها:** {summary.get('resolved_issues', 0)}",
            f"**مستمرة:** {summary.get('persisted_issues', 0)}",
            f"**أسوأ:** {summary.get('regressed_issues', 0)}",
            f"**تحسنت:** {summary.get('improved_issues', 0)}",
        ]
        overall = score.get("overall", {})
        delta = overall.get("delta", 0)
        if delta > 0:
            lines.append(f"\nالنتيجة الإجمالية تحسنت بـ **{delta}** نقطة.")
        elif delta < 0:
            lines.append(f"\nالنتيجة الإجمالية انخفضت بـ **{abs(delta)}** نقطة.")
        else:
            lines.append("\nالنتيجة الإجمالية لم تتغير.")

    return {"answer": "\n".join(lines), "source": "template", "confidence": 0.9}


def answer_with_history(question: str, history: list[dict], context: dict, lang: str = "en") -> dict:
    """Answer considering conversation history (for multi-turn chat)."""
    if history:
        last_q = history[-1].get("question", "")
        if any(w in question.lower() for w in ["more", "أكثر", "detail", "تفصيل", "elaborate", "وضّح"]):
            combined_q = f"{last_q} {question}"
            return answer_question(combined_q, context, lang)
    return answer_question(question, context, lang)
