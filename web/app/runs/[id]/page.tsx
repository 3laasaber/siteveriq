"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ACTIVE, ApiError, api, type Finding, type Run, type RunDetail, type ScanComparison } from "@/lib/api";
import { Keep } from "@/components/run/Keep";
import { useLocal } from "@/lib/local";
import { usePrefs } from "@/lib/prefs";
import { StatusBadge, formatTime } from "../../ui";
import { Comparison } from "@/components/Comparison";
import { LiveCenter } from "@/components/live/LiveCenter";
import type { Moment } from "@/components/live/Player";
import { Areas, useReport } from "@/components/run/Areas";
import { EvidenceTabs } from "@/components/run/Evidence";
import { Problems, type OpenRequest } from "@/components/run/Problems";
import { ShareReport } from "@/components/run/Share";
import { Technical } from "@/components/run/Technical";
import { Verdict } from "@/components/run/Verdict";
import "./run.css";

const POLL_MS = 1500;

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = usePrefs();
  const local = useLocal();
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stopping, setStopping] = useState(false);
  const [historyRuns, setHistoryRuns] = useState<Run[]>([]);
  const [comparison, setComparison] = useState<ScanComparison | null>(null);
  const [open, setOpen] = useState<OpenRequest | null>(null);
  const [moment, setMoment] = useState<Moment | null>(null);
  const { report, failed } = useReport(run);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    if (timer.current) clearTimeout(timer.current);
    try {
      const r = await api.run(id);
      setRun(r);
      setError(null);
      if (timer.current) clearTimeout(timer.current);
      if (ACTIVE.has(r.status)) timer.current = setTimeout(load, POLL_MS);
    } catch (e) {
      const missing = e instanceof ApiError && e.status === 404;
      setError(missing ? t("notFound") : t("apiDown"));
      // A run that is not in this workspace stays not found; only transient failures are retried.
      if (!missing) timer.current = setTimeout(load, POLL_MS * 3);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  useEffect(() => {
    load();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]);

  const finished = run && !ACTIVE.has(run.status) ? run.id : null;
  // The previous scan of the same address is compared at once: that is the question after a fix.
  useEffect(() => {
    if (!finished) return;
    let live = true;
    api.history(finished).then(async ({ runs }) => {
      if (!live) return;
      setHistoryRuns(runs);
      const me = run!.created_at;
      const before = runs.filter((r) => r.created_at < me).sort((a, b) => b.created_at - a.created_at)[0];
      if (before && run!.status === "completed") {
        const c = await api.compare(finished, before.id);
        if (live) setComparison(c);
      }
    }).catch(() => {});
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished]);

  // The live view gives way to the result: the keyboard and the screen reader go with it.
  const wasActive = useRef(false);
  useEffect(() => {
    if (run && ACTIVE.has(run.status)) wasActive.current = true;
    else if (finished && wasActive.current) {
      wasActive.current = false;
      document.getElementById("verdict-h")?.focus();
    }
  }, [run, finished]);

  // A link from the home page names the problem to open.
  useEffect(() => {
    const fingerprint = new URLSearchParams(window.location.search).get("problem");
    if (finished && fingerprint) setOpen({ fingerprint, n: 1 });
  }, [finished]);

  async function compareWith(otherId: string) {
    const other = historyRuns.find((r) => r.id === otherId);
    if (!other || !run) return;
    // "Before" is always the older scan, whichever page this is.
    const [newer, older] = other.created_at < run.created_at ? [run.id, otherId] : [otherId, run.id];
    setComparison(await api.compare(newer, older).catch(() => null));
  }

  async function stop() {
    setStopping(true);
    try {
      await api.cancel(id);
    } catch (e) {
      // Finished in the meantime: the next answer shows the result.
      if (!(e instanceof ApiError && e.status === 409)) setError(e instanceof ApiError ? e.message : t("apiDown"));
      setStopping(false);
    }
    load();
  }

  if (!run) {
    return error ? (
      <p className="alert" role="alert" data-testid="run-error">{error}</p>
    ) : (
      <p>{t("loading")}</p>
    );
  }

  const active = ACTIVE.has(run.status);
  const show = (fingerprint: string) => setOpen((o) => ({ fingerprint, n: (o?.n ?? 0) + 1 }));
  const watch = (f: Finding) => {
    setMoment((m) => ({ fingerprint: f.fingerprint, step: f.step_idx, n: (m?.n ?? 0) + 1 }));
    document.getElementById("evidence")?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };

  return (
    <div className="run-page" data-active={active || undefined}>
      <header className="run-head">
        <Link href="/runs" className="run-back">
          <span aria-hidden="true">{lang === "ar" ? "→" : "←"}</span> {t("back")}
        </Link>
        <p className="run-target"><bdi dir="ltr">{run.target_url}</bdi></p>
        <StatusBadge status={run.status} />
        <span className="help">{formatTime(run.started_at ?? run.created_at, lang)}</span>
      </header>
      {error && <p className="alert" role="alert">{error}</p>}
      {run.error && <p className="alert" role="alert">{t("error")}: <code>{run.error}</code></p>}

      {active ? (
        <LiveCenter run={run} onGone={load} onStop={stop} stopping={stopping} />
      ) : (
        <>
          <Verdict run={run} comparison={comparison} onOpen={show} />
          {!local && <ShareReport run={run} />}
          <Problems run={run} open={open} onWatch={run.recording ? watch : null} />
          <Areas run={run} report={report} failed={failed} onOpen={show} />
          <EvidenceTabs run={run} moment={moment} />
          {historyRuns.length > 0 && (
            <section className="compare" data-testid="history-compare" aria-labelledby="cmp-h">
              <div className="section-head">
                <h2 id="cmp-h">{t("cmp.title")}</h2>
              </div>
              <div className="field">
                <label htmlFor="cmp-with">{t("cmp.lead")}</label>
                <select id="cmp-with" onChange={(e) => compareWith(e.target.value)}
                  value={comparison ? (comparison.old_run.id === run.id ? comparison.new_run.id : comparison.old_run.id) : ""}>
                  {!comparison && <option value="">—</option>}
                  {historyRuns.map((r) => <option key={r.id} value={r.id}>{formatTime(r.created_at, lang)}</option>)}
                </select>
              </div>
              {comparison && <Comparison data={comparison} />}
            </section>
          )}
          <Technical run={run} />
          <Keep run={run} />
        </>
      )}
    </div>
  );
}
