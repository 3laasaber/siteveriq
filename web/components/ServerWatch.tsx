"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type Connector, type ServerKey } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber, formatTime } from "@/app/ui";

const TONE: Record<string, string> = { running: "ok", connected: "ok", verified: "ok", well: "ok", silent: "bad", problem: "bad", undoing: "bad", refused: "bad", unreachable: "bad", error: "bad" };

export function StateBadge({ kind, value }: { kind: "monitor" | "provider" | "policy" | "state"; value: string }) {
  const { t } = usePrefs();
  return <span className={`badge srv-${TONE[value] ?? "plain"}`} data-testid={`srv-${kind}`} data-value={value}>{t(`srv.${kind}.${value}`)}</span>;
}

/** The numbers behind one thing that is watched, in words. */
function Numbers({ k }: { k: ServerKey }) {
  const { t, lang } = usePrefs();
  const n = k.numbers;
  const num = (v: unknown) => formatNumber(Number(v), lang);
  if (n.covered) return <>{t("srv.num.covered")}</>;
  if ("was" in n) return <>{t("srv.num.was")} <bdi dir="ltr">{String(n.was)}</bdi>{k.state !== "well" && <>, {n.now ? <>{t("srv.num.nowIs")} <bdi dir="ltr">{String(n.now)}</bdi></> : t("srv.num.missing")}</>}</>;
  if (n.why) return <>{t({ "too few requests": "srv.num.few", "not configured": "srv.num.off", collecting: "srv.num.collecting" }[String(n.why)] ?? "srv.num.none")}</>;
  if (typeof n.percent === "number") return <>{fill(t("srv.num.percent"), { n: num(n.percent), of: num(n.requests) })}</>;
  if (typeof n.days === "number") return <>{fill(t("srv.num.days"), { n: num(n.days) })}</>;
  if (n.error) return <bdi dir="ltr">{String(n.error)}</bdi>;
  if (n.status) return <>{fill(t("srv.num.status"), { n: num(n.status) })}, {fill(t("srv.num.ms"), { n: num(n.ms) })}</>;
  return null;
}

export function keyName(key: string, t: (k: string) => string) {
  return key.startsWith("header:") ? <>{t("srv.key.header")} <bdi dir="ltr">{key.slice(7)}</bdi></> : t(`srv.key.${key}`);
}

export function Keys({ keys }: { keys: ServerKey[] }) {
  const { t } = usePrefs();
  if (!keys.length) return <p className="empty">{t("srv.nothingYet")}</p>;
  return (
    <ul className="srv-keys">
      {keys.map((k) => (
        <li key={k.key} data-testid="srv-key" data-key={k.key}>
          <span><strong>{keyName(k.key, t)}</strong> <span className="help"><Numbers k={k} /></span></span>
          <StateBadge kind="state" value={k.state} />
        </li>
      ))}
    </ul>
  );
}

/** On the monitoring page: the programs on the customer's own servers. */
export function ServerWatch({ canEdit }: { canEdit: boolean }) {
  const { t, lang } = usePrefs();
  const [all, setAll] = useState<Connector[] | null>(null);
  useEffect(() => {
    const load = () => api.connectors().then((d) => setAll(d.connectors), () => undefined);
    void load();
    const timer = window.setInterval(load, 15000);
    return () => window.clearInterval(timer);
  }, []);
  if (!all) return null;
  return (
    <section className="card" aria-labelledby="srv-h" data-testid="servers">
      <h2 id="srv-h">{t("srv.title")}</h2>
      <p className="help">{t("srv.lead")}</p>
      {all.length === 0 ? <p className="empty">{t("srv.none")}</p> : (
        <ul className="srv-list">
          {all.map((c) => (
            <li key={c.id} data-testid="server">
              <Link href={`/monitoring/server/${c.id}`}><bdi dir="ltr">{c.host}</bdi></Link>
              <StateBadge kind="monitor" value={c.monitor} />
              {c.monitor === "running" && c.keys.some((k) => k.state === "problem") && <StateBadge kind="state" value="problem" />}
              <span className="help">{c.seen_at ? fill(t("srv.seen"), { at: formatTime(c.seen_at, lang) }) : t("srv.never")}</span>
            </li>
          ))}
        </ul>
      )}
      {canEdit && <Link className="button secondary" href="/monitoring/server" data-testid="connect-server">{t("srv.connect")}</Link>}
    </section>
  );
}
