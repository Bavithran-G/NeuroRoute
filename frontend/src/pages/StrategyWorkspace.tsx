import { ArrowLeft, Award, GitCompareArrows, Info, Layers, ShieldCheck, Timer, Coins, Lock, Cpu } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import FlowGraph from "../components/graph/FlowGraph";
import { Chip, Empty, ErrorBox, Notice, PageHeader, Panel, SkeletonPage } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useUI } from "../stores/ui";
import type { Strategy } from "../types";
import { ago, ms, num, usd } from "../utils/format";
import { STRATEGY_ACCENT } from "../utils/meta";

export function WorkspaceIndex() {
  const { lastRequestId } = useUI();
  const reqs = useAsync(() => api.listRequests(), []);
  if (lastRequestId) return <Navigate to={`/requests/${lastRequestId}/strategies`} replace />;
  const withStrats = (reqs.data ?? []).filter((r) => (r.strategy_count ?? 0) > 0);
  return (
    <div>
      <PageHeader title="Strategy Workspace" subtitle="Compare generated strategies for a request." />
      <Panel>
        {withStrats.length === 0 ? (
          <Empty icon={GitCompareArrows} title="No strategies yet" action={<Link to="/new" className="btn-primary">Create a request</Link>}>Submit a request and generate strategies to compare them here.</Empty>
        ) : (
          <ul className="divide-y divide-ink-700">{withStrats.map((r) => (
            <li key={r.id}><Link to={`/requests/${r.id}/strategies`} className="flex justify-between gap-3 py-2.5 hover:text-violet-soft"><span className="truncate">#{r.id} · {r.original_request}</span><span className="text-mute text-[12px] shrink-0">{ago(r.created_at)}</span></Link></li>
          ))}</ul>
        )}
      </Panel>
    </div>
  );
}

function Meter({ value, max = 100, color = "#8B5CF6" }: { value: number; max?: number; color?: string }) {
  return <div className="h-1.5 rounded bg-ink-700 overflow-hidden"><div className="h-full rounded transition-all duration-700" style={{ width: `${Math.min(100, (value / max) * 100)}%`, background: color }} /></div>;
}

function StrategyCard({ s, onSelect, maxLatency }: { s: Strategy; onSelect: () => void; maxLatency: number }) {
  const m = s.metrics;
  const accent = STRATEGY_ACCENT[s.strategy_type] ?? "#8B5CF6";
  const violations = m.constraint_violations ?? [];
  return (
    <div className={`panel flex flex-col overflow-hidden transition-all animate-fadeUp ${s.is_recommended ? "ring-1 ring-violet/70 shadow-glow" : ""}`} data-testid="strategy-card">
      <div className="h-[3px]" style={{ background: `linear-gradient(90deg, ${accent}, transparent)` }} />
      <div className="px-4 pt-3 pb-2">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="h-title">{s.name}</div>
            <div className="mono text-mute-dim">{m.stages} nodes · max parallel {m.parallel_width}</div>
          </div>
          {s.is_recommended && <Chip className="border-violet/50 bg-violet/15 text-lav-200"><Award size={11} /> Recommended</Chip>}
        </div>
        <p className="text-[12.5px] text-mute mt-2 min-h-[54px]">{s.description}</p>
      </div>
      <div className="mx-3 rounded-lg border border-ink-600 bg-ink-900/70 cursor-pointer" onClick={onSelect} title="Open full graph">
        <FlowGraph nodes={s.graph.nodes} edges={s.graph.edges} compact interactive={false} height={190} />
      </div>
      <div className="px-4 py-3 space-y-2.5 text-[12.5px] flex-1">
        <div>
          <div className="flex justify-between"><span className="text-mute">Expected quality <span className="text-mute-dim">(heuristic)</span></span><span className="text-lav-50">{m.quality.label} · {m.quality.score}</span></div>
          <Meter value={m.quality.score} color={accent} />
        </div>
        <div>
          <div className="flex justify-between"><span className="text-mute flex items-center gap-1"><Timer size={12} /> Est. latency</span><span className="font-mono text-lav-50">{ms(m.latency_ms.critical_path)}</span></div>
          <Meter value={m.latency_ms.critical_path} max={maxLatency} color="#67E8F9" />
        </div>
        <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 pt-1">
          <span className="text-mute flex items-center gap-1"><Coins size={12} /> Cost</span><span className="text-right font-mono">{usd(m.cost_usd.value, m.cost_usd.known)}</span>
          <span className="text-mute flex items-center gap-1"><Cpu size={12} /> Tokens</span><span className="text-right font-mono">~{num(m.tokens.processed_local_count)}</span>
          <span className="text-mute flex items-center gap-1"><ShieldCheck size={12} /> Validation</span><span className="text-right">{m.validation_depth}</span>
          <span className="text-mute flex items-center gap-1"><Layers size={12} /> Reliability</span><span className="text-right">{m.reliability.label}</span>
          <span className="text-mute flex items-center gap-1"><Lock size={12} /> Privacy</span><span className="text-right">{m.privacy.cloud_nodes.length ? "Cloud" : "Local"}</span>
        </div>
        {violations.map((v) => <Notice key={v} kind="warn">{v}</Notice>)}
      </div>
      <div className="px-4 pb-4">
        <button className={s.is_recommended ? "btn-primary w-full" : "btn-ghost w-full"} onClick={onSelect}>Inspect &amp; select</button>
      </div>
    </div>
  );
}

