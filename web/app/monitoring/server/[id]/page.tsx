"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type ConnectorDetail } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { Keys, StateBadge, keyName } from "@/components/ServerWatch";
import { formatNumber, formatTime } from "../../../ui";

const OVER = ["undone", "refused", "not_applied", "changed"];
const ADDS: Record<string, string> = { frame: "x-frame-options", nosniff: "x-content-type-options", referrer: "referrer-policy", hsts: "strict-transport-security" };
const TUNE = [["interval_s", "srv.interval", 30, 3600, 60], ["fail_after", "srv.failAfter", 2, 20, 3], ["recover_after", "srv.recoverAfter", 1, 20, 2], ["cooldown_s", "srv.cooldown", 0, 86400, 900]] as const;

export default function ServerPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [c, setC] = useState<ConnectorDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);

  const load = useCallback(() => api.connector(id).then(setC, (e) => setError(e instanceof ApiError && e.status === 404 ? t("notFound") : t("apiDown"))), [id, t]);
  useEffect(() => {
    void load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    setError(null);
    setSaid(null);
    try {
      await what();
      await load();
      if (done) setSaid(done);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }
  function tune(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    void act(() => api.tuneConnector(id, Object.fromEntries(TUNE.map(([k]) => [k, Number(form.get(k))]))), t("srv.saved"));
  }

  if (!c) return error ? <p className="alert" role="alert">{error} <Link href="/monitoring">{t("monitoring")}</Link></p> : <p className="muted">{t("loading")}</p>;
  const odd = c.keys.filter((k) => k.state === "problem" && k.key.startsWith("header:"));

  return (
    <div className="stack enter">
      <section className="card" aria-labelledby="srv-host">
        <h2 id="srv-host"><bdi dir="ltr">{c.host}</bdi></h2>
        <dl className="monitor-facts">
          <div><dt>{t("srv.monitor")}</dt><dd><StateBadge kind="monitor" value={c.monitor} /></dd></div>
          <div><dt>{t("srv.provider")}</dt><dd><StateBadge kind="provider" value={c.provider} /></dd></div>
          <div><dt>{t("srv.policy")}</dt><dd><StateBadge kind="policy" value={c.policy} /></dd></div>
          <div data-testid="srv-last"><dt>{t("srv.last")}</dt><dd>{c.looked_at ? formatTime(c.looked_at, lang) : t("srv.notYet")}</dd></div>
          <div data-testid="srv-next"><dt>{t("srv.next")}</dt><dd>{c.monitor !== "running" || !c.looked_at || !c.interval_s ? t("srv.nextUnknown") : formatTime(c.looked_at + c.interval_s, lang)}</dd></div>
          <div data-testid="srv-mode"><dt>{t("srv.mode")}</dt><dd>{c.mode ? t(`srv.mode.${c.mode}`) : t("srv.notYet")}</dd></div>
          <div data-testid="srv-may"><dt>{t("srv.may")}</dt><dd>{!c.mode ? t("srv.notYet") : c.mode !== "guard" || c.stopped || !c.allow.length ? t("srv.mayNothing") : <>
            {c.allow.map((m, i) => <span key={m}>{i > 0 && <br />}<bdi dir="ltr">{ADDS[m] ?? m}</bdi> ({t(c.auto.includes(m) ? "srv.mayAuto" : "srv.mayAsk")})</span>)}</>}</dd></div>
        </dl>
        <p className="help">{t("srv.states")} {c.seen_at ? fill(t("srv.seen"), { at: formatTime(c.seen_at, lang) }) : t("srv.never")}</p>
        {c.stopped && <p className="notice">{t("srv.stopped")}</p>}
        {error && <p className="alert" role="alert">{error}</p>}
        <p role="status" className="good">{said}</p>
      </section>

      <section className="card" aria-labelledby="srv-now">
        <h2 id="srv-now">{t("srv.now")}</h2>
        <Keys keys={c.keys} />
        {canEdit && odd.map((k) => (
          <p key={k.key}><button type="button" className="button secondary small" disabled={busy} onClick={() => act(() => api.acceptHeader(id, k.key.slice(7)), t("srv.accepted"))}>
            {t("srv.accept")}: <bdi dir="ltr">{k.key.slice(7)}</bdi></button></p>
        ))}
      </section>

      {c.proposals.length > 0 && (
        <section className="card" aria-labelledby="srv-offers">
          <h2 id="srv-offers">{t("srv.offers")}</h2>
          {c.proposals.map((p) => (
            <div key={p.measure} className="srv-offer" data-testid="srv-offer">
              <p>{p.possible ? fill(t("srv.offer"), { host: c.host }) : t("srv.lost")}</p>
              <pre dir="ltr" tabIndex={0}><code>{`${p.header}: ${p.value}`}</code></pre>
              {p.possible ? <>
                <p className="help">{t("srv.offerSteps")}</p>
                {canEdit && <button type="button" className="button" disabled={busy} onClick={() => act(() => api.approveChange(id, p.measure))} data-testid="srv-approve">{t("srv.approve")}</button>}
              </> : <p className="help">{t("srv.cannot")}</p>}
            </div>
          ))}
        </section>
      )}

      <section className="card" aria-labelledby="srv-changes">
        <h2 id="srv-changes">{t("srv.changes")}</h2>
        {c.changes.length === 0 ? <p className="empty">{t("srv.noChanges")}</p> : (
          <ul className="srv-keys">
            {c.changes.map((x) => (
              <li key={x.id} data-testid="srv-change" data-phase={x.phase}>
                <span><strong><bdi dir="ltr">{x.header}</bdi></strong> <span className="help">{t(x.approved_by ? "srv.byPerson" : "srv.byConfig")}, {formatTime(x.approved_at, lang)}. {x.why && t(`srv.why.${x.why}`)}</span></span>
                <span>{t(`srv.phase.${x.phase}`)}</span>
                {canEdit && x.approved_by && !OVER.includes(x.phase) && (x.withdrawn_at ? <span className="help">{t("srv.takingBack")}</span>
                  : <button type="button" className="button secondary small" disabled={busy} onClick={() => act(() => api.withdrawChange(id, x.id))} data-testid="srv-withdraw">{t("srv.takeBack")}</button>)}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card" aria-labelledby="srv-events">
        <h2 id="srv-events">{t("srv.events")}</h2>
        {c.dropped > 0 && <p className="notice">{fill(t("srv.dropped"), { n: formatNumber(c.dropped, lang) })}</p>}
        {c.events.length === 0 ? <p className="empty">{t("srv.noEvents")}</p> : (
          <ul className="srv-keys">
            {c.events.slice(0, 50).map((e) => (
              <li key={e.n} data-testid="srv-event" data-kind={e.kind}>
                <span>{e.kind === "change" ? <>{t(`srv.phase.${String(e.detail.phase)}`)} {e.detail.why ? <span className="help">{t(`srv.why.${String(e.detail.why)}`)}</span> : null}</>
                  : <><strong>{t(`srv.${e.kind}`)}</strong>: {keyName(e.key, t)}</>}</span>
                <span className="help">{formatTime(e.at, lang)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {canEdit && (
        <section className="card" aria-labelledby="srv-settings">
          <h2 id="srv-settings">{t("srv.settings")}</h2>
          <form onSubmit={tune}>
            <div className="connect-fields">
              {TUNE.map(([k, label, min, max, usual]) => (
                <div className="field" key={k}><label htmlFor={`srv-${k}`}>{t(label)}</label>
                  <input id={`srv-${k}`} name={k} type="number" dir="ltr" required min={min} max={max} defaultValue={c.settings[k] ?? usual} /></div>
              ))}
            </div>
            <div className="toolbar"><button className="button" disabled={busy}>{t("srv.save")}</button>
              {!asking && <button type="button" className="button danger" onClick={() => setAsking(true)} data-testid="srv-remove">{t("srv.remove")}</button>}</div>
          </form>
          {asking && (
            <div className="toolbar" role="group" aria-label={t("srv.remove")}>
              <span>{fill(t("srv.removeSure"), { host: c.host })}</span>
              <button type="button" className="button danger small" disabled={busy} onClick={() => act(async () => { await api.removeConnector(id); router.push("/monitoring"); })} data-testid="srv-remove-yes">{t("srv.remove")}</button>
              <button type="button" className="button secondary small" onClick={() => setAsking(false)}>{t("srv.keep")}</button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
