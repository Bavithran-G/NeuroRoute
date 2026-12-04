import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { AppRoutes } from "../App";
import FlowGraph from "../components/graph/FlowGraph";
import Analytics from "../pages/Analytics";
import ExecutionResults from "../pages/ExecutionResults";
import NewRequest from "../pages/NewRequest";
import StrategyInspector from "../pages/StrategyInspector";
import StrategyWorkspace from "../pages/StrategyWorkspace";
import { useUI } from "../stores/ui";
import { layoutDag } from "../utils/graphLayout";
import { mockFetch, node, strategy } from "./fixtures";

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>;
}

afterEach(() => vi.unstubAllGlobals());

describe("graph layout", () => {
  it("positions every backend node and keeps dependencies left-to-right / top-to-bottom", () => {
    const nodes = ["a", "b", "c", "d", "e"].map((k) => node(k)) as any;
    const edges = [["a", "b"], ["a", "c"], ["b", "d"], ["c", "d"], ["d", "e"]].map(([s, t], i) => ({ id: i, source: s, target: t, dependency_type: "data", condition: null }));
    const pos = layoutDag(nodes, edges, { dx: 100, dy: 50 });
    expect(Object.keys(pos).sort()).toEqual(["a", "b", "c", "d", "e"]);
    for (const e of edges) expect(pos[e.source].layer).toBeLessThan(pos[e.target].layer);
    expect(pos.b.layer).toBe(pos.c.layer);
  });
});

describe("FlowGraph", () => {
  it("renders the nodes it is given", async () => {
    const s = strategy(1, "S", "balanced");
    render(<FlowGraph nodes={s.graph.nodes} edges={s.graph.edges} height={300} />);
    await waitFor(() => expect(screen.getByText("Node b")).toBeInTheDocument());
    expect(screen.getAllByText("tfidf-cosine").length).toBe(3);
  });
});

describe("NewRequest", () => {
  it("submits the request, triggers understanding and navigates", async () => {
    const calls = mockFetch({ "/api/requests/7/understand": { request_id: 7, status: "understood", interpretation: {} }, "/api/requests": { id: 7 } });
    render(<MemoryRouter initialEntries={["/new"]}><Routes><Route path="/new" element={<NewRequest />} /><Route path="*" element={<Where />} /></Routes></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Request"), { target: { value: "Analyze this paper and list limitations" } });
    fireEvent.change(screen.getByLabelText("Quality requirement"), { target: { value: "high" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit request/ }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/requests/7"));
    const post = calls.find((c) => c.url === "/api/requests")!;
    const fd = post.init!.body as FormData;
    expect(fd.get("request_text")).toBe("Analyze this paper and list limitations");
    expect(JSON.parse(fd.get("preferences") as string).quality).toBe("high");
    expect(calls.some((c) => c.url === "/api/requests/7/understand")).toBe(true);
  });

  it("validates empty input without calling the API", () => {
    const calls = mockFetch({});
    render(<MemoryRouter><NewRequest /></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: /Submit request/ }));
    expect(screen.getByText(/Describe the computational task/)).toBeInTheDocument();
    expect(calls.length).toBe(0);
  });
});

describe("StrategyWorkspace", () => {
  it("shows generated alternatives, the recommendation and the comparison table; selection navigates to the inspector", async () => {
    const strategies = [strategy(11, "Balanced Analysis", "balanced"), strategy(12, "High-Accuracy Analysis", "high_accuracy", true)];
    mockFetch({
      "/api/requests/1/strategies": { strategies, recommended_id: 12, recommendation: "High-Accuracy is best because…", notes: ["a note"] },
      "/api/requests/1": { id: 1, original_request: "x", status: "strategies_ready", created_at: "", attachments: [], preferences: {}, output_requirements: null },
      "/api/strategies/compare": { recommended_id: 12, recommendation: "r", table: [{ metric: "Stages", "11": 3, "12": 3 }], node_differences: { "11": [], "12": [] }, shared_operations: [], violations: {} },
    });
    render(<MemoryRouter initialEntries={["/requests/1/strategies"]}><Routes><Route path="/requests/:id/strategies" element={<StrategyWorkspace />} /><Route path="*" element={<Where />} /></Routes></MemoryRouter>);
    await waitFor(() => expect(screen.getAllByTestId("strategy-card")).toHaveLength(2));
    expect(screen.getByText(/High-Accuracy is best because/)).toBeInTheDocument();
    expect(screen.getByText("Recommended")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("comparison-table")).toBeInTheDocument());
    fireEvent.click(screen.getAllByRole("button", { name: /Inspect/ })[0]);
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/strategies/11"));
  });
});