export default function StrategyWorkspace() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const { setLastRequest } = useUI();
  const { data, error, loading, reload } = useAsync(() => api.listStrategies(id), [id]);
  const req = useAsync(() => api.getRequest(id), [id]);
  const [cmp, setCmp] = useState<Awaited<ReturnType<typeof api.compare>> | null>(null);
  useEffect(() => {
    setLastRequest(id);
  }, [id, setLastRequest]);
  useEffect(() => {
    if (data?.strategies.length) api.compare(data.strategies.map((s) => s.id)).then(setCmp).catch(() => setCmp(null));
  }, [data]);

  if (loading && !data) return <SkeletonPage />;
  if (error || !data) return <ErrorBox error={error} onRetry={() => reload()} />;
  if (!data.strategies.length) {
    return <Empty icon={GitCompareArrows} title="No strategies generated" action={<Link to={`/requests/${id}`} className="btn-primary">Go to request understanding</Link>}>Generate strategies from the interpreted request first.</Empty>;
  }
  const maxLatency = Math.max(...data.strategies.map((s) => s.metrics.latency_ms.critical_path));
  const names = Object.fromEntries(data.strategies.map((s) => [String(s.id), s.name]));

  return (
    <div className="space-y-5">
      <PageHeader eyebrow={`Stage 4–5 · Strategy comparison · request #${id}`} title="Compare execution strategies"
        subtitle={req.data?.structured_interpretation?.primary_objective}
        actions={<Link to={`/requests/${id}`} className="btn-ghost"><ArrowLeft size={15} /> Understanding</Link>} />

      {data.recommendation && (
        <div className="panel p-4 flex gap-3 border-violet/40 bg-gradient-to-r from-violet/10 to-transparent animate-fadeUp">
          <Award size={18} className="text-violet-soft shrink-0 mt-0.5" />
          <div className="text-[13px] text-lav-200 leading-relaxed"><span className="text-lav-50 font-medium">Recommendation · </span>{data.recommendation}</div>
        </div>
      )}
      {data.notes.map((n) => <Notice key={n} kind="info">{n}</Notice>)}

      {(() => {
        const rec = data.strategies.find((s) => s.is_recommended) ?? data.strategies[0];
        const prop = rec?.proposal;
        if (!prop) return null;
        const pc = prop.planning_consumption;
        return (
          <div className="panel p-4 space-y-2 border-ink-600/90" data-testid="phase1-summary">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[13px] font-semibold text-lav-50">Phase 1 Proposal Ready (Pre-Execution)</span>
              <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                <Chip>domain: {prop.domain}</Chip>
                <Chip>complexity: {prop.solution_complexity}</Chip>
                {pc && <Chip>planning: {pc.provider}/{pc.model} · {pc.total_tokens} tok · {ms(pc.latency_ms)}</Chip>}
              </div>
            </div>
            <p className="text-[12.5px] text-mute line-clamp-2">{prop.architecture_narrative}</p>
          </div>
        );
      })()}

      <div className={`grid gap-4 ${data.strategies.length === 1 ? "max-w-md" : data.strategies.length === 2 ? "md:grid-cols-2" : "md:grid-cols-2 xl:grid-cols-3"}`}>
        {data.strategies.map((s) => <StrategyCard key={s.id} s={s} maxLatency={maxLatency} onSelect={() => nav(`/strategies/${s.id}`)} />)}
      </div>

      {cmp && data.strategies.length > 1 && (
        <div className="grid xl:grid-cols-[1fr_380px] gap-4">
          <Panel title="Side-by-side comparison" icon={GitCompareArrows} bodyClass="p-0">
            <div className="overflow-x-auto">
              <table className="w-full table-clean" data-testid="comparison-table">
                <thead><tr><th>Metric</th>{data.strategies.map((s) => <th key={s.id} className={s.is_recommended ? "!text-violet-soft" : ""}>{s.name}</th>)}</tr></thead>
                <tbody>{cmp.table.map((row) => (
                  <tr key={row.metric}><td className="text-mute">{row.metric}</td>{data.strategies.map((s) => <td key={s.id} className="font-mono text-[12.5px]">{String(row[String(s.id)])}</td>)}</tr>
                ))}</tbody>
              </table>
            </div>
            <div className="px-4 py-2.5 text-[11.5px] text-mute-dim border-t border-ink-700 flex gap-1.5"><Info size={13} className="shrink-0 mt-px" />
              Quality and reliability are structural heuristics derived from each graph; latency combines component calibration and orchestration overhead; cost uses configured provider pricing only (local components cost $0). None of these are measured until execution.</div>
          </Panel>
          <Panel title="Node-level differences" icon={Layers}>
            <div className="space-y-3 text-[12px]">
              {Object.entries(cmp.node_differences).map(([sid, ops]) => (
                <div key={sid}>
                  <div className="text-lav-50 font-medium mb-1">{names[sid]} <span className="text-mute-dim font-normal">— unique operations</span></div>
                  <div className="flex flex-wrap gap-1">{ops.length ? ops.map((o) => <Chip key={o} className="border-ink-500 bg-ink-700/50 text-lav-200 font-mono">{o.split(":")[0]} · {o.split(":")[1].replace("local/", "")}</Chip>) : <span className="text-mute-dim">none</span>}</div>
                </div>
              ))}
              <div><div className="text-mute mb-1">Shared by all ({cmp.shared_operations.length})</div>
                <div className="flex flex-wrap gap-1">{cmp.shared_operations.map((o) => <Chip key={o} className="border-ink-600 text-mute-dim bg-transparent font-mono">{o.split(":")[0]}</Chip>)}</div></div>
            </div>
          </Panel>
        </div>
      )}
    </div>
  );
}
