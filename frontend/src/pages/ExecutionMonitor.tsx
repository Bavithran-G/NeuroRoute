import {
  Activity, AlertTriangle, CheckCircle2, CircleDot, Clock, Coins, Cpu, FileOutput, GitBranch, Pause, Play, RefreshCw, Rewind, ShieldAlert, ShieldCheck, Square, Workflow, XCircle,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import FlowGraph, { type NodeExtra } from "../components/graph/FlowGraph";
import NodeDetails from "../components/graph/NodeDetails";
import { Confidence, Empty, ErrorBox, ExecStatus, Notice, PageHeader, Panel, SkeletonPage, Stat } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useUI } from "../stores/ui";
import type { ExecEvent, ExecutionRecord, GraphEdge, GraphNode } from "../types";
import { ago, ms, num, usd } from "../utils/format";

const TERMINAL = ["completed", "completed_with_warnings", "failed", "cancelled"];

export function MonitorIndex() {
  const { lastExecutionId } = useUI();
  const ex = useAsync(() => api.listExecutions(), []);
  const running = (ex.data ?? []).find((e) => e.status === "running" || e.status === "paused");
  if (running) return <Navigate to={`/executions/${running.id}`} replace />;
  if (lastExecutionId && ex.data?.some((e) => e.id === lastExecutionId)) return <Navigate to={`/executions/${lastExecutionId}`} replace />;
  if (ex.loading) return <SkeletonPage />;
  return (
    <div>
      <PageHeader title="Execution Monitor" />
      <Panel>
        {ex.data?.length ? (
          <ul className="divide-y divide-ink-700">{ex.data.slice(0, 12).map((e) => (
            <li key={e.id}><Link to={`/executions/${e.id}`} className="flex items-center justify-between gap-3 py-2.5 hover:text-violet-soft">
              <span className="truncate">#{e.id} · {e.strategy_name}</span><span className="flex items-center gap-2"><ExecStatus status={e.status} /><span className="text-mute text-[12px]">{ago(e.created_at)}</span></span></Link></li>
          ))}</ul>
        ) : <Empty icon={Activity} title="No executions yet" action={<Link to="/new" className="btn-primary">Create a request</Link>}>Approve a strategy to start an execution.</Empty>}
      </Panel>
    </div>
  );
}

const EV_META: Record<string, { icon: typeof Activity; cls: string }> = {
  execution_created: { icon: CircleDot, cls: "text-mute" },
  execution_started: { icon: Play, cls: "text-violet-soft" },
  node_started: { icon: CircleDot, cls: "text-violet-soft" },
  node_completed: { icon: CheckCircle2, cls: "text-ok" },
  node_failed: { icon: XCircle, cls: "text-bad" },
  node_retrying: { icon: RefreshCw, cls: "text-warn" },
  node_skipped: { icon: GitBranch, cls: "text-mute-dim" },
  node_blocked: { icon: XCircle, cls: "text-bad/70" },
  branch_selected: { icon: GitBranch, cls: "text-info" },
  validation_result: { icon: ShieldCheck, cls: "text-ok" },
  validation_accepted_for_review: { icon: AlertTriangle, cls: "text-warn" },
  replan: { icon: Workflow, cls: "text-warn" },
  graph_modified: { icon: Workflow, cls: "text-warn" },
  execution_completed: { icon: FileOutput, cls: "text-ok" },
  execution_failed: { icon: XCircle, cls: "text-bad" },
  execution_cancelled: { icon: Square, cls: "text-mute" },
  execution_paused: { icon: Pause, cls: "text-warn" },
  execution_resumed: { icon: Play, cls: "text-violet-soft" },
  execution_cancel_requested: { icon: Square, cls: "text-warn" },
};

function describe(e: ExecEvent, names: Record<string, string>): string {
  const n = e.node ? names[e.node] ?? e.node : "";
  const d = e.data;
  switch (e.type) {
    case "node_started": return `${n} started${d.attempt > 1 ? ` (attempt ${d.attempt})` : ""}`;
    case "node_completed": return `${n} completed in ${ms(d.duration_ms)}${d.validation === "failed" ? " — validation failed" : ""}`;
    case "node_failed": return `${n} failed: ${d.error}`;
    case "node_retrying": return `${n} retrying (${d.attempt}/${d.max_retries + 1}): ${d.error}`;
    case "node_skipped": return `${n} skipped — ${d.reason}`;
    case "node_blocked": return `${n} blocked — ${d.reason}`;
    case "branch_selected": return `${n} selected branch “${d.branch}” (observed ${d.decision?.observed})`;
    case "validation_result": return `${n}: ${d.passed ? "passed" : "FAILED"} (${Number(d.score).toFixed(2)}) — ${d.explanation}`;
    case "validation_accepted_for_review": return `${n}: ${d.reason}`;
    case "replan": return `Replanning (${String(d.action).replace(/_/g, " ")}): ${d.reason}`;
    case "graph_modified": return `Execution graph modified — now ${d.nodes} nodes`;
    case "execution_started": return `Execution started (${d.nodes} nodes, ${d.edges} edges)${Object.keys(d.test_faults ?? {}).length ? ` · test faults: ${Object.keys(d.test_faults).join(", ")}` : ""}`;
    case "execution_completed": return `Execution ${d.status?.replace(/_/g, " ")} in ${ms(d.total_duration_ms)} · confidence: ${d.confidence?.state} (${d.confidence?.basis})`;
    case "execution_failed": return `Execution failed: ${d.error ?? ""}`;
    case "execution_created": return "Execution record created";
    default: return e.type.replace(/_/g, " ");
  }
}

