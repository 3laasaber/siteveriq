"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Delta } from "@/components/Comparison";
import { ScanRows, StartScan, band, problems, siteName } from "@/components/Scans";
import { ACTIVE, api, type Dashboard, type RunSummary } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatNumber, formatWhen } from "./ui";

const POLL_MS = 2500;
const RECENT = 5;
const POSE = { great: "w_cheer", fair: "w_look", poor: "w_shock" } as const;

/** Two questions, answered first: how is my website doing, and what do I fix now? */
export default function HomePage() {
  const { t, lang } = usePrefs();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [sites, setSites] = useState<Dashboard["sites"] | null>(null);
  const [target, setTarget] = useState("");
  const [failed, setFailed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const live = useRef(true);
  const finished = useRef(-1);

  const load = useCallback(async () => {
    try {
      const { runs } = await api.runs();
      const done = runs.filter((r) => !ACTIVE.has(r.status)).length;
      if (done !== finished.current) {
        const d = await api.dashboard();
        if (!live.current) return;
        finished.current = done;
        setSites(d.sites);
      }
      if (!live.current) return;
      setRuns(runs);
      setFailed(false);
      if (runs.length > done) timer.current = setTimeout(load, POLL_MS);
    } catch {
      if (live.current) setFailed(true);
    }
  }, []);

  useEffect(() => {
    live.current = true;
    load();
    return () => {
      live.current = false;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]);

  if (!runs || !sites) {
    return failed ? <p className="alert" role="alert">{t("apiDown")}</p> : <p className="muted">{t("loading")}</p>;
  }

  const n = (v: number) => formatNumber(v, lang);
  const site = sites.find((s) => s.target === target) ?? sites[0];
  const running = runs.find((r) => ACTIVE.has(r.status));
  const state = site && site.score !== null ? band(site.score) : null;
  const count = site ? problems(site.severities) : 0;
  const serious = site ? site.severities.critical + site.severities.high : 0;

  return (
    <div className="home" data-testid="overview">
      {failed && <p className="alert" role="alert">{t("apiDown")}</p>}
      {running && (
        <p className="home-running" role="status">
          <span className="live-dot" aria-hidden="true" />
          <span>{t("home.running")} <bdi dir="ltr">{siteName(running.target_url)}</bdi></span>
          <Link className="button small" href={`/runs/${running.id}`}>{t("home.watch")}</Link>
        </p>
      )}

      <section className="home-stage" data-band={state ?? undefined} aria-labelledby="home-h">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/owl/${state ? POSE[state] : "w_look"}.webp`} alt="" width={200} height={200} />
        <div className="home-say">
          {site && (sites.length > 1 ? (
            <select className="home-site" aria-label={t("dash.site")} value={site.target} dir="ltr" onChange={(e) => setTarget(e.target.value)} data-testid="home-site">
              {sites.map((s) => <option key={s.target} value={s.target}>{siteName(s.target)}</option>)}
            </select>
          ) : <p className="home-site"><bdi dir="ltr">{siteName(site.target)}</bdi></p>)}
          <h2 id="home-h">{t(site ? `v.${state ?? "noScore"}` : "home.first")}</h2>
          {site ? (
            <>
              <p>
                {count === 0 ? t("v.clean") : t(serious ? "home.countSerious" : "home.count").replace("{n}", n(count)).replace("{s}", n(serious))}{" "}
                <span className="muted">{t("dash.lastScan")}: {formatWhen(site.scanned_at, lang)}</span>
              </p>
              <div className="toolbar">
                <Link className="button" href={`/runs/${site.run_id}`} data-testid="home-open">{t(count ? "home.see" : "dash.openScan")}</Link>
                <Link className="button secondary" href={`/runs/new?url=${encodeURIComponent(site.target)}`}>{t("v.again")}</Link>
              </div>
            </>
          ) : <><p>{t("home.firstLead")}</p><StartScan /></>}
        </div>
        {site && site.score !== null && (
          <div className="home-score">
            <p dir="ltr" data-testid="home-score"><strong>{site.score}</strong><span>/ 100<span className="visually-hidden"> {t("score")}</span></span></p>
            {site.previous_score !== null && site.previous_score !== site.score && (
              <p className="home-delta"><Delta value={site.score - site.previous_score} /> <span className="help">{t("dash.sincePrevious")}</span></p>
            )}
          </div>
        )}
      </section>

      {site && (
        <div className="home-grid">
          {site.first.length > 0 && (
            <section className="home-fix" aria-labelledby="fix-h">
              <h2 id="fix-h">{t("home.fixFirst")}</h2>
              <ol data-testid="fix-list">
                {site.first.map((f) => (
                  <li key={f.fingerprint}>
                    <Link href={`/runs/${site.run_id}?problem=${encodeURIComponent(f.fingerprint)}`} dir="auto">{f.text?.[lang]?.title ?? f.title}</Link>
                    <span className="home-meta"><SeverityBadge severity={f.severity} /> {t(`engine.${f.engine}`)}</span>
                  </li>
                ))}
              </ol>
              {count > site.first.length && <Link className="text-link" href={`/runs/${site.run_id}`}>{t("home.allProblems").replace("{n}", n(count))}</Link>}
            </section>
          )}
          <div className="home-side">
            <section aria-labelledby="new-h">
              <h2 id="new-h">{t("home.another")}</h2>
              <StartScan />
            </section>
            <section aria-labelledby="recent-h">
              <div className="card-head">
                <h2 id="recent-h">{t("home.recent")}</h2>
                {runs.length > RECENT && <Link className="text-link" href="/runs">{t("viewAll")}</Link>}
              </div>
              <ScanRows runs={runs.slice(0, RECENT)} />
            </section>
          </div>
        </div>
      )}
      {!site && runs.length > 0 && (
        <section aria-labelledby="recent-h">
          <h2 id="recent-h">{t("home.recent")}</h2>
          <ScanRows runs={runs.slice(0, RECENT)} />
        </section>
      )}
    </div>
  );
}
