"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "./Icon";

type Item = { id: string; label: string; icon: string; kind: "go" | "action"; run: () => void };

/**
 * Ctrl/⌘ K command palette (ported from PR #14): a modal dialog with a combobox and a listbox (WAI-ARIA
 * combobox pattern).
 * Focus stays in the input; arrows move the active option; Enter runs it; Escape closes and restores focus.
 */
export function CommandPalette({ nav }: { nav: { href: string; key: string }[] }) {
  const { t, lang, isDark, set } = usePrefs();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const listId = useId();

  const show = useCallback(() => {
    opener.current = document.activeElement as HTMLElement | null;
    setQ("");
    setActive(0);
    setOpen(true);
  }, []);
  const hide = useCallback(() => {
    setOpen(false);
    requestAnimationFrame(() => opener.current?.focus?.());
  }, []);

  // Layout effect: the shortcut works from the first frame that shows its button.
  useLayoutEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (open) hide();
        else show();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, show, hide]);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  const items: Item[] = useMemo(
    () => [
      ...nav.map((n) => ({ id: `go-${n.key}`, label: t(n.key), icon: n.key, kind: "go" as const, run: () => router.push(n.href) })),
      { id: "act-theme", label: t("cmd.toggleTheme"), icon: "moon", kind: "action", run: () => set({ appearance: isDark ? "light" : "dark" }) },
      { id: "act-lang", label: t("cmd.toggleLang"), icon: "language", kind: "action", run: () => set({ lang: lang === "ar" ? "en" : "ar" }) },
      { id: "act-home", label: t("cmd.landing"), icon: "home", kind: "action", run: () => router.push("/welcome") },
    ],
    [nav, t, router, set, isDark, lang],
  );
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return needle ? items.filter((i) => i.label.toLowerCase().includes(needle)) : items;
  }, [items, q]);

  function choose(i: Item | undefined) {
    if (!i) return;
    setOpen(false);
    i.run();
  }

  return (
    <>
      <button type="button" className="cmd-trigger" onClick={show} data-testid="cmd-open" aria-haspopup="dialog">
        <Icon name="search" size={17} />
        <span className="cmd-trigger-text">{t("cmd.open")}</span>
        <kbd className="cmd-kbd" aria-hidden="true">
          Ctrl K
        </kbd>
        <span className="visually-hidden">{t("cmd.title")}</span>
      </button>
      {open && (
        <div className="cmd-backdrop" onMouseDown={(e) => e.target === e.currentTarget && hide()}>
          <div className="cmd" role="dialog" aria-modal="true" aria-label={t("cmd.title")} data-testid="cmd-dialog">
            <div className="cmd-field">
              <Icon name="search" size={18} />
              <input
                ref={input}
                role="combobox"
                aria-expanded="true"
                aria-controls={listId}
                aria-autocomplete="list"
                aria-activedescendant={shown[active] ? `${listId}-${shown[active].id}` : undefined}
                aria-label={t("cmd.placeholder")}
                placeholder={t("cmd.placeholder")}
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setActive(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setActive((a) => (shown.length ? (a + 1) % shown.length : 0));
                  } else if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setActive((a) => (shown.length ? (a - 1 + shown.length) % shown.length : 0));
                  } else if (e.key === "Enter") {
                    e.preventDefault();
                    choose(shown[active]);
                  } else if (e.key === "Escape") {
                    e.preventDefault();
                    hide();
                  } else if (e.key === "Tab") {
                    e.preventDefault(); // focus stays in the dialog
                  }
                }}
                data-testid="cmd-input"
              />
            </div>
            <ul id={listId} role="listbox" className="cmd-list" aria-label={t("cmd.title")}>
              {shown.map((i, n) => (
                <li
                  key={i.id}
                  id={`${listId}-${i.id}`}
                  role="option"
                  aria-selected={n === active}
                  className="cmd-option"
                  onMouseMove={() => setActive(n)}
                  onClick={() => choose(i)}
                  data-testid={`cmd-${i.id}`}
                >
                  <Icon name={i.icon} size={18} />
                  <span>{i.label}</span>
                  <span className="cmd-kind">{t(i.kind === "go" ? "cmd.go" : "cmd.action")}</span>
                </li>
              ))}
            </ul>
            {shown.length === 0 && <p className="cmd-empty" role="status">{t("cmd.empty")}</p>}
            <p className="cmd-hint">{t("cmd.hint")}</p>
          </div>
        </div>
      )}
    </>
  );
}
