import type { MapEdge, MapNode } from "@/lib/api";

export const NODE = { w: 176, h: 154, gapX: 92, gapY: 28, rows: 6 };
export type Placed = MapNode & { x: number; y: number; depth: number };

/**
 * Pages in columns by their distance from the first page. Within a column, a page sits near the pages that lead to it.
 * A long column is split, so a home page with many links stays readable. All columns share the same rows, which keeps
 * the lanes between them free for long links. The same input always gives the same picture.
 */
export function layoutMap(nodes: MapNode[], edges: MapEdge[], rtl: boolean): { placed: Placed[]; width: number; height: number } {
  if (!nodes.length) return { placed: [], width: 0, height: 0 };
  const known = new Set(nodes.map((n) => n.id));
  const out = new Map<string, string[]>();
  const into = new Map<string, string[]>();
  for (const e of edges) {
    if (e.from === e.to || !known.has(e.from) || !known.has(e.to)) continue;
    out.set(e.from, [...(out.get(e.from) ?? []), e.to]);
    into.set(e.to, [...(into.get(e.to) ?? []), e.from]);
  }
  const depth = new Map<string, number>([[nodes[0].id, 0]]);
  for (const queue = [nodes[0].id]; queue.length;) {
    const id = queue.shift()!;
    for (const to of out.get(id) ?? []) {
      if (depth.has(to)) continue;
      depth.set(to, depth.get(id)! + 1);
      queue.push(to);
    }
  }
  // A page nothing leads to (opened directly) stands with the pages one step away.
  for (const n of nodes) if (!depth.has(n.id)) depth.set(n.id, 1);

  const levels: string[][] = [];
  for (const n of nodes) (levels[depth.get(n.id)!] ??= []).push(n.id);
  const order = new Map<string, number>();
  levels.filter(Boolean).forEach((ids) => {
    const middle = (id: string) => {
      const from = (into.get(id) ?? []).map((f) => order.get(f)).filter((v): v is number => v !== undefined);
      return from.length ? from.reduce((a, b) => a + b, 0) / from.length : 0;
    };
    ids.map((id, i) => ({ id, i, m: middle(id) })).sort((a, b) => a.m - b.m || a.i - b.i).forEach(({ id }, i, all) => {
      ids[i] = id;
      order.set(id, i / all.length);
    });
  });

  const columns = levels.filter(Boolean).flatMap((ids) =>
    Array.from({ length: Math.ceil(ids.length / NODE.rows) }, (_, c) => ids.slice(c * NODE.rows, (c + 1) * NODE.rows)));
  const tall = Math.max(...columns.map((c) => c.length));
  const height = tall * (NODE.h + NODE.gapY) - NODE.gapY;
  const width = columns.length * (NODE.w + NODE.gapX) - NODE.gapX;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const placed = columns.flatMap((ids, c) => {
    const top = Math.floor((tall - ids.length) / 2) * (NODE.h + NODE.gapY);
    return ids.map((id, r) => {
      const x = c * (NODE.w + NODE.gapX);
      return { ...byId.get(id)!, depth: depth.get(id)!, x: rtl ? width - NODE.w - x : x, y: top + r * (NODE.h + NODE.gapY) };
    });
  });
  return { placed, width, height };
}

/**
 * A curve that leaves one card at its side and enters the other at its side, whichever way they lie. A link that passes
 * other columns runs in the lane beside its target: behind a card it would look like a link of that card.
 */
export function edgePath(a: Placed, b: Placed): string {
  const { w, h } = NODE;
  const ay = a.y + h / 2, by = b.y + h / 2;
  if (Math.abs(a.x - b.x) < 1) {
    const x = a.x + w, bulge = x + 46;
    return `M${x} ${ay} C${bulge} ${ay} ${bulge} ${by} ${x} ${by}`;
  }
  const right = b.x > a.x;
  const ax = right ? a.x + w : a.x, bx = right ? b.x : b.x + w;
  const span = Math.round(Math.abs(b.x - a.x) / (w + NODE.gapX));
  if (span > 1) {
    const lane = by > ay ? b.y - NODE.gapY / 2 : b.y + h + NODE.gapY / 2;
    const d = right ? 1 : -1, g = NODE.gapX * d, half = g / 2;
    const from = ax + g, to = bx - g;
    return `M${ax} ${ay} C${ax + half} ${ay} ${from - half} ${lane} ${from} ${lane} H${to} C${to + half} ${lane} ${bx - half} ${by} ${bx} ${by}`;
  }
  const k = Math.max(40, Math.abs(bx - ax) / 2) * (right ? 1 : -1);
  return `M${ax} ${ay} C${ax + k} ${ay} ${bx - k} ${by} ${bx} ${by}`;
}
