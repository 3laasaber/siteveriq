"""Email verification, password reset, invitations, roles and organization switching."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from siteveriq import mailer as mailer_mod
from siteveriq.accounts_api import can_change
from siteveriq.api import create_app

from .conftest import CSRF, PASSWORD, mailed_token, tenant_client

NEW_PASSWORD = "a brand new passphrase"
RUN = {"target_url": "https://acme-store.com/", "authorization_confirmed": True, "max_steps": 10_000}


# ---------- email verification ----------
def test_signup_sends_verification_and_gates_sensitive_actions(app):
    c = tenant_client(app, "new@a.test", verify=False)
    me = c.get("/api/auth/me").json()
    assert me["user"]["email_verified"] is False
    mails = app.state.db.outbox("new@a.test")
    assert len(mails) == 1 and mails[0]["kind"] == "verify" and "/verify-email?token=" in mails[0]["body"]
    assert "العربية" not in mails[0]["subject"] and "تأكيد" in mails[0]["subject"]  # bilingual subject

    for r in (c.post("/api/runs", json=RUN), c.post("/api/domains", json={"domain": "acme-store.com"}),
              c.post("/api/org/invitations", json={"email": "x@a.test"})):
        assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"

    token = mailed_token(app, "new@a.test", "verify")
    assert c.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert c.get("/api/auth/me").json()["user"]["email_verified"] is True
    # Single use.
    assert c.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    assert c.post("/api/domains", json={"domain": "acme-store.com"}).status_code == 201


def test_verification_tokens_expire_and_resend_is_throttled(app):
    c = tenant_client(app, "slow@a.test", verify=False)
    assert c.post("/api/auth/resend-verification").status_code == 429  # just sent at sign-up
    app.state.db._exec("UPDATE email_tokens SET created_at=created_at-120")
    assert c.post("/api/auth/resend-verification").json()["sent"] is True
    # The newest link replaces the old one; expired links are refused.
    token = mailed_token(app, "slow@a.test", "verify")
    app.state.db._exec("UPDATE email_tokens SET expires_at=0")
    assert c.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    assert c.post("/api/auth/verify-email", json={"token": "x" * 43}).status_code == 400


def test_only_token_hashes_are_stored(app):
    tenant_client(app, "hash@a.test", verify=False)
    token = mailed_token(app, "hash@a.test", "verify")
    rows = app.state.db._exec("SELECT token_hash FROM email_tokens").fetchall()
    assert rows and all(token not in r[0] for r in rows)


# ---------- password reset ----------
def test_password_reset_flow(app):
    c = tenant_client(app, "reset@a.test")
    anon = TestClient(app, headers=CSRF)
    unknown = anon.post("/api/auth/password-reset", json={"email": "nobody@a.test"})
    known = anon.post("/api/auth/password-reset", json={"email": "reset@a.test"})
    assert unknown.status_code == known.status_code == 202 and unknown.json() == known.json()
    assert app.state.db.outbox("nobody@a.test") == []
    token = mailed_token(app, "reset@a.test", "reset")

    weak = anon.post("/api/auth/password-reset/confirm", json={"token": token, "password": "short"})
    assert weak.status_code == 400
    ok = anon.post("/api/auth/password-reset/confirm", json={"token": token, "password": NEW_PASSWORD})
    assert ok.status_code == 200
    # Every existing session is signed out; the old password no longer works; the link is single use.
    assert c.get("/api/auth/me").status_code == 401
    assert anon.post("/api/auth/login", json={"email": "reset@a.test", "password": PASSWORD}).status_code == 401
    assert anon.post("/api/auth/login", json={"email": "reset@a.test", "password": NEW_PASSWORD}).status_code == 200
    again = anon.post("/api/auth/password-reset/confirm", json={"token": token, "password": NEW_PASSWORD + "!"})
    assert again.status_code == 400


def test_password_reset_links_expire_and_requests_are_throttled(app):
    tenant_client(app, "r2@a.test")
    anon = TestClient(app, headers=CSRF)
    anon.post("/api/auth/password-reset", json={"email": "r2@a.test"})
    anon.post("/api/auth/password-reset", json={"email": "r2@a.test"})  # within a minute: no second mail
    assert len([m for m in app.state.db.outbox("r2@a.test") if m["kind"] == "reset"]) == 1
    token = mailed_token(app, "r2@a.test", "reset")
    app.state.db._exec("UPDATE email_tokens SET expires_at=0 WHERE purpose='reset'")
    assert anon.post("/api/auth/password-reset/confirm", json={"token": token, "password": NEW_PASSWORD}).status_code == 400
    codes = [anon.post("/api/auth/password-reset", json={"email": f"u{i}@a.test"}).status_code for i in range(25)]
    assert 429 in codes


# ---------- invitations and members ----------
def _invite(admin_client, email, role="member"):
    r = admin_client.post("/api/org/invitations", json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    return r.json()


def test_invite_new_person_who_creates_an_account(app):
    owner = tenant_client(app, "owner@a.test", "A Org")
    inv = _invite(owner, "Teammate@A.test")
    assert inv["email"] == "teammate@a.test" and "/invite?token=" in inv["accept_url"]
    token = mailed_token(app, "teammate@a.test", "invite")

    anon = TestClient(app, headers=CSRF)
    info = anon.post("/api/invitations/lookup", json={"token": token}).json()
    assert info == {"org_name": "A Org", "email": "teammate@a.test", "role": "member", "account_exists": False}
    bad = anon.post("/api/invitations/accept", json={"token": token, "display_name": "Tea", "password": "short"})
    assert bad.status_code == 400
    r = anon.post("/api/invitations/accept", json={"token": token, "display_name": "Tea Mate", "password": PASSWORD})
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["org"]["name"] == "A Org" and me["org"]["role"] == "member" and me["user"]["email_verified"]
    # Used once only.
    assert anon.post("/api/invitations/lookup", json={"token": token}).status_code == 404

    members = owner.get("/api/org/members").json()
    assert {m["email"]: m["role"] for m in members["members"]} == {"owner@a.test": "owner", "teammate@a.test": "member"}
    # Members see each other but not pending invitations, and cannot invite.
    assert anon.get("/api/org/members").json()["invitations"] == []
    assert anon.post("/api/org/invitations", json={"email": "z@a.test"}).status_code == 403


def test_existing_account_must_sign_in_and_use_the_right_address(app):
    owner = tenant_client(app, "owner@a.test", "A Org")
    bob = tenant_client(app, "bob@b.test", "B Org")
    eve = tenant_client(app, "eve@e.test", "E Org")
    _invite(owner, "bob@b.test", "admin")
    token = mailed_token(app, "bob@b.test", "invite")

    anon = TestClient(app, headers=CSRF)
    r = anon.post("/api/invitations/accept", json={"token": token, "display_name": "Bob", "password": PASSWORD})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "sign_in_required"
    r = eve.post("/api/invitations/accept", json={"token": token})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "wrong_account"

    r = bob.post("/api/invitations/accept", json={"token": token})
    assert r.status_code == 200 and r.json()["org"]["name"] == "A Org" and r.json()["org"]["role"] == "admin"
    orgs = {o["name"] for o in bob.get("/api/auth/me").json()["orgs"]}
    assert orgs == {"A Org", "B Org"}
    # Switching organizations changes what the session can see; a foreign org cannot be switched to.
    b_org = next(o["id"] for o in r.json()["orgs"] if o["name"] == "B Org")
    e_org = eve.get("/api/auth/me").json()["org"]["id"]
    assert bob.post("/api/auth/switch-org", json={"org_id": e_org}).status_code == 404
    assert bob.post("/api/auth/switch-org", json={"org_id": b_org}).json()["org"]["name"] == "B Org"


def test_role_rules_and_last_owner_protection(app):
    owner = tenant_client(app, "owner@a.test", "A Org")
    admin_c = tenant_client(app, "adm@a.test", "Adm Org")
    member_c = tenant_client(app, "mem@a.test", "Mem Org")
    for c, email, role in ((admin_c, "adm@a.test", "admin"), (member_c, "mem@a.test", "member")):
        _invite(owner, email, role)
        assert c.post("/api/invitations/accept", json={"token": mailed_token(app, email, "invite")}).status_code == 200
    ids = {m["email"]: m["user_id"] for m in owner.get("/api/org/members").json()["members"]}

    # Members change nothing; admins cannot touch owners or grant ownership.
    assert member_c.put(f"/api/org/members/{ids['adm@a.test']}", json={"role": "member"}).status_code == 403
    assert admin_c.put(f"/api/org/members/{ids['owner@a.test']}", json={"role": "member"}).status_code == 403
    assert admin_c.put(f"/api/org/members/{ids['mem@a.test']}", json={"role": "owner"}).status_code == 403
    assert admin_c.delete(f"/api/org/members/{ids['owner@a.test']}").status_code == 403
    assert admin_c.put(f"/api/org/members/{ids['mem@a.test']}", json={"role": "admin"}).status_code == 200

    # The last owner can neither be demoted nor leave.
    assert owner.put(f"/api/org/members/{ids['owner@a.test']}", json={"role": "admin"}).status_code == 409
    assert owner.delete(f"/api/org/members/{ids['owner@a.test']}").status_code == 409
    assert owner.put(f"/api/org/members/{ids['adm@a.test']}", json={"role": "owner"}).status_code == 200
    assert owner.put(f"/api/org/members/{ids['owner@a.test']}", json={"role": "admin"}).status_code == 200


def test_removal_takes_effect_immediately(app):
    owner = tenant_client(app, "owner@a.test", "A Org")
    m = tenant_client(app, "mem@a.test", "Mem Org")
    _invite(owner, "mem@a.test")
    m.post("/api/invitations/accept", json={"token": mailed_token(app, "mem@a.test", "invite")})
    assert m.get("/api/org").json()["name"] == "A Org"
    uid = next(x["user_id"] for x in owner.get("/api/org/members").json()["members"] if x["email"] == "mem@a.test")
    assert owner.delete(f"/api/org/members/{uid}").status_code == 200
    assert m.get("/api/org").status_code == 401  # that session belonged to A Org
    # Their own organization is untouched.
    assert TestClient(app, headers=CSRF).post("/api/auth/login", json={"email": "mem@a.test", "password": PASSWORD}).json()["org"]["name"] == "Mem Org"


def test_members_and_invitations_are_tenant_scoped(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    b = tenant_client(app, "owner@b.test", "B Org")
    inv = _invite(a, "guest@a.test")
    a_owner = a.get("/api/org/members").json()["members"][0]["user_id"]
    assert b.delete(f"/api/org/invitations/{inv['id']}").status_code == 404
    assert b.put(f"/api/org/members/{a_owner}", json={"role": "member"}).status_code == 404
    assert b.delete(f"/api/org/members/{a_owner}").status_code == 404
    assert [x["email"] for x in b.get("/api/org/members").json()["members"]] == ["owner@b.test"]
    assert a.delete(f"/api/org/invitations/{inv['id']}").status_code == 200
    token = mailed_token(app, "guest@a.test", "invite")
    assert TestClient(app, headers=CSRF).post("/api/invitations/lookup", json={"token": token}).status_code == 404


def test_reinvite_replaces_the_previous_link(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    _invite(a, "guest@a.test")
    first = mailed_token(app, "guest@a.test", "invite")
    _invite(a, "guest@a.test", "admin")
    anon = TestClient(app, headers=CSRF)
    assert anon.post("/api/invitations/lookup", json={"token": first}).status_code == 404
    assert anon.post("/api/invitations/lookup", json={"token": mailed_token(app, "guest@a.test", "invite")}).json()["role"] == "admin"


def test_create_second_organization(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    r = a.post("/api/orgs", json={"name": "Side Project"})
    assert r.status_code == 201 and r.json()["org"]["name"] == "Side Project" and r.json()["org"]["role"] == "owner"
    assert len(r.json()["orgs"]) == 2


def test_can_change_matrix():
    assert can_change("owner", "owner", "member")
    assert can_change("admin", "member", "admin") and can_change("admin", "admin", "member")
    assert not can_change("admin", "owner", "member") and not can_change("admin", "member", "owner")
    assert not can_change("member", "member", "admin")


# ---------- mail backends ----------
def test_dev_outbox_is_off_unless_enabled(settings):
    off = TestClient(create_app(settings), headers=CSRF)
    assert off.get("/api/dev/outbox", params={"to": "a@a.test"}).status_code == 404
    app = create_app(replace(settings, dev_outbox=True))
    tenant_client(app, "box@a.test", verify=False)
    r = TestClient(app).get("/api/dev/outbox", params={"to": "box@a.test"})
    assert r.status_code == 200 and r.json()["messages"][0]["kind"] == "verify"


def test_preview_outbox_only_shows_its_demo_domains(settings):
    """A preview restricts the inbox to synthetic demo addresses: other people's reset links stay hidden."""
    app = create_app(replace(settings, dev_outbox=True, dev_outbox_domains=("demo.test",)))
    tenant_client(app, "owner@demo.test", verify=False)
    tenant_client(app, "victim@other.test", verify=False)
    anon = TestClient(app, headers=CSRF)
    assert anon.post("/api/auth/password-reset", json={"email": "victim@other.test"}).status_code == 202
    assert app.state.db.outbox("victim@other.test")  # the mail exists...
    for addr in ("victim@other.test", "VICTIM@other.test", "x@sub.demo.test", "x@demo.test.evil"):
        assert anon.get("/api/dev/outbox", params={"to": addr}).status_code == 404, addr  # ...but is not shown
    r = anon.get("/api/dev/outbox", params={"to": "Owner@Demo.test"})
    assert r.status_code == 200 and [m["kind"] for m in r.json()["messages"]] == ["verify"]


def test_smtp_requires_configuration(settings, monkeypatch):
    for k in ("SITEVERIQ_SMTP_HOST", "SITEVERIQ_MAIL_FROM", "SITEVERIQ_SMTP_USER", "SITEVERIQ_SMTP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(mailer_mod.MailError):
        create_app(replace(settings, mail_backend="smtp"))


def test_smtp_sends_with_starttls_and_login(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["host"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context):
            sent["tls"] = True

        def login(self, user, password):
            sent["login"] = (user, password)

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(mailer_mod.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SITEVERIQ_SMTP_PASSWORD", "from-env-only")
    cfg = mailer_mod.SmtpSettings(host="smtp.example.net", port=587, user="apikey", sender="SiteVeriq <no-reply@x.test>",
                                  starttls=True)
    mailer_mod.SmtpMailer(cfg).send(mailer_mod.reset_mail("u@a.test", "https://app/reset-password?token=t"))
    assert sent["host"] == ("smtp.example.net", 587) and sent["tls"] and sent["login"] == ("apikey", "from-env-only")
    assert sent["msg"]["To"] == "u@a.test" and "reset-password?token=t" in sent["msg"].get_content()
