"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type RunSummary } from "@/lib/api";
import { Icon } from "@/components/Icon";
import { ScanRows } from "@/components/Scans";
import { usePrefs } from "@/lib/prefs";

export default function RunsPage() {
  const { t } = usePrefs();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    api.runs().then((r) => setRuns(r.runs)).catch(() => setFailed(true));
  }, []);
  if (failed) return <p className="alert" role="alert">{t("apiDown")}</p>;
  if (!runs) return <p>{t("loading")}</p>;
  return (
    <>
      <div className="toolbar">
        <Link className="button" href="/runs/new"><Icon name="play" size={18} />{t("newRun")}</Link>
      </div>
      {runs.length === 0 ? <p className="empty">{t("noRuns")}</p> : <ScanRows runs={runs} testId="scan-list" />}
    </>
  );
}
