"use client";

import { useEffect, useState } from "react";
import { ApiError, api, type MachineView } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "../ui";

export default function MachinePage() {
  const { t, lang } = usePrefs();
  const [d, setD] = useState<MachineView | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let on = true;
    const read = () => api.machine().then((r) => on && (setD(r), setError("")), (e) => on && setError(e instanceof ApiError && e.status === 404 ? t("machine.only") : t("apiDown")));
    read();
    const timer = setInterval(read, 10_000);
    return () => {
      on = false;
      clearInterval(timer);
    };
  }, [t]);

  if (!d) return <p className={error ? "alert" : "muted"} role={error ? "alert" : undefined}>{error || t("loading")}</p>;
  const n = d.now;
  const size = (mb: number) => <bdi dir="ltr">{formatNumber(mb >= 1024 ? Math.round((mb / 1024) * 10) / 10 : mb, lang)} {mb >= 1024 ? "GB" : "MB"}</bdi>;
  return (
    <div className="stack">
      <section className="card">
        <dl className="monitor-facts" style={{ marginTop: 0 }} data-testid="machine">
          <Fact name={t("machine.memory")} used={n.memory_total_mb ? 1 - n.memory_free_mb! / n.memory_total_mb : null}>
            {n.memory_total_mb === null ? t("machine.unknown") : <>{size(n.memory_free_mb!)} {t("machine.of")} {size(n.memory_total_mb)}</>}
          </Fact>
          <Fact name={t("machine.disk")} used={1 - n.disk_free_mb / n.disk_total_mb}>{size(n.disk_free_mb)} {t("machine.of")} {size(n.disk_total_mb)}</Fact>
          <Fact name={t("machine.load")} used={n.load !== null && n.cpus ? n.load / n.cpus : null}>
            {n.load === null ? t("machine.unknown") : <>{formatNumber(n.load, lang)} {t("machine.of")} {formatNumber(n.cpus ?? 1, lang)}</>}
          </Fact>
          <Fact name={t("machine.scans")} used={d.scans.active / d.scans.max_concurrent}>
            {formatNumber(Math.min(d.scans.active, d.scans.max_concurrent), lang)} {t("machine.of")} {formatNumber(d.scans.max_concurrent, lang)}
            {d.scans.active > d.scans.max_concurrent && <> · {formatNumber(d.scans.active - d.scans.max_concurrent, lang)} {t("machine.waiting")}</>}
          </Fact>
        </dl>
      </section>
      <section className="card">
        <ul className="plain-list">
          <li>{t("machine.memoryNote")} {size(d.limits.memory_per_scan_mb)}</li>
          <li>{t("machine.diskNote")} {size(d.limits.min_disk_mb)}</li>
          <li>{d.limits.artifact_days ? <>{t("machine.keep")} {formatNumber(d.limits.artifact_days, lang)}</> : t("machine.keepAll")}</li>
        </ul>
      </section>
    </div>
  );
}

function Fact({ name, used, children }: { name: string; used: number | null; children: React.ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
      {used !== null && <div className="meter-track" aria-hidden="true"><span style={{ inlineSize: `${Math.round(Math.min(1, used) * 100)}%` }} /></div>}
    </div>
  );
}
