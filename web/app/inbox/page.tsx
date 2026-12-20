"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatTime } from "../ui";

type Msg = { subject: string; body: string; kind: string; created_at: number };

/** Plain text with this site's own links made clickable (nothing else is interpreted). */
function Linkified({ text }: { text: string }) {
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(/https?:\/\/[^\s]+/g)) {
    parts.push(text.slice(last, m.index));
    let href: string | null = null;
    try {
      const u = new URL(m[0]);
      // Mail links carry the configured public URL; open them on whatever address this preview is using.
      href = `${origin}${u.pathname}${u.search}`;
    } catch {
      href = null;
    }
    parts.push(
      href ? (
        <a key={m.index} href={href} dir="ltr" data-testid="inbox-link">
          {href}
        </a>
      ) : (
        m[0]
      ),
    );
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return <p className="inbox-body">{parts}</p>;
}

export default function InboxPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const [to, setTo] = useState("");
  const [msgs, setMsgs] = useState<Msg[] | null>(null);
  const [state, setState] = useState<"idle" | "off" | "error">("idle");

  async function load(addr: string) {
    if (!addr) return;
    try {
      setMsgs((await api.outbox(addr)).messages);
      setState("idle");
    } catch (e) {
      setState(e instanceof ApiError && e.status === 404 ? "off" : "error");
    }
  }

  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("to");
    const addr = fromUrl || me?.user.email || "";
    setTo(addr);
    load(addr);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me?.user.email]);

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    load(to.trim());
  }

  return (
    <div className="stack enter" aria-labelledby="inbox-h">
      <h1 id="inbox-h">{t("inbox.title")}</h1>
      <p className="notice">{t("inbox.note")}</p>
      <form className="card inline-form" onSubmit={submit}>
        <div className="field" style={{ flex: "1 1 240px", margin: 0 }}>
          <label htmlFor="inbox-to">{t("email")}</label>
          <input id="inbox-to" type="email" dir="ltr" value={to} onChange={(e) => setTo(e.target.value)} required
            data-testid="inbox-to" />
        </div>
        <button type="submit" className="button" style={{ alignSelf: "flex-end" }} data-testid="inbox-open">
          {t("inbox.open")}
        </button>
      </form>
      {state === "off" && <p className="alert" role="alert">{t("inbox.off")}</p>}
      {state === "error" && <p className="alert" role="alert">{t("apiDown")}</p>}
      {msgs && msgs.length === 0 && <p className="card muted">{t("inbox.empty")}</p>}
      {msgs && msgs.length > 0 && (
        <ul className="inbox-list">
          {msgs.map((m, i) => (
            <li key={i} className="card" data-testid="inbox-message" data-kind={m.kind}>
              <h2 className="small-title" dir="auto">{m.subject}</h2>
              <p className="help">{formatTime(m.created_at, lang)}</p>
              <Linkified text={m.body} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