describe("ExecutionResults", () => {
  it("renders the final result, validation and the trace tab", async () => {
    mockFetch({
      "/api/executions/5/result": { status: "completed", confidence_state: "Verified", error_message: null, result: { markdown: "# Report\n\n## Main Contributions\n1. A claim", json: { a: 1 }, charts: [] },
        explain: { why_strategy: "because", why_models: [], why_operations: [], why_failures: [], why_replanning: [], limitations: ["No language model was used"], validation: [] } },
      "/api/executions/5/trace": { redacted: false, nodes: [{ ...node("b"), status: "completed", attempts: 1, duration_ms: 3.2, telemetry: [{ attempt: 1, success: true, duration_ms: 3.2, input_tokens: 10, output_tokens: 0, token_source: "local_count", cost_basis: "local" }], validation: null, processing_mode: "deterministic", input_summary: "in", output_summary: "out" }] },
      "/api/executions/5": { id: 5, request_id: 1, strategy_id: 2, strategy_name: "Balanced Analysis", strategy_type: "balanced", status: "completed", control: "run", test_faults: {}, total_duration_ms: 50,
        confidence_state: "Verified", request_text: "req", created_at: "", nodes: [{ ...node("b"), status: "completed", attempts: 1 }], edges: [], replans: [],
        validations: [{ node: "validate_evidence", type: "evidence_support", result: "passed", score: 1, explanation: "14/14 claims supported" }],
        telemetry: { tokens_in: 10, tokens_out: 0, llm_tokens: 0, actual_cost: 0, estimated_cost: 0, estimated_latency_ms: 40, node_calls: 1, failed_calls: 0 } },
    });
    render(<MemoryRouter initialEntries={["/executions/5/results"]}><Routes><Route path="/executions/:id/results" element={<ExecutionResults />} /></Routes></MemoryRouter>);
    await waitFor(() => expect(screen.getByText("Main Contributions")).toBeInTheDocument());
    expect(screen.getByText("14/14 claims supported")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Execution trace" }));
    await waitFor(() => expect(screen.getByTestId("trace-table")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("tab", { name: "Explainability" }));
    expect(screen.getByText("No language model was used")).toBeInTheDocument();
  });
});

describe("Analytics", () => {
  it("renders figures from the analytics API and re-queries with filters", async () => {
    const overview = { total_executions: 3, successful_executions: 2, completed_with_warnings: 1, failed_executions: 0, cancelled_executions: 0, success_rate: 1, avg_execution_ms: 120,
      total_tokens_processed: 9000, avg_tokens_per_execution: 3000, llm_tokens_provider_reported: 0, actual_cost_usd: 0, estimated_cost_usd: 0, replanning_events: 2,
      executions_with_replanning: 1, recent_replans: [], strategy_distribution: { balanced: 3 }, status_distribution: { completed: 2, completed_with_warnings: 1 }, model_usage: {} };
    const calls = mockFetch({ "/api/analytics/overview": overview, "/api/analytics/telemetry": [], "/api/analytics/models": [], "/api/analytics/strategies": { strategies: [], node_failures: [], node_retries: [] } });
    render(<MemoryRouter><Analytics /></MemoryRouter>);
    await waitFor(() => expect(screen.getAllByText("Success rate").length).toBeGreaterThan(0));
    expect(screen.getByText("100%")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "failed" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(calls.some((c) => c.url.includes("status=failed"))).toBe(true));
  });
});

describe("Landing & Auth Gate", () => {
  beforeEach(() => {
    localStorage.clear();
    useUI.setState({ user: null });
  });

  it("shows the landing page first and enters the platform after sign up", async () => {
    mockFetch({
      "/api/auth/register": { user: { id: 1, name: "Ada Lovelace", email: "ada@neuroroute.ai", is_demo: false }, token: "tok-1" },
      "/api/providers/health": { mode: "deterministic-demo", providers: {} },
      "/api/analytics/overview": { total_executions: 0, successful_executions: 0, completed_with_warnings: 0, failed_executions: 0, cancelled_executions: 0, success_rate: 0, avg_execution_ms: 0, total_tokens_processed: 0, avg_tokens_per_execution: 0, llm_tokens_provider_reported: 0, actual_cost_usd: 0, estimated_cost_usd: 0, replanning_events: 0, executions_with_replanning: 0, recent_replans: [], strategy_distribution: {}, status_distribution: {}, model_usage: {} },
      "/api/requests": [],
      "/api/executions": [],
    });
    render(<MemoryRouter initialEntries={["/"]}><AppRoutes /></MemoryRouter>);

    // Landing page shows product name, logo, tagline, and Sign In / Sign Up
    expect(screen.getByLabelText("NeuroRoute logo")).toBeInTheDocument();
    expect(screen.getByText(/Don't just route intelligence/i)).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sign In" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sign Up" })).toBeInTheDocument();

    // Switch to Sign Up and create an account
    fireEvent.click(screen.getByRole("tab", { name: "Sign Up" }));
    fireEvent.change(screen.getByLabelText("Full Name"), { target: { value: "Ada Lovelace" } });
    fireEvent.change(screen.getByLabelText("Email Address"), { target: { value: "ada@neuroroute.ai" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret123" } });
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));

    // Now inside the main platform layout
    await waitFor(() => expect(screen.getByText("Ada Lovelace")).toBeInTheDocument());
    expect(screen.getByText("ada@neuroroute.ai")).toBeInTheDocument();
  });
});

describe("Universal Result Rendering", () => {
  it("renders Universal Output Contract sections and mermaid diagrams in ExecutionResults", async () => {
    const md = [
      "# Solution",
      "## A. Input Understanding",
      "- **Domain:** `software_development`",
      "## E. Recommended Architecture",
      "```mermaid",
      "flowchart LR",
      '  A["Client"] --> B["API"]',
      "```",
      "## K. Actual NeuroRoute Execution Analytics",
      "| Metric | Measured Value |",
      "|---|---|",
      "| LLM API Calls | 0 |",
    ].join("\n");
    mockFetch({
      "/api/executions/9/result": {
        status: "completed",
        confidence_state: "Verified",
        error_message: null,
        result: { markdown: md, json: { a: 1 }, charts: [] },
        explain: { why_strategy: "ok", why_models: [], why_operations: [], why_failures: [], why_replanning: [], limitations: [], validation: [] },
      },
      "/api/executions/9/trace": { redacted: false, nodes: [] },
      "/api/executions/9": {
        id: 9, request_id: 1, strategy_id: 2, strategy_name: "Balanced", strategy_type: "balanced", status: "completed",
        control: "run", test_faults: {}, total_duration_ms: 42, confidence_state: "Verified", request_text: "Design API",
        created_at: "", nodes: [], edges: [], replans: [], validations: [],
        telemetry: { tokens_in: 0, tokens_out: 0, llm_tokens: 0, actual_cost: 0, estimated_cost: 0, estimated_latency_ms: 40, node_calls: 1, failed_calls: 0 },
      },
    });
    render(<MemoryRouter initialEntries={["/executions/9/results"]}><Routes><Route path="/executions/:id/results" element={<ExecutionResults />} /></Routes></MemoryRouter>);
    await waitFor(() => expect(screen.getByText("A. Input Understanding")).toBeInTheDocument());
    expect(screen.getByText("E. Recommended Architecture")).toBeInTheDocument();
    expect(screen.getByText("K. Actual NeuroRoute Execution Analytics")).toBeInTheDocument();
  });

  it("displays Phase 1 Proposal, Projected Resources, and Planning Consumption before Execute", async () => {
    const s = {
      ...strategy(15, "Balanced Solution", "balanced", true),
      proposal: {
        ready: true,
        domain: "audio_processing",
        solution_complexity: "high",
        input_understanding: { expected_output: "Structured Markdown report" },
        proposed_solution_markdown: "### Diarization Plan\nUse VAD + ECAPA-TDNN embeddings.",
        architecture_narrative: "Streaming audio pipeline",
        architecture_mermaid: 'flowchart LR\n  A["Audio"] --> B["Diarization"]',
        workflow_mermaid: 'flowchart TD\n  S1["Ingest"] --> S2["Run"]',
        execution_graph_mermaid: 'flowchart LR\n  N1["Input"] --> N2["Output"]',
        roadmap: [{ step: 1, name: "VAD", capability: "audio", rationale: "Segment speech" }],
        projected_resources: {
          applicable: true,
          assumptions: "10 concurrent streams",
          dev_effort: "24-55 engineering hours",
          dev_llm_tokens: "200k tokens",
          runtime_tokens: "0-1k/min",
          compute: "1x T4 GPU",
          latency: "0.2x RTF",
          concurrency: "10 streams",
          cost: { low: "$30/mo", expected: "$140/mo", high: "$700/mo" },
        },
        planning_consumption: {
          mode: "llm",
          provider: "gemini",
          model: "gemini-2.5-flash",
          api_calls: 1,
          input_tokens: 120,
          output_tokens: 450,
          total_tokens: 570,
          latency_ms: 820,
          cost_usd: null,
        },
      },
    };
    mockFetch({ "/api/strategies/15": s });
    render(<MemoryRouter initialEntries={["/strategies/15"]}><Routes><Route path="/strategies/:id" element={<StrategyInspector />} /></Routes></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Phase 1 Proposal & Resource Plan/i)).toBeInTheDocument());
    expect(screen.getByText(/Use VAD \+ ECAPA-TDNN embeddings/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Projected Resources" }));
    expect(screen.getByText("1x T4 GPU")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Planning Consumption" }));
    expect(screen.getByText("gemini / gemini-2.5-flash")).toBeInTheDocument();
    expect(screen.getByTestId("approve-execute")).not.toBeDisabled();
  });
});
