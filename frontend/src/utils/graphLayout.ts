import type { GraphEdge, GraphNode } from "../types";

export interface Positioned { key: string; x: number; y: number; layer: number; row: number }

function layering(nodes: GraphNode[], edges: GraphEdge[]) {
  const live = edges.filter((e) => !e.removed_by_replan);
  const preds: Record<string, string[]> = {};
  nodes.forEach((n) => (preds[n.key] = []));
  live.forEach((e) => preds[e.target]?.push(e.source));
  const layer: Record<string, number> = {};
  const visiting = new Set<string>();
  const depth = (k: string): number => {
    if (layer[k] !== undefined) return layer[k];
    if (visiting.has(k)) return 0; // defensive: backend rejects cycles
    visiting.add(k);
    const d = preds[k].length ? Math.max(...preds[k].map(depth)) + 1 : 0;
    visiting.delete(k);
    return (layer[k] = d);
  };
  nodes.forEach((n) => depth(n.key));
  const order = Object.fromEntries(nodes.map((n, i) => [n.key, i]));
  const byLayer: string[][] = [];
  nodes.forEach((n) => (byLayer[layer[n.key]] ??= []).push(n.key));
  const pos: Record<string, number> = {};
  byLayer.forEach((keys) => {
    keys.sort((a, b) => {
      const ba = preds[a].length ? preds[a].reduce((s, p) => s + (pos[p] ?? 0), 0) / preds[a].length : order[a];
      const bb = preds[b].length ? preds[b].reduce((s, p) => s + (pos[p] ?? 0), 0) / preds[b].length : order[b];
      return ba - bb || order[a] - order[b];
    });
    keys.forEach((k, i) => (pos[k] = i));
  });
  return byLayer.map((k) => k ?? []);
}

/**
 * Layered DAG layout (longest-path layering, barycentre ordering) that wraps layers into rows,
 * choosing the row width that gives the largest readable zoom for the target aspect ratio.
 * Purely presentational: it positions exactly the nodes/edges returned by the backend.
 */
export function layoutDag(nodes: GraphNode[], edges: GraphEdge[], opts: { dx: number; dy: number; nodeW?: number; aspect?: number; rowGap?: number } = { dx: 270, dy: 120 }): Record<string, Positioned> {
  const layers = layering(nodes, edges);
  const L = layers.length;
  const nodeW = opts.nodeW ?? opts.dx * 0.82;
  const rowGap = opts.rowGap ?? opts.dy * 0.7;
  const aspect = opts.aspect ?? 2.2;
  const measure = (wrap: number) => {
    const rows = Math.ceil(L / wrap);
    let h = 0;
    for (let r = 0; r < rows; r++) h += Math.max(...layers.slice(r * wrap, r * wrap + wrap).map((l) => l.length)) * opts.dy + (r ? rowGap : 0);
    const w = (Math.min(wrap, L) - 1) * opts.dx + nodeW;
    return Math.min(aspect / w, 1 / h);
  };
  let best = L;
  for (let w = Math.max(2, Math.ceil(L / 4)); w <= L; w++) if (measure(w) > measure(best) * 1.04) best = w;
  const out: Record<string, Positioned> = {};
  let top = 0;
  for (let r = 0; r * best < L; r++) {
    const slice = layers.slice(r * best, r * best + best);
    const rowH = Math.max(...slice.map((l) => l.length)) * opts.dy;
    slice.forEach((keys, c) => {
      const off = top + (rowH - keys.length * opts.dy) / 2;
      keys.forEach((k, i) => (out[k] = { key: k, layer: r * best + c, row: r, x: c * opts.dx, y: off + i * opts.dy }));
    });
    top += rowH + rowGap;
  }
  return out;
}
