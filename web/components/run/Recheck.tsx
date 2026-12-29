"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Finding, type Recheck, type RunDetail } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "@/components/Icon";
import { formatTime } from "@/app/ui";

const POLL_MS = 1500;
const ERRORS = new Set(["domain_not_verified", "recheck_limit", "plan_expired"]);

/** The latest second look at each finding, followed while one is running. */
export function useRechecks(run: RunDetail) {
  const [looks, setLooks] = useState<Record<string, Recheck>>(run.rechecks ?? {});
  const busy = Object.values(looks).some((r) => r.verdict === null);
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => {
      api.rechecks(run.id).then((r) => setLooks(r.rechecks)).catch(() => {}); // the next turn asks again
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [busy, run.id]);
  const start = useCallback(async (fingerprint: string) => {
    const r = await api.recheck(run.id, fingerprint);
    setLooks((all) => ({ ...all, [fingerprint]: r }));
  }, [run.id]);
  return { looks, start };
}

/** Asks whether one problem is gone, and says what was seen. A problem that only a test can show needs a new scan. */
export function RecheckButton({ f, look, start }: { f: Finding; look?: Recheck; start: (fingerprint: string) => Promise<void> }) {
  const { t, lang } = usePrefs();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (f.can_recheck === undefined) return null; // the public demo has no server to ask
  if (!f.can_recheck) return <p className="help recheck" data-testid="recheck-scan">{t("recheck.needsScan")} <Link href="/runs/new">{t("recheck.scan")}</Link></p>;
  const busy = sending || look?.verdict === null;
  const ask = async () => {
    if (busy) return;
    setSending(true);
    setError(null);
    try {
      await start(f.fingerprint);
    } catch (e) {
      setError(e instanceof ApiError && e.code && ERRORS.has(e.code) ? `recheck.error.${e.code}` : "recheck.error");
    } finally {
      setSending(false);
    }
  };
  return (
    <div className="recheck" data-testid="recheck">
      <button type="button" className="button secondary small" onClick={ask} aria-disabled={busy}>
        <Icon name="search" size={16} /> {t(look ? "recheck.again" : "recheck.do")}
      </button>
      <div role="status">
        {busy ? <p className="help">{t("recheck.busy")}</p> : look?.verdict && (
          <p className={`recheck-${look.verdict}`} data-testid="recheck-verdict" data-verdict={look.verdict}>
            <b>{t(`recheck.${look.verdict}`)}</b> {t(`recheck.reason.${look.reason}`)} <span className="help">{formatTime(look.at, lang)}</span>
          </p>
        )}
      </div>
      {error && <p role="alert">{t(error)}</p>}
    </div>
  );
}
