"use client";

import type { ComparedFinding, ScanComparison } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatNumber, formatTime } from "@/app/ui";

export function Delta({ value }: { value: number }) {
  const { t, lang } = usePrefs();
  if (!value) return <span className="delta">{t("cmp.same")}</span>;
  return (
    <span className={`delta ${value > 0 ? "up" : "down"}`}>
      <span aria-hidden="true">{value > 0 ? "▲" : "▼"}</span> {t(value > 0 ? "cmp.better" : "cmp.worse")} {formatNumber(Math.abs(value), lang)}
    </span>
  );
}

function Group({ title, items, count, tone }: { title: string; items: ComparedFinding[]; count: number; tone: string }) {
  const { t, lang } = usePrefs();
  return (
    <section className={`cmp-group cmp-${tone}`}>
      <h3>{title} ({formatNumber(count, lang)})</h3>
      {items.length === 0 ? <p className="help">{t("cmp.none")}</p> : (
        // Long lists scroll, so the keyboard must be able to reach them.
        <ul tabIndex={0} aria-label={title}>
          {items.map((f) => (
            <li key={f.fingerprint}><SeverityBadge severity={f.severity} /> <span dir="auto">{f.text?.[lang]?.title ?? f.title}</span></li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Before and after: both scores of every engine, then what was fixed, what is new and what is still open. */
export function Comparison({ data }: { data: ScanComparison }) {
  const { t, lang } = usePrefs();
  return (
    <div className="cmp" data-testid="comparison">
      <p className="help">
        {t("cmp.before")}: {formatTime(data.old_run.created_at, lang)} · {t("cmp.after")}: {formatTime(data.new_run.created_at, lang)}
      </p>
      {!data.score_change.overall && <p data-testid="cmp-incomparable">{t("cmp.incomparable")}</p>}
      <div className="cmp-scores">
        {Object.keys(data.score_change).sort((a, b) => Number(b === "overall") - Number(a === "overall")).map((k) => {
          const s = data.score_change[k];
          return (
            <div key={k} className={`cmp-score${k === "overall" ? " main" : ""}`} data-testid={`cmp-${k}`}>
              <span className="help">{k === "overall" ? t("dash.overall") : data.names[k]?.[lang] ?? k}</span>
              <span className="cmp-nums">
                <span className="cmp-old"><span className="visually-hidden">{t("cmp.before")} </span>{formatNumber(s.old, lang)}</span>
                <span aria-hidden="true">{lang === "ar" ? "←" : "→"}</span>
                <strong><span className="visually-hidden">{t("cmp.after")} </span>{formatNumber(s.new, lang)}</strong>
              </span>
              <Delta value={s.delta} />
            </div>
          );
        })}
      </div>
      <div className="cmp-groups">
        <Group title={t("cmp.fixed")} items={data.resolved_findings} count={data.resolved_issues} tone="ok" />
        <Group title={t("cmp.new")} items={data.new_findings} count={data.new_issues} tone="bad" />
        <Group title={t("cmp.open")} items={data.persisted_findings} count={data.summary.persisted_issues} tone="open" />
        {data.not_checked_issues > 0 && <Group title={t("cmp.notChecked")} items={data.not_checked_findings} count={data.not_checked_issues} tone="open" />}
      </div>
    </div>
  );
}
