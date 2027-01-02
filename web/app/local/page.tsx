"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Icon } from "@/components/Icon";
import { ApiError, api, type LocalState } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "../ui";
import { Online } from "./Online";
import "./local.css";

const KEEP = [7, 30, 90, 365, 0];
/** Ended: the program is gone, and this page is all that is left of it. */
type Ended = "stopped" | "wiped";

export default function LocalPage() {
  const { t, lang } = usePrefs();
  const router = useRouter();
  const [s, setS] = useState<LocalState | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [ended, setEnded] = useState<Ended | null>(null);
  const [wiping, setWiping] = useState(false);

  const size = useCallback((mb: number | null) => mb === null ? "?" : `${formatNumber(mb >= 1000 ? Math.round(mb / 100) / 10 : Math.round(mb), lang)} ${mb >= 1000 ? "GB" : "MB"}`, [lang]);
  const load = useCallback(() => api.local().then(setS, () => setError(t("apiDown"))), [t]);
  useEffect(() => { load(); }, [load]);

  async function act(name: string, what: () => Promise<unknown>) {
    if (busy) return;
    setBusy(name);
    setError("");
    setNote("");
    try {
      await what();
      if (name !== "stop" && name !== "wipe") await load();
    } catch (e) {
      const got = e instanceof ApiError ? e : null;
      const why = got?.code && `loc.why.${got.code}`;
      setError(why && t(why) !== why ? fill(t(why), { name: String(got?.info.name ?? ""), now: size(Number(got?.info.free_mb ?? 0)), need: size(Number(got?.info.need_mb ?? 0)) }) : got?.message ?? t("apiDown"));
    } finally {
      setBusy("");
    }
  }

  const tryIt = () => act("try", async () => {
    const { url } = s?.practice.running ? s.practice : await api.localPractice(true);
    const run = await api.create({ target_url: url, planner: "agent", mode: "none", lang, max_steps: 400, max_seconds: 1200, max_ai_cost_usd: 0, authorization_confirmed: true });
    await api.localSeen();
    router.push(`/runs/${run.id}`);
  });

  if (ended) {
    return (
      <section className="card loc-ended" role="status" data-testid="local-ended">
        <h2>{t(`loc.${ended}`)}</h2>
        <p>{t(`loc.${ended}Text`)}</p>
      </section>
    );
  }
  if (!s) return error ? <p className="alert" role="alert">{error}</p> : <p className="muted">{t("loading")}</p>;
  const c = s.checks;
  const need = (now: number | null, wanted: number): [boolean, string] => now !== null && now < wanted ? [false, fill(t("loc.low"), { now: size(now), need: size(wanted) })] : [true, size(now)];

  return (
    <div className="loc">
      {error && <p className="alert" role="alert">{error}</p>}
      {note && <p className="notice" role="status">{note}</p>}

      <section className="loc-hello" aria-labelledby="loc-hello">
        <img src="/owl/w_look.webp" alt="" width={112} height={112} />
        <div>
          <h2 id="loc-hello">{t("loc.welcome")}</h2>
          <p>{t("loc.welcomeText")}</p>
          <p className="loc-row">
            <button type="button" className="button" aria-disabled={!!busy} onClick={tryIt} data-testid="try-practice">{t(busy === "try" ? "loc.trying" : "loc.tryNow")}</button>
            <Link className="button secondary" href="/runs/new">{t("loc.own")}</Link>
          </p>
        </div>
      </section>

      <section aria-labelledby="loc-checks">
        <h2 id="loc-checks">{t("loc.checks")}</h2>
        <dl className="loc-checks" data-testid="local-checks">
          <Check name={t("loc.onlyHere")} state={[c.only_here, t("loc.onlyHereOk")]} extra={<bdi dir="ltr">{s.address}</bdi>} />
          <Check name={t("loc.browser")} state={[c.browser, t(c.browser ? "loc.browserOk" : "loc.browserMissing")]} />
          <Check name={t("loc.memory")} state={need(c.memory_free_mb, c.memory_need_mb)} />
          <Check name={t("loc.disk")} state={need(c.disk_free_mb, c.disk_need_mb)} />
          <Check name={t("loc.version")} state={[true, s.version]} />
        </dl>
      </section>

      <section aria-labelledby="loc-practice">
        <h2 id="loc-practice">{t("loc.practice")}</h2>
        {s.practice.running ? (
          <>
            <p>{t(s.practice.fixed ? "loc.practiceFixed" : "loc.practiceFaulty")} <bdi dir="ltr">{s.practice.url}</bdi></p>
            <p className="loc-row">
              <button type="button" className="button secondary small" onClick={() => act("repair", () => api.localRepaired(!s.practice.fixed))} data-testid="practice-repair">{t(s.practice.fixed ? "loc.break" : "loc.repair")}</button>
              <button type="button" className="button secondary small" onClick={() => act("off", () => api.localPractice(false))}>{t("loc.turnOff")}</button>
            </p>
          </>
        ) : <p className="help">{t("loc.practiceOff")}</p>}
      </section>

      <section aria-labelledby="loc-sites">
        <h2 id="loc-sites">{t("loc.sites")}</h2>
        <p className="help">{t("loc.sitesText")}</p>
        {s.sites.length ? (
          <ul className="loc-sites">
            {s.sites.map((site) => (
              <li key={site}>
                <bdi dir="ltr">{site}</bdi>
                <button type="button" className="icon-button" aria-label={fill(t("loc.closeSite"), { site })} onClick={() => act("site", () => api.localCloseSite(site))}><Icon name="close" size={16} /></button>
              </li>
            ))}
          </ul>
        ) : <p>{t("loc.noSites")}</p>}
        <form className="loc-form" onSubmit={(e: FormEvent<HTMLFormElement>) => {
          e.preventDefault();
          const form = e.currentTarget;
          act("site", async () => { await api.localOpenSite(String(new FormData(form).get("url"))); form.reset(); });
        }}>
          <div className="field">
            <label htmlFor="loc-url">{t("loc.siteAddress")}</label>
            <input id="loc-url" name="url" required dir="ltr" placeholder="http://localhost:3000" />
          </div>
          <label className="loc-ok"><input type="checkbox" required /> <span>{t("loc.siteOk")}</span></label>
          <button type="submit" className="button secondary" aria-disabled={!!busy}>{t("loc.openSite")}</button>
        </form>
      </section>

      <section aria-labelledby="loc-model">
        <h2 id="loc-model">{t("loc.model")}</h2>
        {s.model.on ? (
          <>
            <p data-testid="local-model">{fill(t("loc.modelOn"), { name: s.model.name })}</p>
            <p className="help">{t("loc.modelOnText")}</p>
            {s.model.reason && <p className="notice" role="status">{fill(t(`loc.why.${s.model.reason}`), { name: s.model.name, now: size(s.model.free_mb ?? 0), need: size(s.model.need_mb ?? 0) })}</p>}
            <button type="button" className="button secondary small" onClick={() => act("model", () => api.localModel(false, s.model.name))}>{t("loc.turnOff")}</button>
          </>
        ) : (
          <>
            <p data-testid="local-model">{t("loc.modelOff")}</p>
            <form className="loc-form" onSubmit={(e: FormEvent<HTMLFormElement>) => {
              e.preventDefault();
              const name = String(new FormData(e.currentTarget).get("model")).trim();
              act("model", () => api.localModel(true, name));
            }}>
              <div className="field">
                <label htmlFor="loc-name">{t("loc.modelName")}</label>
                <input id="loc-name" name="model" required dir="ltr" defaultValue={s.model.name} aria-describedby="loc-model-help" />
              </div>
              <button type="submit" className="button secondary" aria-disabled={!!busy}>{t(busy === "model" ? "loc.checking" : "loc.modelStart")}</button>
              <p className="help" id="loc-model-help">{fill(t("loc.modelHelp"), { need: size(6500) })}</p>
            </form>
          </>
        )}
      </section>

      <section aria-labelledby="loc-data">
        <h2 id="loc-data">{t("loc.data")}</h2>
        <p>{fill(t("loc.size"), { all: size(s.data_mb), pictures: size(s.pictures_mb), n: formatNumber(s.scans, lang) })}</p>
        <p className="help">{t("loc.folder")}: <bdi dir="ltr" className="loc-path">{s.folder}</bdi></p>
        <div className="field loc-keep">
          <label htmlFor="loc-days">{t("loc.keep")}</label>
          <select id="loc-days" value={s.days} aria-describedby="loc-days-help"
            onChange={(e) => act("days", async () => { const r = await api.localDays(Number(e.target.value)); setNote(fill(t("loc.forgotten"), { n: formatNumber(r.forgotten, lang) })); })}>
            {[...new Set([...KEEP, s.days])].map((d) => <option key={d} value={d}>{d ? new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-GB", { style: "unit", unit: "day", unitDisplay: "long" }).format(d) : t("loc.forever")}</option>)}
          </select>
          <p className="help" id="loc-days-help">{t("loc.keepText")}</p>
        </div>
        <p className="loc-row">
          <a className="button secondary small" href="/api/org/export" download>{t("loc.export")}</a>
          {!wiping && <button type="button" className="button danger small" onClick={() => setWiping(true)} data-testid="wipe">{t("loc.wipe")}</button>}
        </p>
        {wiping && (
          <form className="loc-form" onSubmit={(e: FormEvent<HTMLFormElement>) => {
            e.preventDefault();
            const confirm = String(new FormData(e.currentTarget).get("confirm"));
            act("wipe", async () => { await api.localWipe(confirm); setEnded("wiped"); });
          }}>
            <p>{t("loc.wipeText")}</p>
            <div className="field">
              <label htmlFor="loc-confirm">{t("loc.wipeConfirm")}</label>
              <input id="loc-confirm" name="confirm" required dir="ltr" autoComplete="off" autoFocus pattern="DELETE" />
            </div>
            <button type="submit" className="button danger" data-testid="wipe-now">{t("loc.wipeNow")}</button>
            <button type="button" className="button secondary" onClick={() => setWiping(false)}>{t("run.deleteNo")}</button>
          </form>
        )}
      </section>

      <Online />

      <section aria-labelledby="loc-stop">
        <h2 id="loc-stop">{t("loc.stop")}</h2>
        <p className="help">{t("loc.stopText")}</p>
        <button type="button" className="button secondary" onClick={() => act("stop", async () => { await api.localStop(); setEnded("stopped"); })} data-testid="local-stop">{t("loc.stop")}</button>
      </section>
    </div>
  );
}

function Check({ name, state: [ok, text], extra }: { name: string; state: [boolean, string]; extra?: ReactNode }) {
  return (
    <div data-ok={ok}>
      <dt>{name}</dt>
      <dd><Icon name={ok ? "check" : "alert"} size={18} /> <span>{text}</span> {extra}</dd>
    </div>
  );
}