function applyEvent(status: Record<string, Partial<GraphNode>>, e: ExecEvent) {
  if (!e.node) return;
  const cur = status[e.node] ?? {};
  const map: Record<string, string> = { node_started: "running", node_completed: "completed", node_failed: "failed", node_retrying: "retrying", node_skipped: "skipped", node_blocked: "blocked" };
  if (map[e.type]) status[e.node] = { ...cur, status: map[e.type], ...(e.type === "node_completed" ? { duration_ms: e.data.duration_ms } : {}), ...(e.type === "node_started" ? { attempts: e.data.attempt, duration_ms: null } : {}) };
}

export default function ExecutionMonitor() {
  const id = Number(useParams().id);
  const { toast, setLastExecution } = useUI();
  const snap = useAsync(() => api.getExecution(id), [id]);
  const [events, setEvents] = useState<ExecEvent[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [replay, setReplay] = useState<{ idx: number; on: boolean }>({ idx: 0, on: false });
  const [speed, setSpeed] = useState(4);
  const [now, setNow] = useState(Date.now());
  const refetchTimer = useRef<number>();
  const timeline = useRef<HTMLDivElement>(null);

  useEffect(() => setLastExecution(id), [id, setLastExecution]);
  const refetch = useCallback(() => {
    window.clearTimeout(refetchTimer.current);
    refetchTimer.current = window.setTimeout(() => snap.reload(true), 200);
  }, [snap]);

  // live stream (SSE). Replays persisted events then tails new ones until the execution is terminal.
  useEffect(() => {
    setEvents([]);
    const es = new EventSource(api.streamUrl(id));
    es.onmessage = (m) => {
      const ev: ExecEvent = JSON.parse(m.data);
      setEvents((prev) => (prev.some((p) => p.id === ev.id) ? prev : [...prev, ev]));
      if (["graph_modified", "node_completed", "node_failed", "replan"].includes(ev.type) || ev.type.startsWith("execution_")) refetch();
    };
    es.addEventListener("end", () => {
      es.close();
      snap.reload(true);
    });
    es.onerror = () => {
      es.close();
      api.events(id).then(setEvents).catch(() => undefined);
    };
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const ex = snap.data as ExecutionRecord | null;
  const live = ex ? !TERMINAL.includes(ex.status) : true;
  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(t);
  }, [live]);

  // replay of the recorded event log (time-scaled, clearly labelled)
  useEffect(() => {
    if (!replay.on) return;
    if (replay.idx >= events.length) {
      setReplay({ idx: events.length, on: false });
      return;
    }
    const cur = events[replay.idx], next = events[replay.idx + 1];
    const gap = next ? Math.max(0, new Date(next.timestamp).getTime() - new Date(cur.timestamp).getTime()) : 0;
    // fixed pacing per event plus a share of the real gap, so ordering and relative timing are preserved
    const base = speed <= 2 ? 460 : speed <= 4 ? 240 : 90;
    const delay = base + Math.min(500, gap * 3) / (speed / 2);
    const t = setTimeout(() => setReplay((r) => ({ ...r, idx: r.idx + 1 })), delay);
    return () => clearTimeout(t);
  }, [replay, events, speed]);

  const view = useMemo(() => {
    if (!ex?.nodes) return null;
    const shown = replay.on || (replay.idx > 0 && replay.idx < events.length) ? events.slice(0, replay.idx) : events;
    const replaying = shown.length < events.length;
    const status: Record<string, Partial<GraphNode>> = {};
    const revealed = new Set<string>();
    const unremoved = new Set<string>();
    shown.forEach((e) => {
      applyEvent(status, e);
      if (e.type === "replan") {
        (e.data.new_nodes ?? []).forEach((k: string) => revealed.add(k));
        (e.data.removed_edges ?? []).forEach((k: string) => unremoved.add(k));
      }
    });
    const replanNodes = new Set(ex.nodes.filter((n) => n.added_by_replan).map((n) => n.key));
    const hidden = replaying ? new Set([...replanNodes].filter((k) => !revealed.has(k))) : new Set<string>();
    const nodes: GraphNode[] = ex.nodes.filter((n) => !hidden.has(n.key)).map((n) => (replaying ? { ...n, status: status[n.key]?.status ?? "pending", duration_ms: status[n.key]?.duration_ms ?? null, attempts: status[n.key]?.attempts ?? 0 } : { ...n, ...(live ? status[n.key] : {}) }));
    const edges: GraphEdge[] = (ex.edges ?? []).filter((e) => !hidden.has(e.source) && !hidden.has(e.target)).map((e) => (replaying && e.removed_by_replan && !unremoved.has(`${e.source}->${e.target}`) ? { ...e, removed_by_replan: false } : e));
    const extras: Record<string, NodeExtra> = {};
    shown.filter((e) => e.type === "validation_result" && e.node).forEach((e) => (extras[e.node!] = { validation: { result: e.data.passed ? "passed" : "failed", score: e.data.score } }));
    return { nodes, edges, extras, shown, replaying };
  }, [ex, events, replay, live]);

  if (snap.loading && !ex) return <SkeletonPage />;
  if (snap.error || !ex || !view) return <ErrorBox error={snap.error ?? "not found"} onRetry={() => snap.reload()} />;

  const names = Object.fromEntries((ex.nodes ?? []).map((n) => [n.key, n.name]));
  const total = view.nodes.length;
  const done = view.nodes.filter((n) => ["completed", "skipped", "failed", "blocked"].includes(n.status ?? "")).length;
  const running = view.nodes.filter((n) => n.status === "running");
  const failed = view.nodes.filter((n) => n.status === "failed");
  const pending = view.nodes.filter((n) => !n.status || n.status === "pending");
  const elapsed = ex.total_duration_ms ?? (ex.started_at ? now - new Date(ex.started_at).getTime() : 0);
  const t = ex.telemetry;
  const node = view.nodes.find((n) => n.key === selected);
  const valFor = selected ? ex.validations?.find((v) => v.node === selected) : null;
  const t0 = view.shown[0] ? new Date(view.shown[0].timestamp).getTime() : 0;

  const control = async (a: "pause" | "resume" | "cancel") => {
    try {
      await api.control(id, a);
      toast("info", a === "cancel" ? "Cancellation requested — running nodes will finish first" : a === "pause" ? "Pause requested (takes effect at the next node boundary)" : "Resumed");
      snap.reload(true);
    } catch (e) {
      toast("error", e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader eyebrow={`Execution monitor · execution #${ex.id}`} title={ex.strategy_name}
        subtitle={<span className="flex flex-wrap items-center gap-2"><ExecStatus status={ex.status} /><Confidence state={ex.confidence_state} />
          {Object.keys(ex.test_faults ?? {}).length > 0 && <span className="chip border-warn/40 text-warn bg-warn/5">test faults: {Object.keys(ex.test_faults).join(", ")}</span>}
          <span className="text-mute truncate max-w-[520px]">“{ex.request_text}”</span></span>}
        actions={<>
          {ex.status === "running" && <button className="btn-ghost" onClick={() => control("pause")}><Pause size={14} /> Pause</button>}
          {ex.status === "paused" && <button className="btn-ghost" onClick={() => control("resume")}><Play size={14} /> Resume</button>}
          {live && <button className="btn-danger" onClick={() => control("cancel")}><Square size={14} /> Cancel</button>}
          {!live && <button className="btn-ghost" onClick={() => setReplay({ idx: 0, on: true })} disabled={replay.on}><Rewind size={14} /> Replay recorded events</button>}
          {!live && <Link to={`/executions/${ex.id}/results`} className="btn-primary"><FileOutput size={14} /> View results</Link>}
        </>} />

      <div className="panel px-4 py-3">
        <div className="flex items-center justify-between text-[12px] mb-1.5">
          <span className="text-mute">Progress · {done}/{total} nodes settled {running.length > 0 && <span className="text-violet-soft">· {running.length} running: {running.map((r) => r.name).join(", ")}</span>}</span>
          <span className="font-mono text-lav-200">{Math.round((done / Math.max(1, total)) * 100)}%</span>
        </div>
        <div className="h-2 rounded-full bg-ink-700 overflow-hidden">
          <div className="h-full rounded-full bg-gradient-to-r from-violet-deep via-violet to-violet-soft transition-all duration-300" style={{ width: `${(done / Math.max(1, total)) * 100}%` }} />
        </div>
        {view.replaying && (
          <div className="mt-2 flex flex-wrap items-center gap-3 text-[12px]">
            <span className="chip border-info/40 text-info bg-info/5">Replay of recorded events · {view.shown.length}/{events.length}</span>
            <label className="text-mute flex items-center gap-1.5">speed
              <select className="input !py-0.5 !w-auto text-[12px]" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
                <option value={2}>slow</option><option value={4}>normal</option><option value={10}>fast</option>
              </select></label>
            <button className="text-violet-soft hover:underline" onClick={() => setReplay({ idx: events.length, on: false })}>Skip to end</button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        <Stat label="Duration" value={ms(elapsed)} icon={Clock} sub={live ? "elapsed (live)" : `measured · est. ${ms(t?.estimated_latency_ms)}`} />
        <Stat label="Tokens" numeric={t ? t.tokens_in + t.tokens_out : null} icon={Cpu} sub={t?.llm_tokens ? `${num(t.llm_tokens)} provider-reported` : "local counts"} />
        <Stat label="Cost" value={usd(t?.actual_cost ?? null, t?.actual_cost !== null)} icon={Coins} sub={`estimated ${usd(t?.estimated_cost ?? 0)}`} />
        <Stat label="Completed" numeric={view.nodes.filter((n) => n.status === "completed").length} icon={CheckCircle2} tone="ok" sub={`${pending.length} pending`} />
        <Stat label="Failed / retries" value={`${failed.length} / ${view.shown.filter((e) => e.type === "node_retrying").length}`} icon={ShieldAlert} tone={failed.length ? "bad" : "default"} sub={`${t?.failed_calls ?? 0} failed node calls`} />
        <Stat label="Replans" numeric={view.shown.filter((e) => e.type === "replan").length} icon={Workflow} tone={(ex.replans?.length ?? 0) ? "warn" : "default"} sub="adaptive modifications" />
      </div>

      {ex.error_message && <Notice kind="bad">{ex.error_message}</Notice>}

      <div className="grid xl:grid-cols-[1fr_340px] gap-4">
        <Panel bodyClass="p-0 relative" title="Live execution graph" icon={Activity}
          actions={<span className="text-[11.5px] text-mute-dim">node states from backend events · amber = added by replanning</span>}>
          <FlowGraph nodes={view.nodes} edges={view.edges} live selected={selected} onSelect={setSelected} extras={view.extras} height={600} />
          {node && (
            <div className="absolute top-3 right-3 bottom-3 w-[330px] max-w-[calc(100%-1.5rem)] z-10">
              <NodeDetails node={node} edges={view.edges} nodes={view.nodes} executionId={live ? undefined : ex.id} validation={valFor} onClose={() => setSelected(null)} onSelect={setSelected} />
            </div>
          )}
        </Panel>
        <Panel title="Execution timeline" icon={Clock} bodyClass="p-0">
          <div ref={timeline} className="max-h-[600px] overflow-y-auto px-3 py-2" data-testid="timeline">
            {view.shown.length === 0 && <div className="text-sm text-mute p-3">Waiting for events…</div>}
            {view.shown.map((e) => {
              const M = EV_META[e.type] ?? { icon: CircleDot, cls: "text-mute" };
              const Icon = M.icon;
              const fail = e.type === "validation_result" && !e.data.passed;
              return (
                <button key={e.id} onClick={() => e.node && setSelected(e.node)} className={`w-full text-left flex gap-2 py-1.5 border-b border-ink-700/60 last:border-0 animate-fadeUp ${e.type === "replan" ? "bg-warn/5 -mx-3 px-3" : ""}`}>
                  <Icon size={13} className={`${fail ? "text-bad" : M.cls} mt-0.5 shrink-0`} />
                  <div className="min-w-0 flex-1">
                    <div className={`text-[12px] leading-snug ${e.type === "replan" ? "text-lav-50" : "text-lav-200"}`}>{describe(e, names)}</div>
                  </div>
                  <span className="mono text-[10.5px] text-mute-dim shrink-0">+{ms(new Date(e.timestamp).getTime() - t0)}</span>
                </button>
              );
            })}
          </div>
        </Panel>
      </div>

      {(ex.replans?.length ?? 0) > 0 && (
        <Panel title="Adaptive replanning" icon={Workflow}>
          <div className="space-y-3">
            {ex.replans!.map((r) => (
              <div key={r.id} className="rounded-lg border border-warn/25 bg-warn/5 p-3">
                <div className="flex flex-wrap items-center gap-2 text-[12.5px]"><span className="chip border-warn/40 text-warn">{r.action.replace(/_/g, " ")}</span>
                  <span className="font-mono text-mute">{r.original} → {r.replacement}</span></div>
                <div className="text-[13px] text-lav-200 mt-1.5">{r.reason}</div>
                {r.details?.new_nodes && <div className="text-[11.5px] text-mute-dim mt-1 font-mono">added: {r.details.new_nodes.join(", ")}</div>}
              </div>
            ))}
          </div>
        </Panel>
      )}
    </div>
  );
}
