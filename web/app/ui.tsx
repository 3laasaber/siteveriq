"use client";

import { usePrefs } from "@/lib/prefs";

export function StatusBadge({ status }: { status: string }) {
  const { t } = usePrefs();
  return (
    <span className={`badge st-${status}`} data-testid="run-status" data-status={status}>
      {t(`status.${status}`)}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const { t } = usePrefs();
  return <span className={`badge sev-${severity}`}>{t(`sev.${severity}`)}</span>;
}

export function formatTime(epochSeconds: number | null, lang: string): string {
  if (!epochSeconds) return "—";
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-GB", { dateStyle: "medium", timeStyle: "medium" }).format(
    new Date(epochSeconds * 1000),
  );
}

export function formatNumber(value: unknown, lang: string): string {
  if (typeof value !== "number") return value === null || value === undefined ? "—" : String(value);
  return new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 6 }).format(value);
}
