"use client";

import { useEffect, useRef } from "react";
import { formatNumber } from "@/app/ui";
import { api, type Step } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "./Icon";

/**
 * Full-screen evidence viewer for a run's step screenshots. A modal dialog: focus moves to it and returns to the
 * opener on close; Escape closes; arrow keys move between steps (mirrored in right-to-left layouts).
 */
export function EvidenceViewer({
  runId,
  steps,
  index,
  onIndex,
  onClose,
}: {
  runId: string;
  steps: Step[];
  index: number;
  onIndex: (i: number) => void;
  onClose: () => void;
}) {
  const { t, lang } = usePrefs();
  const closeBtn = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const s = steps[index];

  useEffect(() => {
    opener.current = document.activeElement as HTMLElement | null;
    closeBtn.current?.focus();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prevOverflow;
      opener.current?.focus?.();
    };
  }, []);

  useEffect(() => {
    const rtl = document.documentElement.dir === "rtl";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        const forward = (e.key === "ArrowRight") !== rtl;
        const next = Math.min(steps.length - 1, Math.max(0, index + (forward ? 1 : -1)));
        if (next !== index) onIndex(next);
      } else if (e.key === "Tab" && dialog.current) {
        // Keep keyboard focus inside the dialog.
        const f = Array.from(dialog.current.querySelectorAll<HTMLElement>("button:not([disabled]), a[href]"));
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, steps.length, onClose, onIndex]);

  if (!s) return null;
  const counter = t("ev.counter").replace("{n}", formatNumber(s.idx, lang)).replace("{total}", formatNumber(steps.length, lang));

  return (
    <div className="ev-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="ev" role="dialog" aria-modal="true" aria-labelledby="ev-title" ref={dialog} data-testid="evidence-viewer">
        <header className="ev-head">
          <div>
            <h2 id="ev-title">{t("ev.title")}</h2>
            <p className="help" aria-live="polite" data-testid="ev-counter">
              {counter} · <code dir="ltr">{s.outcome.kind}</code>
            </p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} ref={closeBtn} aria-label={t("ev.close")} data-testid="ev-close">
            <Icon name="close" size={18} />
          </button>
        </header>
        <div className="ev-body">
          <button
            type="button"
            className="icon-button ev-nav ev-prev"
            onClick={() => onIndex(index - 1)}
            disabled={index === 0}
            aria-label={t("ev.prev")}
            data-testid="ev-prev"
          >
            <Icon name="chevron" size={20} />
          </button>
          <figure className="ev-figure">
            <div className="browser-frame">
              <div className="browser-bar" aria-hidden="true">
                <i />
                <i />
                <i />
                <span dir="ltr">{s.url}</span>
              </div>
              {s.screenshot ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={api.artifactUrl(runId, s.screenshot)}
                  alt={`${t("screenshot")} ${t("step")} ${s.idx}: ${s.outcome.title ?? s.url ?? ""}`}
                  data-testid="ev-image"
                />
              ) : (
                <div className="browser-empty" />
              )}
            </div>
            <figcaption>
              <dl className="kv">
                <dt>URL</dt>
                <dd className="mono" dir="ltr">
                  {s.url}
                </dd>
                <dt>HTTP</dt>
                <dd>{s.status_code ?? "—"}</dd>
                <dt>{t("tl.checks")}</dt>
                <dd>{formatNumber(s.outcome.passed_checks.length, lang)}</dd>
                <dt>{t("rationale")}</dt>
                <dd>{s.rationale}</dd>
              </dl>
            </figcaption>
          </figure>
          <button
            type="button"
            className="icon-button ev-nav ev-next"
            onClick={() => onIndex(index + 1)}
            disabled={index === steps.length - 1}
            aria-label={t("ev.next")}
            data-testid="ev-next"
          >
            <Icon name="chevron" size={20} />
          </button>
        </div>
        <p className="help ev-keys">{t("ev.keys")}</p>
      </div>
    </div>
  );
}
