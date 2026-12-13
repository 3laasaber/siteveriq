"""Phase 3 — Technology-specific remediation snippets.

Provides concrete code/config examples for fixing security findings,
organized by server technology (nginx, apache, express, django, etc.).
"""

from __future__ import annotations

SNIPPETS: dict[str, dict[str, dict[str, str]]] = {
    # key = recommendation id → { tech_name: { lang: code } }
    "rec-hsts": {
        "nginx": {
            "lang": "nginx",
            "code": 'add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;',
        },
        "apache": {
            "lang": "apache",
            "code": 'Header always set Strict-Transport-Security "max-age=31536000; includeSubDomains; preload"',
        },
        "express": {
            "lang": "javascript",
            "code": "const helmet = require('helmet');\napp.use(helmet.hsts({ maxAge: 31536000, includeSubDomains: true, preload: true }));",
        },
        "django": {
            "lang": "python",
            "code": "# settings.py\nSECURE_HSTS_SECONDS = 31536000\nSECURE_HSTS_INCLUDE_SUBDOMAINS = True\nSECURE_HSTS_PRELOAD = True",
        },
    },
    "rec-csp": {
        "nginx": {
            "lang": "nginx",
            "code": "add_header Content-Security-Policy \"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'self'\" always;",
        },
        "apache": {
            "lang": "apache",
            "code": "Header always set Content-Security-Policy \"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'self'\"",
        },
        "express": {
            "lang": "javascript",
            "code": "const helmet = require('helmet');\napp.use(helmet.contentSecurityPolicy({\n  directives: {\n    defaultSrc: [\"'self'\"],\n    scriptSrc: [\"'self'\"],\n    styleSrc: [\"'self'\", \"'unsafe-inline'\"],\n    imgSrc: [\"'self'\", \"data:\"],\n    objectSrc: [\"'none'\"],\n    baseUri: [\"'self'\"],\n    frameAncestors: [\"'self'\"],\n  }\n}));",
        },
        "django": {
            "lang": "python",
            "code": "# pip install django-csp\n# settings.py\nCSP_DEFAULT_SRC = (\"'self'\",)\nCSP_SCRIPT_SRC = (\"'self'\",)\nCSP_STYLE_SRC = (\"'self'\", \"'unsafe-inline'\")\nCSP_IMG_SRC = (\"'self'\", \"data:\")\nCSP_OBJECT_SRC = (\"'none'\",)\nCSP_BASE_URI = (\"'self'\",)\nCSP_FRAME_ANCESTORS = (\"'self'\",)",
        },
    },
    "rec-xcto": {
        "nginx": {"lang": "nginx", "code": "add_header X-Content-Type-Options nosniff always;"},
        "apache": {"lang": "apache", "code": "Header always set X-Content-Type-Options nosniff"},
        "express": {"lang": "javascript", "code": "app.use(helmet.noSniff());"},
    },
    "rec-xfo": {
        "nginx": {"lang": "nginx", "code": "add_header X-Frame-Options DENY always;"},
        "apache": {"lang": "apache", "code": "Header always set X-Frame-Options DENY"},
        "express": {"lang": "javascript", "code": "app.use(helmet.frameguard({ action: 'deny' }));"},
    },
    "rec-referrer": {
        "nginx": {"lang": "nginx", "code": "add_header Referrer-Policy strict-origin-when-cross-origin always;"},
        "apache": {"lang": "apache", "code": "Header always set Referrer-Policy strict-origin-when-cross-origin"},
        "express": {"lang": "javascript", "code": "app.use(helmet.referrerPolicy({ policy: 'strict-origin-when-cross-origin' }));"},
    },
    "rec-cookie-secure": {
        "express": {
            "lang": "javascript",
            "code": "app.use(session({\n  cookie: { secure: true, httpOnly: true, sameSite: 'lax' }\n}));",
        },
        "django": {
            "lang": "python",
            "code": "# settings.py\nSESSION_COOKIE_SECURE = True\nSESSION_COOKIE_HTTPONLY = True\nSESSION_COOKIE_SAMESITE = 'Lax'\nCSRF_COOKIE_SECURE = True",
        },
        "php": {
            "lang": "ini",
            "code": "; php.ini\nsession.cookie_secure = On\nsession.cookie_httponly = On\nsession.cookie_samesite = Lax",
        },
    },
    "rec-cookie-httponly": {
        "express": {"lang": "javascript", "code": "app.use(session({ cookie: { httpOnly: true } }));"},
        "django": {"lang": "python", "code": "SESSION_COOKIE_HTTPONLY = True"},
        "php": {"lang": "ini", "code": "session.cookie_httponly = On"},
    },
    "rec-cookie-samesite": {
        "express": {"lang": "javascript", "code": "app.use(session({ cookie: { sameSite: 'lax' } }));"},
        "django": {"lang": "python", "code": "SESSION_COOKIE_SAMESITE = 'Lax'"},
        "php": {"lang": "ini", "code": "session.cookie_samesite = Lax"},
    },
    "rec-mixed-content": {
        "nginx": {
            "lang": "nginx",
            "code": "# Force HTTPS for all resources\nadd_header Content-Security-Policy \"upgrade-insecure-requests\" always;",
        },
        "html": {
            "lang": "html",
            "code": '<meta http-equiv="Content-Security-Policy" content="upgrade-insecure-requests">',
        },
    },
    "rec-csrf": {
        "express": {
            "lang": "javascript",
            "code": "const csrf = require('csurf');\napp.use(csrf({ cookie: { httpOnly: true, sameSite: 'strict' } }));",
        },
        "django": {
            "lang": "python",
            "code": "# Django has CSRF protection enabled by default via middleware.\n# In templates: {% csrf_token %}\n# settings.py — ensure 'django.middleware.csrf.CsrfViewMiddleware' is in MIDDLEWARE",
        },
    },
    "rec-csp-default": {
        "nginx": {
            "lang": "nginx",
            "code": "# Add default-src to your existing CSP\nadd_header Content-Security-Policy \"default-src 'self'; ...existing directives...\" always;",
        },
        "express": {
            "lang": "javascript",
            "code": "app.use(helmet.contentSecurityPolicy({\n  directives: { defaultSrc: [\"'self'\"], /* ...other directives */ }\n}));",
        },
    },
    "rec-cors-fix": {
        "nginx": {
            "lang": "nginx",
            "code": "# Replace wildcard with specific origin\nset $cors_origin '';\nif ($http_origin ~* '^https://(app\\.example\\.com|admin\\.example\\.com)$') {\n    set $cors_origin $http_origin;\n}\nadd_header Access-Control-Allow-Origin $cors_origin always;\nadd_header Access-Control-Allow-Credentials true always;",
        },
        "express": {
            "lang": "javascript",
            "code": "const cors = require('cors');\nconst allowedOrigins = ['https://app.example.com'];\napp.use(cors({\n  origin: (origin, cb) => {\n    if (!origin || allowedOrigins.includes(origin)) cb(null, true);\n    else cb(new Error('CORS'));\n  },\n  credentials: true\n}));",
        },
    },
    "rec-sri": {
        "html": {
            "lang": "html",
            "code": '<script src="https://cdn.example.com/lib.js"\n  integrity="sha384-oqVuAfXRKap7fdgcCY5uykM6+R9GqQ8K/uxy9rx7HNQlGYl1kPzQho1wx4JwY8w"\n  crossorigin="anonymous"></script>',
        },
    },
    "rec-error-pages": {
        "express": {
            "lang": "javascript",
            "code": "// Production error handler — never expose stack traces\napp.use((err, req, res, next) => {\n  console.error(err.stack);\n  res.status(500).json({ error: 'Internal server error' });\n});",
        },
        "django": {
            "lang": "python",
            "code": "# settings.py\nDEBUG = False  # NEVER True in production\nALLOWED_HOSTS = ['yourdomain.com']",
        },
        "nginx": {
            "lang": "nginx",
            "code": "# Custom error pages\nerror_page 500 502 503 504 /50x.html;\nlocation = /50x.html {\n    root /usr/share/nginx/html;\n    internal;\n}",
        },
    },
    "rec-redirect-validation": {
        "express": {
            "lang": "javascript",
            "code": "const ALLOWED_REDIRECTS = ['/dashboard', '/settings', '/profile'];\napp.get('/login', (req, res) => {\n  const next = req.query.next || '/dashboard';\n  if (!next.startsWith('/') || next.startsWith('//')) return res.redirect('/dashboard');\n  if (!ALLOWED_REDIRECTS.some(p => next.startsWith(p))) return res.redirect('/dashboard');\n  res.redirect(next);\n});",
        },
        "django": {
            "lang": "python",
            "code": "from django.utils.http import url_has_allowed_host_and_scheme\n\ndef login_view(request):\n    redirect_to = request.GET.get('next', '/dashboard')\n    if not url_has_allowed_host_and_scheme(redirect_to, allowed_hosts={request.get_host()}):\n        redirect_to = '/dashboard'\n    # ... authenticate and redirect",
        },
    },
}


def get_snippets(rec_id: str) -> list[dict]:
    """Return code snippets for a recommendation id.

    Returns list of {technology, language, code}.
    """
    techs = SNIPPETS.get(rec_id, {})
    return [
        {"technology": tech, "language": info["lang"], "code": info["code"]}
        for tech, info in techs.items()
    ]
