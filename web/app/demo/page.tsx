"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Comparison } from "@/components/Comparison";
import { Icon } from "@/components/Icon";
import { ACTIVE, ApiError, api, type DemoState, type Run, type ScanComparison } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { StatusBadge, formatTime } from "../ui";

/** The presentation flow on the built-in synthetic shop. Every result shown here comes from a real scan of it. */
export default function DemoPage() {
  const { t, lang } = usePrefs();
  const [demo, setDemo] = useState<DemoState | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [cmp, setCmp] = useState<ScanComparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    if (timer.current) clearTimeout(timer.current);
    try {
      const d = await api.demo();
      setDemo(d);
      if (!d.enabled) return;
      const mine = (await api.runs()).runs.filter((r) => r.target_url === d.shop_url);
      setRuns(mine);
      const done = mine.filter((r) => r.status === "completed");
      setCmp(done.length > 1 ? await api.compare(done[0].id, done[1].id) : null);
      if (mine.some((r) => ACTIVE.has(r.status))) timer.current = setTimeout(load, 2000);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    }
  }, [t]);

  useEffect(() => {
    load();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]);

  async function act(work: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    }
    await load();
    setBusy(false);
  }

  if (!demo) return error ? <p className="alert" role="alert">{error}</p> : <p className="muted">{t("loading")}</p>;
  if (!demo.enabled) return <p className="notice">{t("demo.off")}</p>;
  const running = runs.find((r) => ACTIVE.has(r.status));
  const locked = busy || !!running;
  const scan = () => api.create({
    target_url: demo.shop_url, planner: "heuristic", max_steps: 30, max_seconds: 180, max_ai_cost_usd: 0,
    authorization_confirmed: true, // the target is this product's own fixture, running beside it
  });

  return (
    <div className="stack" data-testid="demo">
      {error && <p className="alert" role="alert">{error}</p>}
      <section className="card">
        <h2>{t("demo.shop")}</h2>
        <p>{t("demo.shopNote")}</p>
        <p data-testid="demo-state" data-fixed={demo.fixed}>
          <span className={`pill ${demo.fixed ? "pill-ok" : "pill-off"}`}>{t(demo.fixed ? "demo.isFixed" : "demo.isBroken")}</span>{" "}
          <span className="mono" dir="ltr">{demo.shop_url}</span>
        </p>
        <ol><li>{t("demo.step1")}</li><li>{t("demo.step2")}</li><li>{t("demo.step3")}</li></ol>
        <div className="toolbar">
          <button type="button" className="button" disabled={locked} data-testid="demo-scan" onClick={() => act(scan)}>
            <Icon name="play" size={18} /> {t("demo.scan")}
          </button>
          <button type="button" className="button secondary" disabled={locked} data-testid="demo-toggle"
            onClick={() => act(() => api.setDemoShop(!demo.fixed))}>
            {t(demo.fixed ? "demo.break" : "demo.repair")}
          </button>
        </div>
        <p aria-live="polite">{running && <><StatusBadge status={running.status} /> <Link href={`/runs/${running.id}`}>{t("demo.watch")}</Link></>}</p>
      </section>
      {cmp && (
        <section className="card" aria-labelledby="demo-cmp">
          <h2 id="demo-cmp">{t("cmp.title")}</h2>
          <Comparison data={cmp} />
          <div className="toolbar">
            <a className="button" href={api.reportPdfUrl(cmp.new_run.id, lang)} download>{t("pdfReport")}</a>
            <Link className="button secondary" href={`/assistant?run=${cmp.new_run.id}`}>{t("ai.open")}</Link>
          </div>
        </section>
      )}
      {runs.length > 0 && (
        <section className="card" aria-labelledby="demo-scans">
          <h2 id="demo-scans">{t("demo.scans")}</h2>
          <ul className="runlist">
            {runs.slice(0, 6).map((r) => (
              <li key={r.id}>
                <span className="runlist-meta"><StatusBadge status={r.status} /> <Link href={`/runs/${r.id}`}>{formatTime(r.created_at, lang)}</Link></span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
