"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api, type AgentResult, type MapNode } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { pathOf } from "@/lib/live";
import { formatNumber } from "@/app/ui";
import { Icon } from "@/components/Icon";
import { NODE, edgePath, layoutMap, type Placed } from "./layout";

const stateOf = (n: MapNode) => (n.problems > 0 ? "problem" : n.tests > 0 ? "tested" : "seen");
const MIN = 0.25, MAX = 1.6;

/** The pages the agent reached, with their pictures. A list with the same content serves phones and screen readers. */
export function SiteMap({ map, runId }: { map: NonNullable<AgentResult["map"]>; runId: string }) {
  const { t, lang } = usePrefs();
  const [mode, setMode] = useState<"map" | "list">("map");
  const [chosen, setChosen] = useState<string | null>(null);
  useEffect(() => {
    if (matchMedia("(max-width: 760px)").matches) setMode("list");
  }, []);
  const node = map.nodes.find((n) => n.id === chosen) ?? null;
  const name = (n: MapNode) => n.title || pathOf(n.url);
  const links = (id: string, key: "from" | "to") => {
    const other = key === "from" ? "to" : "from";
    return map.edges.filter((e) => e[key] === id && e.from !== e.to).flatMap((e) => {
      const n = map.nodes.find((x) => x.id === e[other]);
      return n ? [{ n, label: e.label }] : [];
    });
  };
  return (
    <div className="sitemap" data-testid="site-map" data-mode={mode}>
      <div className="sitemap-head">
        <p className="help">{t("map.lead")}</p>
        <div className="switch" role="group" aria-label={t("map.title")}>
          <button type="button" aria-pressed={mode === "map"} onClick={() => setMode("map")}>{t("map.asMap")}</button>
          <button type="button" aria-pressed={mode === "list"} onClick={() => setMode("list")}>{t("map.asList")}</button>
        </div>
      </div>
      {mode === "map" ? (
        <div className="sitemap-body">
          <Graph map={map} runId={runId} chosen={chosen} onChoose={setChosen} name={name} />
          {node && (
            <aside className="map-detail" data-testid="map-detail" aria-live="polite">
              <h3 dir="auto">{name(node)}</h3>
              <p className="mono help" dir="ltr">{node.url}</p>
              <p className={`map-state map-${stateOf(node)}`}>{t(`map.state.${stateOf(node)}`)}</p>
              <dl className="kv">
                {(["visits", "tests", "problems"] as const).map((k) => (
                  <div key={k}><dt>{t(`map.${k}`)}</dt><dd>{formatNumber(node[k], lang)}</dd></div>
                ))}
              </dl>
              {(["to", "from"] as const).map((k) => {
                const list = links(node.id, k);
                return list.length > 0 && (
                  <div key={k}>
                    <h4>{t(k === "from" ? "map.linksTo" : "map.linksFrom")}</h4>
                    <ul className="map-links">
                      {list.map(({ n, label }, i) => (
                        <li key={i}><button type="button" onClick={() => setChosen(n.id)}><bdi>{name(n)}</bdi></button>{label && <span className="help" dir="auto"> {label}</span>}</li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </aside>
          )}
        </div>
      ) : (
        <div className="table-wrap">
          <table className="map-table">
            <thead><tr><th>{t("map.page")}</th><th>{t("map.visits")}</th><th>{t("map.tests")}</th><th>{t("map.problems")}</th></tr></thead>
            <tbody>
              {map.nodes.map((n) => (
                <tr key={n.id}>
                  <td><b dir="auto">{name(n)}</b><br /><span className="mono help" dir="ltr">{pathOf(n.url)}</span><br />
                    <span className={`map-state map-${stateOf(n)}`}>{t(`map.state.${stateOf(n)}`)}</span></td>
                  <td>{formatNumber(n.visits, lang)}</td><td>{formatNumber(n.tests, lang)}</td><td>{formatNumber(n.problems, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Graph({ map, runId, chosen, onChoose, name }: {
  map: NonNullable<AgentResult["map"]>; runId: string; chosen: string | null; onChoose: (id: string) => void; name: (n: MapNode) => string;
}) {
  const { t, lang } = usePrefs();
  const { placed, width, height } = useMemo(() => layoutMap(map.nodes, map.edges, lang === "ar"), [map, lang]);
  const at = useMemo(() => new Map(placed.map((p) => [p.id, p])), [placed]);
  const host = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const touched = useRef(false);

  const fit = () => {
    const el = host.current;
    if (!el) return;
    const k = Math.max(MIN, Math.min(1, (el.clientWidth - 48) / width, (el.clientHeight - 48) / height));
    setView({ k, x: (el.clientWidth - width * k) / 2, y: (el.clientHeight - height * k) / 2 });
  };
  useLayoutEffect(() => {
    touched.current = false;
    fit();
    const ro = new ResizeObserver(() => !touched.current && fit());
    ro.observe(host.current!);
    return () => ro.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [width, height]);

  const zoomBy = (f: number, cx?: number, cy?: number) => {
    touched.current = true;
    setView((v) => {
      const el = host.current!;
      const px = cx ?? el.clientWidth / 2, py = cy ?? el.clientHeight / 2;
      const k = Math.max(MIN, Math.min(MAX, v.k * f));
      return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k };
    });
  };
  /** Keep a page that received the keyboard focus inside the window. */
  const reveal = (p: Placed) => setView((v) => {
    const el = host.current!;
    const m = 20, l = v.x + p.x * v.k, tp = v.y + p.y * v.k, w = NODE.w * v.k, h = NODE.h * v.k;
    const dx = l < m ? m - l : l + w > el.clientWidth - m ? el.clientWidth - m - l - w : 0;
    const dy = tp < m ? m - tp : tp + h > el.clientHeight - m ? el.clientHeight - m - tp - h : 0;
    return dx || dy ? { ...v, x: v.x + dx, y: v.y + dy } : v;
  });

  // Ctrl/⌘ + wheel and trackpad pinch zoom; a plain wheel keeps scrolling the document.
  useEffect(() => {
    const el = host.current!;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomBy(Math.exp(-e.deltaY * 0.004), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const dragged = useRef(false);

  const key = (e: KeyboardEvent, p: Placed) => {
    const d = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[e.key];
    if (!d) return;
    e.preventDefault();
    // The nearest page in that direction, preferring those straight ahead.
    const next = placed.map((q) => ({ q, ahead: (q.x - p.x) * d[0] + (q.y - p.y) * d[1], side: Math.abs((q.x - p.x) * d[1]) + Math.abs((q.y - p.y) * d[0]) }))
      .filter((c) => c.ahead > 10).sort((a, b) => a.ahead + a.side * 2 - (b.ahead + b.side * 2))[0]?.q;
    if (next) host.current?.querySelector<HTMLElement>(`[data-node="${CSS.escape(next.id)}"]`)?.focus({ preventScroll: true });
  };
  const entry = chosen && at.has(chosen) ? chosen : placed[0]?.id;

  return (
    <div className="map-window">
      <div className="map-tools">
        <button type="button" className="bar-button" onClick={() => zoomBy(1.25)} title={t("map.zoomIn")}><Icon name="zoomIn" size={18} label={t("map.zoomIn")} /></button>
        <button type="button" className="bar-button" onClick={() => zoomBy(0.8)} title={t("map.zoomOut")}><Icon name="zoomOut" size={18} label={t("map.zoomOut")} /></button>
        <button type="button" className="bar-button wide" onClick={() => { touched.current = false; fit(); }}>{t("map.fit")}</button>
      </div>
      <div className="map-host" ref={host} dir="ltr" role="group" aria-label={t("map.view")}
        onPointerDown={(e) => {
          pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
          dragged.current = false;
        }}
        onPointerMove={(e) => {
          const p = pointers.current.get(e.pointerId);
          if (!p) return;
          const dx = e.clientX - p.x, dy = e.clientY - p.y;
          if (!dragged.current && Math.hypot(dx, dy) < 5) return;
          if (!dragged.current) {
            dragged.current = true;
            e.currentTarget.setPointerCapture(e.pointerId);
          }
          touched.current = true;
          const other = [...pointers.current].find(([id]) => id !== e.pointerId)?.[1];
          pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
          if (other) {
            const r = e.currentTarget.getBoundingClientRect();
            const f = Math.hypot(e.clientX - other.x, e.clientY - other.y) / Math.max(1, Math.hypot(p.x - other.x, p.y - other.y));
            zoomBy(f, (e.clientX + other.x) / 2 - r.left, (e.clientY + other.y) / 2 - r.top);
          } else setView((v) => ({ ...v, x: v.x + dx, y: v.y + dy }));
        }}
        onPointerUp={(e) => {
          pointers.current.delete(e.pointerId);
          setTimeout(() => (dragged.current = false)); // after the click that ends a drag
        }}
        onPointerCancel={(e) => pointers.current.delete(e.pointerId)}
        onPointerLeave={(e) => !dragged.current && pointers.current.delete(e.pointerId)}>
        <div className="map-canvas" style={{ width, height, transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})` }}>
          <svg width={width} height={height} aria-hidden="true">
            <defs>
              <marker id="map-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" /></marker>
              <marker id="map-arrow-on" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" /></marker>
            </defs>
            {[...map.edges].sort((a, b) => Number([a.from, a.to].includes(chosen ?? "")) - Number([b.from, b.to].includes(chosen ?? ""))).map((e, i) => {
              const a = at.get(e.from), b = at.get(e.to);
              if (!a || !b || a === b) return null;
              const on = chosen !== null && (e.from === chosen || e.to === chosen);
              return <path key={i} d={edgePath(a, b)} data-on={on || undefined} data-off={(chosen !== null && !on) || undefined} markerEnd={`url(#map-arrow${on ? "-on" : ""})`} />;
            })}
          </svg>
          {placed.map((p) => (
            <button key={p.id} type="button" className="map-node" data-node={p.id} data-state={stateOf(p)} aria-pressed={chosen === p.id}
              tabIndex={p.id === entry ? 0 : -1} style={{ left: p.x, top: p.y, width: NODE.w, height: NODE.h }}
              onClick={() => !dragged.current && onChoose(p.id)} onFocus={() => reveal(p)} onKeyDown={(e) => key(e, p)} data-testid="map-node">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {p.shot ? <img src={api.artifactUrl(runId, p.shot)} alt="" loading="lazy" draggable={false} /> : <span className="map-noshot">{t("map.noShot")}</span>}
              <span className="map-name" dir="auto">{name(p)}</span>
              <span className="map-state-line">
                <span className="visually-hidden">{t(`map.state.${stateOf(p)}`)}. </span>
                {p.problems > 0 ? <>{t("map.problems")}: {formatNumber(p.problems, lang)}</> : p.title ? <bdi className="path">{pathOf(p.url)}</bdi> : <span aria-hidden="true">{t(`map.state.${stateOf(p)}`)}</span>}
              </span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
