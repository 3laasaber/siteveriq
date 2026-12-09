"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, api, type Domain } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { Icon } from "@/components/Icon";
import { formatTime } from "../ui";

function CopyField({ label, value, testId }: { label: string; value: string; testId: string }) {
  const { t } = usePrefs();
  const [done, setDone] = useState(false);
  return (
    <div className="copy-field">
      <span className="copy-label">{label}</span>
      <code dir="ltr" data-testid={testId}>
        {value}
      </code>
      <button
        type="button"
        className="button secondary small"
        onClick={() => {
          navigator.clipboard?.writeText(value).then(
            () => {
              setDone(true);
              setTimeout(() => setDone(false), 1500);
            },
            () => setDone(false),
          );
        }}
      >
        <Icon name={done ? "check" : "copy"} size={16} />
        <span>{done ? t("copied") : t("copy")}</span>
        <span className="visually-hidden"> {label}</span>
      </button>
    </div>
  );
}

function DomainCard({ d, canEdit, onChange, i }: { d: Domain; canEdit: boolean; onChange: () => void; i: number }) {
  const { t, lang } = usePrefs();
  const [busy, setBusy] = useState<"dns" | "http" | "delete" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const verified = d.status === "verified";
  const expired = d.status === "expired";

  async function act(kind: "dns" | "http" | "delete") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "delete") await api.deleteDomain(d.id);
      else await api.verifyDomain(d.id, kind);
      onChange();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    } finally {
      setBusy(null);
    }
  }

  return (
    <li className="card domain" data-testid="domain" data-status={d.status} style={{ ["--i" as string]: i }}>
      <header className="domain-head">
        <h2 className="mono" dir="ltr">
          {d.hostname}
        </h2>
        <span className={`badge ${verified ? "ok" : "pending"}`} data-testid="domain-status">
          <Icon name={verified ? "check" : "clock"} size={14} />
          {verified ? t("domainVerified") : expired ? t("domainExpired") : t("domainPending")}
        </span>
      </header>
      {verified && d.proof_expires_at && (
        <p className="help" data-testid="domain-expiry">
          {t("domainValidUntil")} {formatTime(d.proof_expires_at, lang)}
        </p>
      )}
      {expired && (
        <p className="notice" data-testid="domain-expired">
          {t("domainExpiredHelp")}
        </p>
      )}
      {d.approved_local_fixture && <p className="help">{t("localFixture")}</p>}
      {!verified && (
        <div className="domain-steps">
          <p>{t("dnsStep")}</p>
          <CopyField label={t("recordName")} value={d.instructions.dns.name} testId="dns-name" />
          <CopyField label={t("recordValue")} value={d.instructions.dns.value} testId="dns-value" />
          <p>{t("httpStep")}</p>
          <CopyField label={t("fileUrl")} value={d.instructions.http.url} testId="http-url" />
          <CopyField label={t("fileBody")} value={d.instructions.http.body} testId="http-body" />
        </div>
      )}
      {d.last_checked_at && (
        <p className="help" data-testid="domain-result">
          {t("lastCheck")}: {formatTime(d.last_checked_at, lang)} — <span dir="ltr">{d.last_result}</span>
        </p>
      )}
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {canEdit && (
        <div className="toolbar" style={{ margin: 0 }}>
          {!verified && (
            <>
              <button type="button" className="button" disabled={!!busy} onClick={() => act("dns")} data-testid="verify-dns">
                {busy === "dns" ? t("pleaseWait") : t("verifyWithDns")}
              </button>
              <button type="button" className="button secondary" disabled={!!busy} onClick={() => act("http")} data-testid="verify-http">
                {busy === "http" ? t("pleaseWait") : t("verifyWithHttp")}
              </button>
            </>
          )}
          {verified && d.method && (
            <button type="button" className="button secondary" disabled={!!busy} onClick={() => act(d.method!)}
              data-testid="recheck-domain">
              {busy === d.method ? t("pleaseWait") : t("recheckDomain")}
            </button>
          )}
          <button type="button" className="button danger" disabled={!!busy} onClick={() => act("delete")}>
            {t("remove")}
            <span className="visually-hidden"> {d.hostname}</span>
          </button>
        </div>
      )}
    </li>
  );
}

export default function DomainsPage() {
  const { t } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [list, setList] = useState<Domain[] | null>(null);
  const [required, setRequired] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.domains();
      setList(r.domains);
      setRequired(r.required);
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const value = input.current?.value ?? "";
    setBusy(true);
    setError(null);
    try {
      await api.addDomain(value);
      if (input.current) input.current.value = "";
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack enter">
      {!required && <p className="notice">{t("verificationOff")}</p>}
      {canEdit ? (
        <form className="card add-domain" onSubmit={add} style={{ ["--i" as string]: 0 }}>
          <div className="field">
            <label htmlFor="domain-input">{t("domainName")}</label>
            <div className="inline-form">
              <input id="domain-input" ref={input} type="text" required maxLength={300} dir="ltr" inputMode="url"
                autoComplete="url" placeholder="example.com" aria-describedby="domain-help" data-testid="domain-input" />
              <button type="submit" className="button" disabled={busy} data-testid="add-domain">
                {busy ? t("pleaseWait") : t("addDomain")}
              </button>
            </div>
            <p id="domain-help" className="help">
              {t("domainHelp")}
            </p>
          </div>
        </form>
      ) : (
        <p className="notice">{t("domainsReadOnly")}</p>
      )}
      {error && (
        <p className="alert" role="alert" data-testid="domain-error">
          {error}
        </p>
      )}
      {list === null ? (
        <p className="muted">{t("loading")}</p>
      ) : list.length === 0 ? (
        <p className="card muted" data-testid="no-domains">
          {t("noDomains")}
        </p>
      ) : (
        <ul className="domain-list" aria-label={t("domains")}>
          {list.map((d, i) => (
            <DomainCard key={d.id} d={d} canEdit={canEdit} onChange={load} i={i + 1} />
          ))}
        </ul>
      )}
    </div>
  );
}
