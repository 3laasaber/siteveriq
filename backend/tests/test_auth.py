"""Accounts, sessions and request-forgery defences."""

from dataclasses import replace

from fastapi.testclient import TestClient

from siteveriq.api import SESSION_COOKIE, create_app
from siteveriq.auth import hash_password, token_hash, verify_password

from .conftest import CSRF, PASSWORD, tenant_client

REG = {"email": "owner@example.com", "password": PASSWORD, "display_name": "Owner", "org_name": "Acme"}


def test_password_hashing_is_salted_scrypt():
    h1, h2 = hash_password(PASSWORD), hash_password(PASSWORD)
    assert h1 != h2 and h1.startswith("scrypt$") and PASSWORD not in h1
    assert verify_password(PASSWORD, h1) and not verify_password(PASSWORD + "x", h1)
    assert not verify_password(PASSWORD, "garbage")


def test_register_sets_hardened_cookie_and_stores_only_token_hash(app):
    c = TestClient(app, headers=CSRF)
    r = c.post("/api/auth/register", json=REG)
    assert r.status_code == 201
    assert r.json()["org"]["role"] == "owner" and r.json()["user"]["email"] == "owner@example.com"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    token = c.cookies.get(SESSION_COOKIE)
    rows = app.state.db._exec("SELECT token_hash FROM sessions").fetchall()
    assert [r[0] for r in rows] == [token_hash(token)]
    stored = app.state.db.user_by_email("owner@example.com")["password_hash"]
    assert PASSWORD not in stored


def test_secure_cookie_flag_when_configured(settings):
    app = create_app(replace(settings, cookie_secure=True))
    r = TestClient(app, headers=CSRF).post("/api/auth/register", json=REG)
    assert "secure" in r.headers["set-cookie"].lower()


def test_register_validation_and_duplicates(app):
    c = TestClient(app, headers=CSRF)
    assert c.post("/api/auth/register", json=REG | {"email": "not-an-email"}).status_code == 400
    assert c.post("/api/auth/register", json=REG | {"password": "short"}).status_code == 400
    assert c.post("/api/auth/register", json=REG | {"password": "aaaaaaaaaaaa"}).status_code == 400
    assert c.post("/api/auth/register", json=REG | {"org_name": "   "}).status_code == 400
    assert c.post("/api/auth/register", json=REG).status_code == 201
    dup = TestClient(app, headers=CSRF).post("/api/auth/register", json=REG | {"email": "OWNER@example.com "})
    assert dup.status_code == 409


def test_signup_can_be_closed(settings):
    app = create_app(replace(settings, allow_signup=False))
    c = TestClient(app, headers=CSRF)
    assert c.get("/api/auth/options").json() == {"signup": False}
    assert c.post("/api/auth/register", json=REG).status_code == 403


def test_login_errors_do_not_reveal_which_part_was_wrong(app):
    tenant_client(app, "owner@example.com")
    c = TestClient(app, headers=CSRF)
    wrong_pw = c.post("/api/auth/login", json={"email": "owner@example.com", "password": "wrong password!"})
    no_user = c.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()
    ok = c.post("/api/auth/login", json={"email": "Owner@Example.com", "password": PASSWORD})
    assert ok.status_code == 200 and c.get("/api/auth/me").status_code == 200


def test_login_is_throttled_per_email(app):
    tenant_client(app, "owner@example.com")
    c = TestClient(app, headers=CSRF)
    for _ in range(10):
        assert c.post("/api/auth/login", json={"email": "owner@example.com", "password": "nope nope nope"}).status_code == 401
    # Even the right password is refused while the window is closed.
    r = c.post("/api/auth/login", json={"email": "owner@example.com", "password": PASSWORD})
    assert r.status_code == 429


def test_logout_revokes_the_session_server_side(app):
    c = tenant_client(app, "owner@example.com")
    stolen = c.cookies.get(SESSION_COOKIE)
    assert c.post("/api/auth/logout").status_code == 200
    replay = TestClient(app, headers=CSRF, cookies={SESSION_COOKIE: stolen})
    assert replay.get("/api/runs").status_code == 401


def test_expired_session_is_rejected(app):
    c = tenant_client(app, "owner@example.com")
    app.state.db._exec("UPDATE sessions SET expires_at = 0")
    assert c.get("/api/auth/me").status_code == 401


def test_forged_or_oversized_cookies_are_rejected(app):
    for value in ("forged", "x" * 5000):
        c = TestClient(app, headers=CSRF, cookies={SESSION_COOKIE: value})
        assert c.get("/api/runs").status_code == 401


def test_csrf_defences_on_state_changing_requests(app):
    c = tenant_client(app, "owner@example.com")
    bare = TestClient(app, cookies=dict(c.cookies))
    body = {"target_url": "https://example.com/", "authorization_confirmed": True}
    assert bare.post("/api/runs", json=body).status_code == 403  # no custom header
    assert c.post("/api/runs", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/runs", json=body, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/api/auth/logout", headers={"X-Requested-With": "XMLHttpRequest"}).status_code == 403
    # Allowed origin passes the guard (then fails target validation, proving it was processed).
    ok = c.post("/api/runs", json=body | {"target_url": "http://127.0.0.1/"},
                headers={"Origin": "http://127.0.0.1:3000"})
    assert ok.status_code == 400


def test_prefs_are_validated_server_side(app):
    c = tenant_client(app, "owner@example.com")
    assert c.put("/api/me/prefs", json={"lang": "fr"}).status_code == 400
    assert c.put("/api/me/prefs", json={"admin": True}).status_code == 400
    assert c.put("/api/me/prefs", json={"accentLight": "#ffe066"}).status_code == 400  # fails WCAG AA
    assert c.put("/api/me/prefs", json={"accentLight": "red"}).status_code == 400
    r = c.put("/api/me/prefs", json={"lang": "ar", "appearance": "oled", "accentLight": "#7A1F5C"})
    assert r.status_code == 200 and r.json()["prefs"]["accentLight"] == "#7a1f5c"
    assert c.get("/api/auth/me").json()["prefs"]["appearance"] == "oled"


def test_branding_validation(app):
    c = tenant_client(app, "owner@example.com")
    assert c.put("/api/org", json={"brand_accent": "#ffe066"}).status_code == 400
    assert c.put("/api/org", json={"brand_accent": "#7a1f5c</style>"}).status_code == 422
    assert c.put("/api/org", json={"report_footer": "x" * 201}).status_code == 422
    r = c.put("/api/org", json={"name": "Acme Labs", "brand_accent": "#7A1F5C", "white_label": True})
    assert r.status_code == 200 and r.json() | {"id": None} == {
        "id": None, "name": "Acme Labs", "role": "owner", "brand_accent": "#7a1f5c", "report_footer": "",
        "white_label": True, "logo": None}
    assert c.put("/api/org", json={"clear_brand_accent": True}).json()["brand_accent"] is None
