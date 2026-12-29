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

/** Without the seconds: for lists, where the scan is what matters. */
export function formatWhen(epochSeconds: number, lang: string): string {
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-GB", { dateStyle: "medium", timeStyle: "short" }).format(new Date(epochSeconds * 1000));
}

export function formatNumber(value: unknown, lang: string): string {
  if (typeof value !== "number") return value === null || value === undefined ? "—" : String(value);
  return new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 6 }).format(value);
}

const locale = (lang: string) => (lang === "ar" ? "ar-EG" : "en-US");

/** Percent of a whole (0–100 input), localised: "30%" / "٣٠٪". */
export function formatPercent(pct: number, lang: string): string {
  return new Intl.NumberFormat(locale(lang), { style: "percent", maximumFractionDigits: 0 }).format(pct / 100);
}

/** US dollars with localised digits and symbol placement; tiny values keep enough precision to stay honest. */
export function formatUsd(value: number, lang: string): string {
  return new Intl.NumberFormat(locale(lang), {
    style: "currency",
    currency: "USD",
    currencyDisplay: "narrowSymbol",
    minimumFractionDigits: value === 0 ? 0 : 2,
    maximumFractionDigits: value > 0 && value < 0.01 ? 4 : 2,
  }).format(value);
}
