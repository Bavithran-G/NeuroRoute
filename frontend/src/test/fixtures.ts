import type { Strategy } from "../types";

export const node = (key: string, extra: Record<string, unknown> = {}) => ({
  key, id: Math.floor(Math.random() * 1e6), node_type: "retrieval", name: `Node ${key}`, operator: "retrieve_evidence",
  component: { id: "local/tfidf-retriever", model_type: "deterministic", provider: "neuroroute-local", model_name: "tfidf-cosine", privacy: "local", availability: "available" },
  description: "d", config: {}, inputs: [], outputs: [], ...extra,
});

const metrics = (q: number, lat: number) => ({
  nodes: {}, stages: 3, edges: 2, parallel_width: 1,
  tokens: { processed_local_count: 1200, llm_input: 0, llm_output: 0, basis: "x" },
  latency_ms: { critical_path: lat, serial_sum: lat, basis: "default" },
  cost_usd: { value: 0, basis: "local", known: true },
  quality: { score: q, label: q > 80 ? "Very High" : "Moderate", basis: "h" },
  reliability: { score: 6, label: "Medium", basis: "r" }, validation_depth: "Standard", validators: ["validate_evidence"], complexity: "Low",
  privacy: { label: "All processing local", cloud_nodes: [] }, processing_modes: { llm_nodes: [], deterministic_nodes: [] }, constraint_violations: [],
});

export const strategy = (id: number, name: string, type: string, recommended = false): Strategy => ({
  id, request_id: 1, batch: 1, name, description: `${name} description`, strategy_type: type, objective: "o",
  metrics: metrics(recommended ? 92 : 60, recommended ? 300 : 150) as any, policy: {}, is_recommended: recommended, approved_at: null, created_at: "2026-12-03T00:00:00Z",
  graph: { nodes: [node("a", { node_type: "input" }), node("b"), node("c", { node_type: "final_output" })] as any, edges: [{ id: 1, source: "a", target: "b", dependency_type: "data", condition: null }, { id: 2, source: "b", target: "c", dependency_type: "data", condition: null }] },
});

export function mockFetch(routes: Record<string, unknown | ((init?: RequestInit) => unknown)>) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const key = Object.keys(routes).find((k) => url.startsWith(k) || url.split("?")[0] === k);
    if (!key) return new Response(JSON.stringify({ error: { message: `unmocked ${url}` } }), { status: 404 });
    const v = routes[key];
    const body = typeof v === "function" ? (v as (i?: RequestInit) => unknown)(init) : v;
    return new Response(JSON.stringify(body), { status: 200 });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}
