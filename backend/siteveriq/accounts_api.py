"""Account lifecycle routes: email verification, password reset, invitations, members and org switching.

Every token sent by email is 256-bit random, stored only as its SHA-256, single-use and short-lived.
Responses never reveal whether an email address has an account (password reset), and membership changes
take effect immediately because sessions re-check membership on every request.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from typing import Callable, Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .auth import (
    AuthError,
    LoginThrottle,
    check_password_policy,
    clean_name,
    hash_password,
    new_session_token,
    normalize_email,
    token_hash,
)
from .config import Settings
from .mailer import Mail, MailError, Mailer, invite_mail, reset_mail, verify_mail
from .brand import BRAND

VERIFY_TTL_S = 24 * 3600
RESET_TTL_S = 3600
INVITE_TTL_S = 7 * 24 * 3600
RESEND_INTERVAL_S = 60.0
MAX_TOKEN_LEN = 128


class TokenBody(BaseModel):
    token: str = Field(min_length=10, max_length=MAX_TOKEN_LEN)


class ResetRequest(BaseModel):
    email: str = Field(max_length=254)


class ResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=MAX_TOKEN_LEN)
    password: str = Field(max_length=1024)


class InviteRequest(BaseModel):
    email: str = Field(max_length=254)
    role: Literal["admin", "member"] = "member"


class AcceptRequest(BaseModel):
    token: str = Field(min_length=10, max_length=MAX_TOKEN_LEN)
    display_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, max_length=1024)


class RoleChange(BaseModel):
    role: Literal["owner", "admin", "member"]


class SwitchOrg(BaseModel):
    org_id: str = Field(max_length=64)


class NewOrg(BaseModel):
    name: str = Field(max_length=200)


@dataclass
class Deps:
    db: object
    settings: Settings
    mailer: Mailer
    current: Callable
    optional_current: Callable
    admin: Callable
    verified_admin: Callable
    set_session: Callable[[Response, str, str], None]
    clear_session: Callable[[Request], None]
    me_for: Callable[[str, str], dict]
    client_ip: Callable[[Request], str]


def can_change(actor_role: str, target_role: str, new_role: str | None) -> bool:
    """Owners manage everyone; admins manage members and admins, never owners, and cannot grant owner."""
    if actor_role == "owner":
        return True
    if actor_role == "admin":
        return target_role != "owner" and new_role != "owner"
    return False


def register_account_routes(app: FastAPI, d: Deps) -> None:
    db, settings = d.db, d.settings
    reset_ip_throttle = LoginThrottle(max_failures=20)  # reset emails per client address per 15 min

    def link(path: str, token: str) -> str:
        return f"{settings.public_url}{path}?token={quote(token)}"

    def deliver(mail: Mail) -> None:
        try:
            d.mailer.send(mail)
        except MailError as exc:
            raise HTTPException(503, str(exc)) from exc

    def send_verification(user_id: str, email: str) -> None:
        token, digest = new_session_token()
        db.create_email_token(digest, user_id, "verify", VERIFY_TTL_S)
        deliver(verify_mail(email, link("/verify-email", token)))

    app.state.send_verification = send_verification

    # ---------- email verification ----------
    @app.post("/api/auth/verify-email")
    def verify_email(body: TokenBody):
        user_id = db.consume_email_token(token_hash(body.token), "verify")
        if not user_id:
            raise HTTPException(400, "This link is invalid, already used or expired. Request a new one.")
        db.mark_email_verified(user_id)
        return {"verified": True}

    @app.post("/api/auth/resend-verification")
    def resend_verification(p=Depends(d.current)):
        user = db.get_user(p.user_id)
        if user.get("email_verified_at"):
            return {"sent": False, "already_verified": True}
        last = db.last_email_token_at(p.user_id, "verify")
        if last and time.time() - last < RESEND_INTERVAL_S:
            raise HTTPException(429, "An email was sent less than a minute ago. Check your inbox first.")
        send_verification(p.user_id, user["email"])
        return {"sent": True}

    # ---------- password reset ----------
    @app.post("/api/auth/password-reset", status_code=202)
    def request_reset(body: ResetRequest, request: Request):
        ip_key = f"ip:{d.client_ip(request)}"
        if reset_ip_throttle.blocked(ip_key):
            raise HTTPException(429, "Too many requests. Wait 15 minutes and try again.")
        reset_ip_throttle.failure(ip_key)
        generic = {"accepted": True}
        try:
            email = normalize_email(body.email)
        except AuthError:
            return generic
        user = db.user_by_email(email)
        if not user:
            return generic  # same answer whether or not the account exists
        last = db.last_email_token_at(user["id"], "reset")
        if last and time.time() - last < RESEND_INTERVAL_S:
            return generic
        token, digest = new_session_token()
        db.create_email_token(digest, user["id"], "reset", RESET_TTL_S)
        try:
            d.mailer.send(reset_mail(email, link("/reset-password", token)))
        except MailError:
            pass  # not revealed to the requester; operators see delivery problems in their mail provider
        return generic

    @app.post("/api/auth/password-reset/confirm")
    def confirm_reset(body: ResetConfirm):
        try:
            check_password_policy(body.password)
        except AuthError as exc:
            raise HTTPException(400, str(exc)) from exc
        user_id = db.consume_email_token(token_hash(body.token), "reset")
        if not user_id:
            raise HTTPException(400, "This link is invalid, already used or expired. Request a new one.")
        db.set_password(user_id, hash_password(body.password))  # also signs out every session
        db.mark_email_verified(user_id)  # the reset link proved control of the address
        return {"reset": True}

    # ---------- organizations ----------
    @app.post("/api/auth/switch-org")
    def switch_org(body: SwitchOrg, request: Request, response: Response, p=Depends(d.current)):
        m = db.membership(p.user_id, body.org_id)
        if not m:
            raise HTTPException(404, "Organization not found.")
        d.clear_session(request)
        d.set_session(response, p.user_id, body.org_id)
        return d.me_for(p.user_id, body.org_id)

    @app.post("/api/orgs", status_code=201)
    def create_org(body: NewOrg, request: Request, response: Response, p=Depends(d.current)):
        try:
            name = clean_name(body.name, "Organization name")
        except AuthError as exc:
            raise HTTPException(400, str(exc)) from exc
        if len(db.memberships_of(p.user_id)) >= 10:
            raise HTTPException(429, "You belong to the maximum number of organizations.")
        org_id = db.create_org_for(p.user_id, name)
        d.clear_session(request)
        d.set_session(response, p.user_id, org_id)
        return d.me_for(p.user_id, org_id)

    # ---------- members and invitations ----------
    @app.get("/api/org/members")
    def list_members(p=Depends(d.current)):
        out = {"members": db.members(p.org_id)}
        out["invitations"] = db.list_invitations(p.org_id) if p.is_admin else []
        return out

    @app.post("/api/org/invitations", status_code=201)
    def invite(body: InviteRequest, p=Depends(d.verified_admin)):
        try:
            email = normalize_email(body.email)
        except AuthError as exc:
            raise HTTPException(400, str(exc)) from exc
        existing = db.user_by_email(email)
        if existing and db.membership(existing["id"], p.org_id):
            raise HTTPException(409, "This person is already a member.")
        if len(db.list_invitations(p.org_id)) >= 50:
            raise HTTPException(429, "Too many open invitations. Revoke some first.")
        token, digest = new_session_token()
        inv = db.create_invitation(org_id=p.org_id, email=email, role=body.role, token_hash=digest,
                                   invited_by=p.user_id, ttl_s=INVITE_TTL_S)
        url = link("/invite", token)
        deliver(invite_mail(email, p.org_name or BRAND, p.display_name, url))
        # Admins also get the link so they can pass it on themselves if email is slow.
        return {k: inv[k] for k in ("id", "email", "role", "created_at", "expires_at")} | {"accept_url": url}

    @app.delete("/api/org/invitations/{inv_id}")
    def revoke(inv_id: str, p=Depends(d.admin)):
        if len(inv_id) > 64 or not db.revoke_invitation(p.org_id, inv_id):
            raise HTTPException(404, "Invitation not found.")
        return {"revoked": True}

    def target_member(user_id: str, p) -> dict:
        m = db.membership(user_id, p.org_id) if len(user_id) <= 64 else None
        if not m:
            raise HTTPException(404, "Member not found.")
        return m

    @app.put("/api/org/members/{user_id}")
    def change_role(user_id: str, body: RoleChange, p=Depends(d.admin)):
        m = target_member(user_id, p)
        if not can_change(p.role, m["role"], body.role):
            raise HTTPException(403, "You cannot change this member's role.")
        if m["role"] == "owner" and body.role != "owner" and db.count_owners(p.org_id) <= 1:
            raise HTTPException(409, "An organization needs at least one owner. Make someone else owner first.")
        db.set_role(user_id, p.org_id, body.role)
        return {"members": db.members(p.org_id)}

    @app.delete("/api/org/members/{user_id}")
    def remove_member(user_id: str, p=Depends(d.current)):
        m = target_member(user_id, p)
        leaving = user_id == p.user_id
        if not leaving and not can_change(p.role, m["role"], None):
            raise HTTPException(403, "You cannot remove this member.")
        if m["role"] == "owner" and db.count_owners(p.org_id) <= 1:
            raise HTTPException(409, "An organization needs at least one owner. Make someone else owner first.")
        db.remove_member(user_id, p.org_id)
        return {"removed": True, "left": leaving}

    # ---------- accepting an invitation ----------
    @app.post("/api/invitations/lookup")
    def lookup(body: TokenBody):
        inv = db.open_invitation(token_hash(body.token))
        if not inv:
            raise HTTPException(404, "This invitation is invalid, expired or already used.")
        return {"org_name": inv["org_name"], "email": inv["email"], "role": inv["role"],
                "account_exists": db.user_by_email(inv["email"]) is not None}

    @app.post("/api/invitations/accept")
    def accept(body: AcceptRequest, request: Request, response: Response, p=Depends(d.optional_current)):
        inv = db.open_invitation(token_hash(body.token))
        if not inv:
            raise HTTPException(404, "This invitation is invalid, expired or already used.")
        if p is not None:
            if p.email != inv["email"]:
                raise HTTPException(403, {"message": "This invitation was sent to a different email address.",
                                          "code": "wrong_account"})
            user_id = p.user_id
        else:
            if db.user_by_email(inv["email"]):
                raise HTTPException(409, {"message": "You already have an account. Sign in, then open the link again.",
                                          "code": "sign_in_required"})
            try:
                name = clean_name(body.display_name or "", "Name")
                check_password_policy(body.password or "")
            except AuthError as exc:
                raise HTTPException(400, str(exc)) from exc
            try:
                user_id = db.create_user(email=inv["email"], password_hash=hash_password(body.password or ""),
                                         display_name=name, verified=True)
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, {"message": "You already have an account. Sign in, then open the link again.",
                                          "code": "sign_in_required"}) from exc
        try:
            db.accept_invitation(inv, user_id)
        except ValueError as exc:
            raise HTTPException(404, "This invitation is invalid, expired or already used.") from exc
        db.mark_email_verified(user_id)  # the invitation link was delivered to this address
        if p is not None:
            d.clear_session(request)
        d.set_session(response, user_id, inv["org_id"])
        return d.me_for(user_id, inv["org_id"])

    # ---------- local/demo outbox ----------
    @app.get("/api/dev/outbox")
    def dev_outbox(to: str):
        if not (settings.dev_outbox and d.mailer.backend == "outbox"):
            raise HTTPException(404, "Not found.")
        try:
            email = normalize_email(to)
        except AuthError as exc:
            raise HTTPException(400, str(exc)) from exc
        # Previews restrict the inbox to their synthetic demo domains, so it never shows mail (and the
        # reset or invitation tokens in it) for any other address.
        allowed = settings.dev_outbox_domains
        if allowed and email.rpartition("@")[2] not in allowed:
            raise HTTPException(404, "Not found.")
        return {"messages": [{k: m[k] for k in ("subject", "body", "kind", "created_at")} for m in db.outbox(email)]}
