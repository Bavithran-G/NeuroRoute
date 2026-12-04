import type { ExecEvent, ExecutionRecord, Interpretation, Json, RequestRecord, Strategy } from "../types";

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: Json) {
    super(message);
  }
}

export function getAuthToken(): string | null {
  try {
    const raw = localStorage.getItem("nr.token");
    return raw ? (JSON.parse(raw) as string) : null;
  } catch {
    return null;
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAuthToken();
  const headers = new Headers(init?.headers ?? {});
  if (token && !headers.has("authorization")) {
    headers.set("authorization", `Bearer ${token}`);
  }
  const res = await fetch(`/api${path}`, {
    ...init,
    credentials: "include",
    headers,
  });
  const text = await res.text();
  const body = text ? JSON.parse(text) : null;
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) {
      try {
        localStorage.removeItem("nr.user");
        localStorage.removeItem("nr.token");
      } catch {
        /* ignore */
      }
      window.dispatchEvent(new CustomEvent("nr:unauthorized"));
    }
    const err = body?.error ?? {};
    const msg = err.message || `Request failed (${res.status})`;
    const extra = err.blocking_issues?.join(" ") || err.problems?.map((p: any) => (typeof p === "string" ? p : p.msg)).join("; ");
    throw new ApiError(res.status, extra ? `${msg}: ${extra}` : msg, err);
  }
  return body as T;
}

const json = (method: string, data?: unknown): RequestInit => ({
  method,
  headers: { "content-type": "application/json" },
  body: data === undefined ? undefined : JSON.stringify(data),
});

const qs = (params: Record<string, string | undefined>) => {
  const p = Object.entries(params).filter(([, v]) => v);
  return p.length ? "?" + new URLSearchParams(p as [string, string][]).toString() : "";
};

export interface AuthResponse {
  user: { id: number; name: string; email: string; is_demo?: boolean };
  token: string;
}

export const api = {
  auth: {
    register: (name: string, email: string, password: string) =>
      call<AuthResponse>("/auth/register", json("POST", { name, email, password })),
    login: (email: string, password: string) =>
      call<AuthResponse>("/auth/login", json("POST", { email, password })),
    demo: () => call<AuthResponse>("/auth/demo", { method: "POST" }),
    logout: () => call<{ ok: boolean }>("/auth/logout", { method: "POST" }),
    me: () => call<{ user: AuthResponse["user"] }>("/auth/me"),
  },
  health: () => call<{ status: string }>("/health"),
  samples: () => call<{ name: string; kind: string; size_bytes: number; label: string }[]>("/samples"),
  createRequest: (form: FormData) => call<RequestRecord>("/requests", { method: "POST", body: form }),
  listRequests: () => call<RequestRecord[]>("/requests"),
  getRequest: (id: number) => call<RequestRecord>(`/requests/${id}`),
  understand: (id: number) => call<{ request_id: number; status: string; interpretation: Interpretation }>(`/requests/${id}/understand`, { method: "POST" }),
  generate: (id: number) => call<{ strategies: Strategy[]; notes: string[]; recommendation: string; recommended_id: number | null }>(`/requests/${id}/strategies/generate`, { method: "POST" }),
  listStrategies: (id: number) => call<{ strategies: Strategy[]; notes: string[]; recommendation: string | null; recommended_id: number | null }>(`/requests/${id}/strategies`),
  getStrategy: (id: number) => call<Strategy>(`/strategies/${id}`),
  compare: (ids: number[]) => call<{ recommended_id: number | null; recommendation: string; table: Json[]; node_differences: Record<string, string[]>; shared_operations: string[]; violations: Record<string, string[]> }>("/strategies/compare", json("POST", { strategy_ids: ids })),
  approve: (id: number) => call<{ strategy_id: number; approved_at: string; checks: string[]; warnings: string[] }>(`/strategies/${id}/approve`, { method: "POST" }),
  reviseStrategy: (id: number, body: { proposed_solution_markdown?: string; objective?: string }) =>
    call<Strategy>(`/strategies/${id}/revise`, json("POST", body)),
  execute: (strategy_id: number, test_faults: Json = {}) => call<ExecutionRecord>("/executions", json("POST", { strategy_id, test_faults })),
  listExecutions: (status?: string) => call<ExecutionRecord[]>(`/executions${qs({ status })}`),
  getExecution: (id: number) => call<ExecutionRecord>(`/executions/${id}`),
  events: (id: number, after = 0) => call<ExecEvent[]>(`/executions/${id}/events?after=${after}`),
  control: (id: number, action: "cancel" | "pause" | "resume") => call<Json>(`/executions/${id}/${action}`, { method: "POST" }),
  result: (id: number) => call<{ status: string; confidence_state: string | null; result: Json | null; error_message: string | null; explain: Json }>(`/executions/${id}/result`),
  trace: (id: number) => call<{ redacted: boolean; nodes: Json[] }>(`/executions/${id}/trace`),
  nodeOutput: (id: number, key: string) => call<{ key: string; output: Json }>(`/executions/${id}/nodes/${encodeURIComponent(key)}/output`),
  capabilities: () => call<Json[]>("/capabilities"),
  providers: () => call<Json[]>("/providers"),
  providerHealth: () => call<Json>("/providers/health"),
  testProvider: (provider: string) => call<Json>(`/providers/${encodeURIComponent(provider)}/test`, { method: "POST" }),
  settings: () => call<Json>("/settings"),
  clearHistory: () => call<Json>("/requests", { method: "DELETE" }),
  analytics: {
    overview: (f: Record<string, string | undefined> = {}) => call<Json>(`/analytics/overview${qs(f)}`),
    telemetry: (f: Record<string, string | undefined> = {}) => call<Json[]>(`/analytics/telemetry${qs(f)}`),
    models: (f: Record<string, string | undefined> = {}) => call<Json[]>(`/analytics/models${qs(f)}`),
    strategies: (f: Record<string, string | undefined> = {}) => call<Json>(`/analytics/strategies${qs(f)}`),
  },
  streamUrl: (id: number, after = 0) => {
    const tok = getAuthToken();
    return `/api/executions/${id}/stream?after=${after}${tok ? `&token=${encodeURIComponent(tok)}` : ""}`;
  },
  downloadUrl: (id: number, fmt: "md" | "json") => {
    const tok = getAuthToken();
    return `/api/executions/${id}/result/download?fmt=${fmt}${tok ? `&token=${encodeURIComponent(tok)}` : ""}`;
  },
};
