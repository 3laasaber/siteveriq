"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type Invitation, type Member, type Org } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { DemoInboxLink } from "@/components/DemoInboxLink";
import { useSession } from "@/lib/session";
import { formatTime } from "../ui";

const ROLES: Org["role"][] = ["owner", "admin", "member"];

/** Mirrors the server rule; the server decides. */
function canManage(actor: Org["role"], target: Org["role"]) {
  return actor === "owner" || (actor === "admin" && target !== "owner");
}

export default function TeamPage() {
  const { t, lang } = usePrefs();
  const { me, refresh } = useSession();
  const router = useRouter();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [invites, setInvites] = useState<Invitation[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<Invitation | null>(null);
  const [busy, setBusy] = useState(false);
  const role = me?.org.role ?? "member";
  const isAdmin = role === "owner" || role === "admin";

  const load = useCallback(async () => {
    try {
      const r = await api.members();
      setMembers(r.members);
      setInvites(r.invitations);
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    }
  }

  async function sendInvite(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setBusy(true);
    setSent(null);
    await run(async () => {
      const inv = await api.invite(String(f.get("email") ?? ""), f.get("role") === "admin" ? "admin" : "member");
      setSent(inv);
      form.reset();
    });
    setBusy(false);
  }

  return (
    <div className="bento enter">
      <section className="card span-7" aria-labelledby="members-h" style={{ ["--i" as string]: 0 }}>
        <h2 id="members-h">{t("members")}</h2>
        {members === null ? (
          <p className="muted">{t("loading")}</p>
        ) : (
          <ul className="member-list" data-testid="members">
            {members.map((m) => {
              const isSelf = m.email === me?.user.email;
              const manage = !isSelf && canManage(role, m.role);
              return (
                <li key={m.user_id} className="member-row" data-testid="member" data-email={m.email}>
                  <div className="who">
                    <strong>
                      {m.display_name} {isSelf && <span className="muted">({t("you")})</span>}
                    </strong>
                    <span className="muted" dir="ltr">
                      {m.email}
                    </span>
                    {!m.email_verified && <span className="help">{t("unverifiedBadge")}</span>}
                  </div>
                  <div className="actions">
                    {manage ? (
                      <label>
                        <span className="visually-hidden">
                          {t("changeRole")} {m.display_name}
                        </span>
                        <select
                          value={m.role}
                          data-testid="role-select"
                          onChange={(e) => run(() => api.setRole(m.user_id, e.target.value as Org["role"]))}
                        >
                          {ROLES.filter((r) => role === "owner" || r !== "owner").map((r) => (
                            <option key={r} value={r}>
                              {t(`role.${r}`)}
                            </option>
                          ))}
                        </select>
                      </label>
                    ) : (
                      <span className="badge" data-testid="member-role">
                        {t(`role.${m.role}`)}
                      </span>
                    )}
                    {manage && (
                      <button type="button" className="button danger small" onClick={() => run(() => api.removeMember(m.user_id))}>
                        {t("removeMember")}
                        <span className="visually-hidden"> {m.display_name}</span>
                      </button>
                    )}
                    {isSelf && (members?.length ?? 0) > 1 && (
                      <button
                        type="button"
                        className="button secondary small"
                        data-testid="leave-org"
                        onClick={() =>
                          run(async () => {
                            await api.removeMember(m.user_id);
                            await refresh();
                            router.replace("/login");
                          })
                        }
                      >
                        {t("leaveOrg")}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {error && (
          <p className="alert" role="alert" data-testid="team-error">
            {error}
          </p>
        )}
      </section>

      {isAdmin && (
        <section className="card span-5" aria-labelledby="invite-h" style={{ ["--i" as string]: 1 }}>
          <h2 id="invite-h">{t("inviteTitle")}</h2>
          <p className="help">{t("inviteHelp")}</p>
          <form className="auth-form" onSubmit={sendInvite}>
            <div className="field">
              <label htmlFor="invite-email">{t("email")}</label>
              <input id="invite-email" name="email" type="email" required maxLength={254} dir="ltr" autoComplete="off" />
            </div>
            <div className="field">
              <label htmlFor="invite-role">{t("role")}</label>
              <select id="invite-role" name="role" defaultValue="member">
                <option value="member">{t("role.member")}</option>
                <option value="admin">{t("role.admin")}</option>
              </select>
            </div>
            <div>
              <button type="submit" className="button" disabled={busy} data-testid="send-invite">
                {busy ? t("pleaseWait") : t("invite")}
              </button>
            </div>
          </form>
          {sent && (
            <div role="status" data-testid="invite-sent">
              <p className="help">{t("inviteSent")}</p>
              <code className="share-link" dir="ltr" data-testid="invite-link">
                {sent.accept_url}
              </code>
              <DemoInboxLink to={sent.email} />
            </div>
          )}
          <h3 style={{ marginTop: 20 }}>{t("pendingInvites")}</h3>
          {invites.length === 0 ? (
            <p className="help">{t("noPendingInvites")}</p>
          ) : (
            <ul className="invite-list" data-testid="invites">
              {invites.map((i) => (
                <li key={i.id} className="member-row">
                  <div className="who">
                    <strong dir="ltr">{i.email}</strong>
                    <span className="help">
                      {t(`role.${i.role}`)} · {t("expires")} {formatTime(i.expires_at, lang)}
                    </span>
                  </div>
                  <div className="actions">
                    <button type="button" className="button secondary small" onClick={() => run(() => api.revokeInvite(i.id))}>
                      {t("revoke")}
                      <span className="visually-hidden"> {i.email}</span>
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
