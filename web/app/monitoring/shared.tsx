"use client";

import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "../ui";

export function MonitorBadge({ status }: { status: string }) {
  const { t } = usePrefs();
  return (
    <span className={`badge mon-${status}`} data-testid="monitor-status" data-status={status}>
      <span className="dot" aria-hidden="true" />
      {t(`mon.status.${status}`)}
    </span>
  );
}

export function intervalLabel(min: number, t: (k: string) => string, lang: string): string {
  if (min % 1440 === 0) return `${formatNumber(min / 1440, lang)} ${t("mon.days")}`;
  if (min % 60 === 0) return `${formatNumber(min / 60, lang)} ${t("mon.hours")}`;
  return `${formatNumber(min, lang)} ${t("mon.minutes")}`;
}
