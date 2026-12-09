"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type Run } from "@/lib/api";
import { Icon } from "@/components/Icon";
import { usePrefs } from "@/lib/prefs";
import { StatusBadge, formatNumber, formatTime } from "../ui";

export default function RunsPage() {
  const { t, lang } = usePrefs();
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.runs().then((r) => setRuns(r.runs)).catch(() => setError(t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <>
      <div className="toolbar page-actions">
        <Link className="button" href="/runs/new">
          <Icon name="play" size={18} />
          {t("newRun")}
        </Link>
      </div>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {runs === null && !error && <p>{t("loading")}</p>}
      {runs && runs.length === 0 && <p className="empty">{t("noRuns")}</p>}
      {runs && runs.length > 0 && (
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">{t("target")}</th>
                <th scope="col">{t("status")}</th>
                <th scope="col">{t("steps")}</th>
                <th scope="col">{t("created")}</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link href={`/runs/${r.id}`} className="mono" dir="ltr">
                      {r.target_url}
                    </Link>
                  </td>
                  <td>
                    <StatusBadge status={r.status} />
                  </td>
                  <td>{formatNumber((r.usage.steps as number | undefined) ?? 0, lang)}</td>
                  <td>{formatTime(r.created_at, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
