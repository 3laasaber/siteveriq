"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { RichText, Solutions } from "@/components/RichText";
import { ApiError, api, type AssistantStatus, type CodeSnippet, type Finding, type Run } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatTime } from "../ui";

type Message = {
  role: "user" | "assistant";
  text: string;
  source?: string;
  model?: string | null;
  solution?: CodeSnippet[];
  interrupted?: boolean;
  error?: boolean;
};

export default function AssistantPage() {
  const { t, lang } = usePrefs();
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [runId, setRunId] = useState("");
  const [findings, setFindings] = useState<Finding[]>([]);
  const [focus, setFocus] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.assistantStatus().then(setStatus).catch(() => setStatus(null));
    const q = new URLSearchParams(window.location.search);
    api.runs().then(({ runs: all }) => {
      const done = all.filter((r) => r.status === "completed");
      setRuns(done);
      setRunId(done.find((r) => r.id === q.get("run"))?.id ?? done[0]?.id ?? "");
      setFocus(q.get("finding") ?? "");
    }).catch(() => setRuns([]));
    return () => abort.current?.abort();
  }, []);

  useEffect(() => {
    if (!runId) return;
    let live = true;
    api.run(runId).then((r) => live && setFindings(r.findings)).catch(() => live && setFindings([]));
    return () => {
      live = false;
    };
  }, [runId]);

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages]);

  const chosen = findings.find((f) => f.fingerprint === focus);
  const patch = (change: (m: Message) => Message) =>
    setMessages((all) => [...all.slice(0, -1), change(all[all.length - 1])]);

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const history = messages.filter((m) => m.text && !m.error).slice(-4).map((m) => ({ role: m.role, text: m.text.slice(0, 1000) }));
    setInput("");
    setBusy(true);
    setMessages((all) => [...all, { role: "user", text: q }, { role: "assistant", text: "" }]);
    const ctl = (abort.current = new AbortController());
    try {
      const body = { question: q, lang, run_id: runId || undefined, finding_fingerprint: chosen?.fingerprint, history };
      for await (const e of api.assistantStream(body, ctl.signal)) {
        if (e.type === "start") patch((m) => ({ ...m, source: e.source, model: e.model, solution: e.solution, text: "" }));
        else if (e.type === "text") patch((m) => ({ ...m, text: m.text + e.text }));
        else if (e.type === "done" && e.interrupted) patch((m) => ({ ...m, interrupted: true }));
      }
    } catch (err) {
      if (ctl.signal.aborted) patch((m) => ({ ...m, interrupted: true, text: m.text || "—" }));
      else patch((m) => ({ ...m, error: true, text: m.text || t(err instanceof ApiError && err.status === 429 ? "ai.tooMany" : "ai.failed") }));
    } finally {
      setBusy(false);
    }
  }

  const suggestions = chosen ? ["ai.q.explain", "ai.q.howfix", "ai.q.verify"] : ["ai.q.first", "ai.q.summary", "ai.q.changed"];
  const last = messages[messages.length - 1];

  return (
    <div className="assistant">
      <section className="card assistant-side" aria-label={t("ai.context")}>
        <p className="assistant-status" data-testid="assistant-status" data-ready={status?.ready ?? false}>
          <span className={`pill ${status?.ready ? "pill-ok" : "pill-off"}`}>{status?.ready ? status.model : t("ai.builtin")}</span>
          <span className="help">
            {status?.ready ? t(status.local ? "ai.localNote" : "ai.cloudNote") : t(`assist.reason.${status?.reason ?? "not_configured"}`)}
          </span>
        </p>
        <div className="field">
          <label htmlFor="ai-run">{t("ai.scan")}</label>
          <select id="ai-run" value={runId} disabled={busy || !runs?.length}
            onChange={(e) => { setRunId(e.target.value); setFocus(""); setFindings([]); }}>
            {!runs?.length && <option value="">{t("ai.noScan")}</option>}
            {runs?.map((r) => (
              <option key={r.id} value={r.id}>{r.target_url.replace(/^https?:\/\//, "").slice(0, 40)} · {formatTime(r.created_at, lang)}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ai-finding">{t("ai.problem")}</label>
          <select id="ai-finding" value={chosen ? focus : ""} disabled={busy || !findings.length} onChange={(e) => setFocus(e.target.value)}>
            <option value="">{t("ai.allProblems")}</option>
            {findings.map((f) => (
              <option key={f.fingerprint} value={f.fingerprint}>{t(`sev.${f.severity}`)} · {f.text?.[lang]?.title ?? f.title}</option>
            ))}
          </select>
        </div>
        {chosen && (
          <div className="assistant-focus">
            <SeverityBadge severity={chosen.severity} />
            <p><b>{chosen.text?.[lang]?.title ?? chosen.title}</b></p>
            {chosen.text?.[lang]?.fix && <p className="help">{chosen.text[lang].fix}</p>}
            <Solutions items={chosen.code} />
          </div>
        )}
        {runs?.length === 0 && <Link className="button" href="/runs/new">{t("startFirst")}</Link>}
      </section>

      <section className="card assistant-chat" aria-label={t("chatbot")}>
        <div className="chat-log" ref={log} data-testid="chat-log" tabIndex={0} role="region" aria-label={t("ai.conversation")}>
          {messages.length === 0 && (
            <div className="chat-empty">
              <Icon name="sparkle" size={28} />
              <p>{t("ai.empty")}</p>
            </div>
          )}
          {messages.map((m, i) => (
            <article key={i} className={`bubble ${m.role}`} data-testid={`msg-${m.role}`}>
              {m.role === "user" ? <p dir="auto">{m.text}</p> : (
                <>
                  {m.text ? <RichText text={m.text} /> : <p className="help">{t("ai.thinking")}</p>}
                  {m.interrupted && <p className="help">{t("ai.interrupted")}</p>}
                  <Solutions items={m.solution} open />
                  {m.source && (
                    <footer className="help" data-testid="msg-source" data-source={m.source}>
                      {m.source === "builtin" ? t("ai.fromBuiltin") : t("ai.fromModel").replace("{model}", m.model ?? "")}
                    </footer>
                  )}
                </>
              )}
            </article>
          ))}
        </div>
        {/* Screen readers hear the answer once it is complete, not word by word. */}
        <div className="visually-hidden" aria-live="polite">{!busy && last?.role === "assistant" ? last.text : ""}</div>
        <div className="chat-suggest">
          {suggestions.map((k) => (
            <button key={k} type="button" className="button secondary small" disabled={busy} onClick={() => ask(t(k))}>{t(k)}</button>
          ))}
        </div>
        <form className="chat-form" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
          <label className="visually-hidden" htmlFor="ai-q">{t("askQuestion")}</label>
          <input id="ai-q" value={input} maxLength={500} dir={input ? "auto" : undefined} placeholder={t("askQuestion")} autoComplete="off"
            onChange={(e) => setInput(e.target.value)} />
          {busy
            ? <button type="button" className="button secondary" onClick={() => abort.current?.abort()}>{t("ai.stop")}</button>
            : <button type="submit" className="button" disabled={!input.trim()}>{t("send")}</button>}
        </form>
        <p className="help">{t("ai.disclaimer")}</p>
      </section>
    </div>
  );
}
