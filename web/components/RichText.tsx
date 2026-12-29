"use client";

import { Fragment, useEffect, useState, type ReactNode } from "react";
import { api, type CodeSnippet } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "@/app/ui";
import { Icon } from "./Icon";

/** Code is always left to right, also on the Arabic pages. `dir`: for a text in sentences. */
export function CodeBlock({ code, label, dir = "ltr" }: { code: string; label?: string; dir?: "ltr" | "rtl" }) {
  const { t } = usePrefs();
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* clipboard refused: the code can still be selected */
    }
  }
  return (
    <figure className="code-block" dir={dir}>
      <figcaption>
        <span>{label}</span>
        <button type="button" className="code-copy" onClick={copy}>
          <Icon name={copied ? "check" : "copy"} size={14} /> <span aria-live="polite">{t(copied ? "code.copied" : "code.copy")}</span>
        </button>
      </figcaption>
      <pre tabIndex={0}><code>{code}</code></pre>
    </figure>
  );
}

/** Fix code from the reviewed catalogue, never from a model. */
export function Solutions({ items, open = false }: { items?: CodeSnippet[]; open?: boolean }) {
  const { t, lang } = usePrefs();
  if (!items?.length) return null;
  return (
    <details className="solutions" open={open} data-testid="solution">
      <summary>{t("code.title")} ({formatNumber(items.length, lang)})</summary>
      <p className="help">{t("code.note")}</p>
      {items.map((s, i) => <CodeBlock key={i} code={s.code} label={s.technology} />)}
    </details>
  );
}

/** A prompt that repairs one finding or several. It is loaded when it is opened. */
export function FixPrompt({ runId, finding, engine }: { runId: string; finding?: string; engine?: string }) {
  const { t, lang } = usePrefs();
  const of = `${lang}|${finding ?? ""}|${engine ?? ""}`;
  const [open, setOpen] = useState(false);
  const [got, setGot] = useState<{ of: string; prompt: string; count: number; left_out: number } | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!open || got?.of === of) return;
    let live = true;
    setFailed(false);
    api.fixPrompt(runId, lang, finding ? { finding } : { engine: engine ?? "all" })
      .then((r) => live && setGot({ of, ...r }))
      .catch(() => live && setFailed(true));
    return () => { live = false; };
  }, [open, of, got, runId, lang, finding, engine]);
  const now = got?.of === of ? got : null;
  return (
    <details className="solutions fix-prompt" data-testid={finding ? "fix-prompt" : "fix-prompt-all"} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t(finding ? "prompt.title" : "prompt.all")}</summary>
      <p className="help">{t("prompt.note")}</p>
      {now && now.left_out > 0 && <p className="help">{fill(t("prompt.some"), { n: formatNumber(now.count, lang), rest: formatNumber(now.left_out, lang) })}</p>}
      {failed && <p role="alert">{t("prompt.failed")}</p>}
      {now ? <CodeBlock code={now.prompt} label={t("prompt.title")} dir={lang === "ar" ? "rtl" : "ltr"} /> : !failed && <p className="help" role="status">{t("prompt.loading")}</p>}
    </details>
  );
}

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g).map((p, i) =>
    p.startsWith("**") && p.length > 4 ? <strong key={i}>{p.slice(2, -2)}</strong>
      : p.startsWith("`") && p.length > 2 ? <code key={i} dir="ltr">{p.slice(1, -1)}</code>
        : <Fragment key={i}>{p}</Fragment>);
}

/** Arabic text stays right-to-left even when it starts with an English word such as a header name. */
const direction = (text: string) => (/[\u0600-\u06FF]/.test(text) ? "rtl" : "ltr");
const ITEM = /^\s*(?:[-*•]|\d+[.)])\s+/;

/** A small, safe subset of Markdown. Model output becomes React text only: no HTML, links or images. */
export function RichText({ text }: { text: string }) {
  return (
    <div className="rich">
      {text.split("```").map((part, i) => {
        if (i % 2) {
          const nl = part.indexOf("\n");
          return <CodeBlock key={i} label={nl > 0 ? part.slice(0, nl).trim() : ""} code={part.slice(nl + 1).trimEnd()} />;
        }
        return part.split(/\n{2,}/).filter((b) => b.trim()).map((block, j) => {
          const lines = block.trim().split("\n");
          if (lines.every((l) => ITEM.test(l))) {
            const List = /^\s*\d/.test(lines[0]) ? "ol" : "ul";
            return (
              <List key={`${i}.${j}`} start={List === "ol" ? parseInt(lines[0], 10) : undefined}>
                {lines.map((l, k) => <li key={k} dir={direction(l)}>{inline(l.replace(ITEM, ""))}</li>)}
              </List>
            );
          }
          return (
            <p key={`${i}.${j}`} dir={direction(lines.join(" "))}>
              {lines.map((l, k) => <Fragment key={k}>{k > 0 && <br />}{inline(l.replace(/^#{1,4}\s+/, ""))}</Fragment>)}
            </p>
          );
        });
      })}
    </div>
  );
}
