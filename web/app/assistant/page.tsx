"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "@/components/Icon";

type Message = {
  role: "user" | "assistant";
  text: string;
  confidence?: number;
  source?: string;
};

export default function AssistantPage() {
  const { t, lang } = usePrefs();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [runId, setRunId] = useState<string>("");
  const [runs, setRuns] = useState<{ id: string; target: string }[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.runs().then((r) => {
      const completed = (r?.runs ?? []).filter((x: { status: string }) => x.status === "completed");
      setRuns(completed.map((x: { id: string; target_url?: string; target?: string }) => ({ id: x.id, target: x.target_url || x.target || x.id })));
    }).catch(() => {});
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const send = useCallback(async () => {
    const q = input.trim();
    if (!q || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setLoading(true);
    try {
      const history = messages
        .filter((m) => m.role === "user")
        .slice(-5)
        .map((m) => ({ question: m.text }));
      const body: { question: string; lang: string; history: { question: string }[]; run_id?: string } = { question: q, lang, history };
      if (runId) body.run_id = runId;
      const res = await api.assistantChatStandalone(body);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: res?.answer ?? "…", confidence: res?.confidence, source: res?.source },
      ]);
    } catch {
      setMessages((prev) => [...prev, { role: "assistant", text: "Something went wrong. Try again." }]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, messages, lang, runId]);

  return (
    <main className="page-narrow" style={{ maxWidth: 720 }}>
      <header className="page-header">
        <h1>
          <Icon name="owl" size={24} /> {t("chatbot")}
        </h1>
        <p className="lead">{t("chatbotLead")}</p>
      </header>

      {runs.length > 0 && (
        <div style={{ marginBottom: "1rem" }}>
          <label style={{ fontSize: "0.85rem", opacity: 0.7, marginInlineEnd: "0.5rem" }}>
            Context from scan:
          </label>
          <select
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
            style={{
              padding: "0.3rem 0.5rem",
              borderRadius: 6,
              border: "1px solid var(--border)",
              background: "var(--bg-raised)",
              color: "inherit",
              fontSize: "0.85rem",
            }}
          >
            <option value="">{lang === "ar" ? "بدون سياق فحص" : "No scan context"}</option>
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {r.target.length > 40 ? r.target.slice(0, 40) + "…" : r.target}
              </option>
            ))}
          </select>
        </div>
      )}

      <div
        className="card"
        style={{
          minHeight: 300,
          maxHeight: 500,
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: "0.75rem",
          padding: "1rem",
        }}
      >
        {messages.length === 0 && (
          <p style={{ opacity: 0.5, textAlign: "center", marginBlock: "auto" }}>{t("noChatHistory")}</p>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            style={{
              alignSelf: m.role === "user" ? "flex-end" : "flex-start",
              background: m.role === "user" ? "var(--accent)" : "var(--bg-raised)",
              color: m.role === "user" ? "#fff" : "inherit",
              padding: "0.5rem 0.75rem",
              borderRadius: 12,
              maxWidth: "80%",
              whiteSpace: "pre-wrap",
              fontSize: "0.9rem",
              lineHeight: 1.5,
            }}
          >
            {m.text}
            {m.role === "assistant" && m.confidence !== undefined && (
              <span
                style={{ display: "block", fontSize: "0.75rem", opacity: 0.5, marginTop: 4 }}
              >
                {m.source} · {Math.round(m.confidence * 100)}%
              </span>
            )}
          </div>
        ))}
        {loading && (
          <div style={{ alignSelf: "flex-start", opacity: 0.5, fontSize: "0.9rem" }}>
            <Icon name="refresh" size={14} /> {lang === "ar" ? "جارٍ التفكير…" : "Thinking…"}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
        style={{ display: "flex", gap: "0.5rem", marginTop: "0.75rem" }}
      >
        <input
          type="text"
          className="input"
          placeholder={t("askQuestion")}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={loading}
          style={{ flex: 1, padding: "0.5rem 0.75rem", borderRadius: 8 }}
        />
        <button type="submit" className="btn btn-primary" disabled={loading || !input.trim()}>
          {t("send")}
        </button>
      </form>
    </main>
  );
}
