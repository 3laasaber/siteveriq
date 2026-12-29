"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ACTIVE, type RunSummary, type SeverityCounts } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { StatusBadge, formatNumber, formatWhen } from "@/app/ui";
import { Icon } from "./Icon";

/** "shop.example/ar" for "https://shop.example/ar": what people call the site. */
export const siteName = (url: string) => url.replace(/^https?:\/\//, "").replace(/\/$/, "");
/** An address typed the way people type it gets its scheme. */
export const withScheme = (v: string) => (!v.trim() || /^[a-z]+:\/\//i.test(v.trim()) ? v.trim() : `https://${v.trim()}`);
export const band = (score: number) => (score >= 90 ? "great" : score >= 60 ? "fair" : "poor");
/** Notes are not problems: they neither count nor cost points. */
export const problems = (c: SeverityCounts) => c.critical + c.high + c.medium + c.low;

/** Western digits in both languages: the Arabic-Indic zero is a single dot, which does not read as a score. */
export function Score({ value }: { value: number }) {
  const { t } = usePrefs();
  return (
    <span className="score-chip" data-band={band(value)} dir="ltr">
      <span className="visually-hidden">{t("score")} </span>{value}
    </span>
  );
}

/** Scans, newest first: the whole row opens the scan. */
export function ScanRows({ runs, testId }: { runs: RunSummary[]; testId?: string }) {
  const { t, lang } = usePrefs();
  return (
    <ul className="scans" data-testid={testId}>
      {runs.map((r) => {
        const serious = r.findings.critical + r.findings.high, others = problems(r.findings) - serious;
        return (
          <li key={r.id}>
            <span className="scan-mark">
              {r.score !== null ? <Score value={r.score} /> : (
                <span className="scan-nomark"><Icon name={ACTIVE.has(r.status) ? "search" : "minus"} size={18} /></span>
              )}
            </span>
            <span className="scan-text">
              <Link href={`/runs/${r.id}`} className="scan-site"><bdi dir="ltr">{siteName(r.target_url)}</bdi></Link>
              <span className="help">{formatWhen(r.created_at, lang)}</span>
            </span>
            <span className="scan-result">
              {r.status !== "completed" ? <StatusBadge status={r.status} /> : serious + others === 0 ? t("home.clean") : (
                <>
                  {serious > 0 && <b className="bad">{t("home.serious").replace("{n}", formatNumber(serious, lang))}</b>}
                  {others > 0 && <span>{t(serious ? "home.others" : "home.small").replace("{n}", formatNumber(others, lang))}</span>}
                </>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** One field: the address goes on to the new-scan page, where permission is confirmed. */
export function StartScan({ id = "start-url" }: { id?: string }) {
  const { t } = usePrefs();
  const router = useRouter();
  const [url, setUrl] = useState("");
  function go(e: FormEvent) {
    e.preventDefault();
    router.push(`/runs/new?url=${encodeURIComponent(withScheme(url))}`);
  }
  return (
    <form className="start-scan" onSubmit={go} data-testid="start-scan">
      <label htmlFor={id}>{t("home.address")}</label>
      <div>
        <input id={id} type="text" inputMode="url" autoCapitalize="none" spellCheck={false} dir="ltr" required placeholder="example.com" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="button" type="submit">{t("home.next")}</button>
      </div>
    </form>
  );
}
