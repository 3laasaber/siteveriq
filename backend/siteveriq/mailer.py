"""Outgoing email: verification, password reset and invitations.

Backends (SITEVERIQ_MAIL_BACKEND):

* ``outbox`` (default): messages are stored in the database and nothing leaves the machine. Used for local
  development, tests and the demo/staging preview. The outbox can be read through the API only when
  SITEVERIQ_DEV_OUTBOX=true (never enable that on a real deployment).
* ``smtp``: any SMTP relay, including free tiers (e.g. Brevo, Mailjet, Gmail with an app password).
  Host, port, user and sender come from environment variables; the password from SITEVERIQ_SMTP_PASSWORD.
  No credentials are stored in the code or the repository.
"""

from __future__ import annotations

import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol
from .brand import BRAND


class MailError(RuntimeError):
    pass


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    kind: str  # verify | reset | invite


class Mailer(Protocol):
    backend: str

    def send(self, mail: Mail) -> None: ...


class OutboxMailer:
    backend = "outbox"

    def __init__(self, db):
        self.db = db

    def send(self, mail: Mail) -> None:
        self.db.store_mail(mail.to, mail.subject, mail.text, mail.kind)


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    user: str
    sender: str
    starttls: bool

    @property
    def missing(self) -> list[str]:
        out = []
        if not self.host:
            out.append("SITEVERIQ_SMTP_HOST")
        if not self.sender:
            out.append("SITEVERIQ_MAIL_FROM")
        if self.user and not os.environ.get("SITEVERIQ_SMTP_PASSWORD"):
            out.append("SITEVERIQ_SMTP_PASSWORD")
        return out


def smtp_settings_from_env() -> SmtpSettings:
    return SmtpSettings(
        host=os.environ.get("SITEVERIQ_SMTP_HOST", "").strip(),
        port=int(os.environ.get("SITEVERIQ_SMTP_PORT", "587")),
        user=os.environ.get("SITEVERIQ_SMTP_USER", "").strip(),
        sender=os.environ.get("SITEVERIQ_MAIL_FROM", "").strip(),
        starttls=os.environ.get("SITEVERIQ_SMTP_STARTTLS", "true").strip().lower() not in ("0", "false", "no"),
    )


class SmtpMailer:
    backend = "smtp"

    def __init__(self, cfg: SmtpSettings, timeout: float = 15.0):
        if cfg.missing:
            raise MailError("SMTP is not configured: " + ", ".join(cfg.missing))
        self.cfg = cfg
        self.timeout = timeout

    def send(self, mail: Mail) -> None:
        msg = EmailMessage()
        msg["From"] = self.cfg.sender
        msg["To"] = mail.to
        msg["Subject"] = mail.subject
        msg.set_content(mail.text)
        ctx = ssl.create_default_context()
        try:
            if self.cfg.port == 465:
                with smtplib.SMTP_SSL(self.cfg.host, self.cfg.port, timeout=self.timeout, context=ctx) as s:
                    self._login_and_send(s, msg)
            else:
                with smtplib.SMTP(self.cfg.host, self.cfg.port, timeout=self.timeout) as s:
                    if self.cfg.starttls:
                        s.starttls(context=ctx)
                    self._login_and_send(s, msg)
        except (OSError, smtplib.SMTPException) as exc:
            raise MailError(f"Email could not be sent ({exc.__class__.__name__}).") from exc

    def _login_and_send(self, s: smtplib.SMTP, msg: EmailMessage) -> None:
        if self.cfg.user:
            s.login(self.cfg.user, os.environ.get("SITEVERIQ_SMTP_PASSWORD", ""))
        s.send_message(msg)


def make_mailer(backend: str, db) -> Mailer:
    if backend == "smtp":
        return SmtpMailer(smtp_settings_from_env())
    return OutboxMailer(db)


# ---------- message templates (English + Arabic in one message) ----------
def verify_mail(to: str, link: str) -> Mail:
    return Mail(to, "Confirm your email · تأكيد بريدك الإلكتروني", (
        f"Confirm your email address for {BRAND}:\n{link}\n\nThis link expires in 24 hours. "
        "If you did not create an account, ignore this message.\n\n"
        f"أكّد بريدك الإلكتروني في {BRAND}:\n{link}\n\nتنتهي صلاحية الرابط خلال 24 ساعة. "
        "إذا لم تنشئ حسابًا، تجاهل هذه الرسالة.\n"), "verify")


def reset_mail(to: str, link: str) -> Mail:
    return Mail(to, "Reset your password · إعادة تعيين كلمة المرور", (
        f"Someone asked to reset the {BRAND} password for this address:\n{link}\n\n"
        "The link expires in 1 hour and works once. If it was not you, ignore this message; "
        "your password stays the same.\n\n"
        f"طُلبت إعادة تعيين كلمة مرور {BRAND} لهذا العنوان:\n{link}\n\n"
        "تنتهي صلاحية الرابط خلال ساعة ويعمل مرة واحدة. إن لم تكن أنت، تجاهل الرسالة؛ كلمة مرورك لن تتغير.\n"), "reset")


def invite_mail(to: str, org_name: str, inviter: str, link: str) -> Mail:
    return Mail(to, f"Join {org_name} on {BRAND} · انضم إلى {org_name}", (
        f"{inviter} invited you to the {org_name} workspace on {BRAND}:\n{link}\n\n"
        "The invitation expires in 7 days.\n\n"
        f"دعاك {inviter} إلى مساحة عمل {org_name} في {BRAND}:\n{link}\n\nتنتهي صلاحية الدعوة خلال 7 أيام.\n"), "invite")


def scan_mail(to: str, run: dict, findings: list[dict], new: list[dict], resolved: list[dict], compared: bool,
              link: str, points: int | None = None) -> Mail:
    """Result of a scheduled scan. Counts and finding titles only, never page content."""
    site = run["target_url"]
    if run["status"] != "completed":
        return Mail(to, f"Scheduled scan did not finish: {site} · لم يكتمل الفحص المجدول", (
            f"The scheduled scan of {site} did not finish:\n{link}\n\nلم يكتمل الفحص المجدول لموقع {site}:\n{link}\n"), "scan")
    en_score, ar_score = (f"Score: {points}/100", f"الدرجة: {points}/100") if points is not None else ("No overall score: too little was checked", "لا درجة عامة: ما فُحص لا يكفي")
    urgent = sum(f["severity"] in ("critical", "high") for f in findings)

    def part(lang: str, heading: str, items: list[dict]) -> str:
        if not items:
            return ""
        return f"\n{heading}:\n" + "".join(
            f"- {(f.get('text') or {}).get(lang, {}).get('title') or f['title']}\n" for f in items[:10])

    en = f"The scheduled scan of {site} finished.\n{en_score}. Critical or high: {urgent}. All findings: {len(findings)}.\n"
    ar = f"اكتمل الفحص المجدول لموقع {site}.\n{ar_score}. حرجة أو عالية: {urgent}. كل النتائج: {len(findings)}.\n"
    if compared:
        en += f"Since the previous scan: {len(new)} new, {len(resolved)} resolved.\n"
        ar += f"منذ الفحص السابق: {len(new)} جديدة، {len(resolved)} تم حلها.\n"
        en += part("en", "New", new) + part("en", "Resolved", resolved)
        ar += part("ar", "الجديدة", new) + part("ar", "التي تم حلها", resolved)
    return Mail(to, f"Scan finished: {site}{f' ({points}/100)' if points is not None else ''} · اكتمل الفحص", f"{en}\n{link}\n\n{ar}\n{link}\n", "scan")
