import { ArrowLeft, FlaskConical, ListOrdered, Loader2, PlayCircle, ShieldCheck, Workflow } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import FlowGraph from "../components/graph/FlowGraph";
import NodeDetails from "../components/graph/NodeDetails";
import { Chip, ErrorBox, ExecStatus, KV, Notice, PageHeader, Panel, SkeletonPage, Tabs } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useUI } from "../stores/ui";
import { ms, num, usd } from "../utils/format";
import { layoutDag } from "../utils/graphLayout";
import { nodeTypeMeta } from "../utils/meta";

export default function StrategyInspector() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const { toast, setLastExecution } = useUI();
  const { data: s, error, loading, reload } = useAsync(() => api.getStrategy(id), [id]);
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<"graph" | "sequence">("graph");
  const [faults, setFaults] = useState({ fail_primary_extraction: false, degrade_retrieval: false });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const layers = useMemo(() => {
    if (!s) return [];
    const pos = layoutDag(s.graph.nodes, s.graph.edges);
    const by: Record<number, typeof s.graph.nodes> = {};
    s.graph.nodes.forEach((n) => (by[pos[n.key].layer] ??= []).push(n));
    return Object.entries(by).sort(([a], [b]) => Number(a) - Number(b)).map(([, ns]) => ns);
  }, [s]);

  if (loading && !s) return <SkeletonPage />;
  if (error || !s) return <ErrorBox error={error} onRetry={() => reload()} />;
  const m = s.metrics;
  const node = s.graph.nodes.find((n) => n.key === selected);
  const hasExtraction = s.graph.nodes.some((n) => n.operator === "extract_text" && n.component.id !== "local/raw-text-decoder");
  const hasRetrieval = s.graph.nodes.some((n) => n.operator === "retrieve_evidence");
  const validators = s.graph.nodes.filter((n) => n.node_type === "validation");
  const llmNodes = m.processing_modes.llm_nodes;

  const approveAndRun = async () => {
    setBusy(true);
    setErr(null);
    try {
      const a = await api.approve(s.id);
      a.warnings.forEach((w) => toast("info", w));
      const testFaults = Object.fromEntries(Object.entries(faults).filter(([, v]) => v));
      const ex = await api.execute(s.id, testFaults);
      setLastExecution(ex.id);
      toast("success", `Strategy approved — execution #${ex.id} started`);
      nav(`/executions/${ex.id}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader eyebrow={`Stage 6–7 · Graph inspector & approval · strategy #${s.id}`} title={s.name} subtitle={s.description}
        actions={<Link to={`/requests/${s.request_id}/strategies`} className="btn-ghost"><ArrowLeft size={15} /> Back to comparison</Link>} />
      <div className="grid xl:grid-cols-[1fr_360px] gap-4">
        <div className="space-y-4 min-w-0">
          <Panel bodyClass="p-0" title={<Tabs value={tab} onChange={setTab} items={[{ id: "graph", label: "Execution graph" }, { id: "sequence", label: "Execution sequence" }]} />}
            actions={<span className="text-[11.5px] text-mute-dim">{m.stages} nodes · {m.edges} edges · rendered from backend strategy #{s.id}</span>}>
            {tab === "graph" ? (
              <div className="relative">
                <FlowGraph nodes={s.graph.nodes} edges={s.graph.edges} selected={selected} onSelect={setSelected} height={560} />
                {node && (
                  <div className="absolute top-3 right-3 bottom-3 w-[330px] max-w-[calc(100%-1.5rem)] z-10">
                    <NodeDetails node={node} edges={s.graph.edges} nodes={s.graph.nodes} onClose={() => setSelected(null)} onSelect={setSelected} />
                  </div>
                )}
                {!node && <div className="absolute top-3 left-3 text-[11.5px] text-mute-dim bg-ink-900/80 rounded-md px-2 py-1 border border-ink-600">Click a node to inspect it · scroll to zoom · drag to pan</div>}
              </div>
            ) : (
              <ol className="p-4 space-y-3" data-testid="sequence">
                {layers.map((ns, i) => (
                  <li key={i} className="flex gap-3">
                    <span className="mono text-violet-soft w-14 shrink-0 pt-1">step {i + 1}</span>
                    <div className="flex flex-wrap gap-2">
                      {ns.map((n) => {
                        const I = nodeTypeMeta(n.node_type).icon;
                        return <button key={n.key} onClick={() => { setSelected(n.key); setTab("graph"); }} className="chip border-ink-500 bg-ink-750 text-lav-200 py-1 hover:border-violet/60"><I size={12} />{n.name}</button>;
                      })}
                      {ns.length > 1 && <span className="text-[11px] text-mute-dim self-center">{ns.some((n) => s.graph.edges.some((e) => e.target === n.key && e.dependency_type === "conditional")) ? "alternative branches" : "run in parallel"}</span>}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
          <div className="grid md:grid-cols-2 gap-4">
            <Panel title="Validation checkpoints" icon={ShieldCheck}>
              {validators.length ? validators.map((v) => (
                <button key={v.key} onClick={() => { setSelected(v.key); setTab("graph"); }} className="block w-full text-left py-1.5 border-b border-ink-700 last:border-0 hover:text-violet-soft">
                  <div className="text-[13px] text-lav-50">{v.name}</div><div className="text-[12px] text-mute">{v.description}</div>
                </button>
              )) : <span className="text-sm text-mute">No validators</span>}
            </Panel>
            <Panel title="Recovery policy" icon={Workflow}>
              <KV k="Retries per node" v={s.policy.retries ?? 0} mono />
              <KV k="Automatic replans permitted" v={s.policy.max_replans ?? 0} mono />
              <KV k="Nodes with fallback components" v={s.graph.nodes.filter((n) => n.config.fallbacks?.length).length} mono />
              <p className="text-[11.5px] text-mute-dim mt-2">By approving you permit these policy-bounded recoveries. Every modification is recorded and shown; the original strategy is never altered.</p>
            </Panel>
          </div>
        </div>

        <div className="space-y-4">
          <Panel title="Approval summary" icon={PlayCircle}>
            <KV k="Expected cost" v={usd(m.cost_usd.value, m.cost_usd.known)} mono />
            <KV k="Expected latency" v={`${ms(m.latency_ms.critical_path)} critical path`} mono />
            <KV k="Expected tokens" v={`~${num(m.tokens.processed_local_count)} processed · ${num(m.tokens.llm_input + m.tokens.llm_output)} LLM`} mono />
            <KV k="Quality (heuristic)" v={`${m.quality.label} (${m.quality.score})`} />
            <KV k="Validation depth" v={m.validation_depth} />
            <KV k="Privacy" v={m.privacy.label} />
            <div className="text-[11px] text-mute-dim mt-2">Latency basis: {m.latency_ms.basis}. Cost basis: {m.cost_usd.basis}.</div>
            <div className="mt-3 space-y-2">
              {llmNodes.length === 0 && <Notice kind="info">All nodes run deterministic local components. Results will be labelled as non-LLM output.</Notice>}
              {(m.graph_warnings ?? []).map((w) => <Notice key={w} kind="warn">{w}</Notice>)}
              {(m.constraint_violations ?? []).map((w) => <Notice key={w} kind="warn">{w}</Notice>)}
            </div>
          </Panel>
          <Panel title="Controlled failure tests" icon={FlaskConical}>
            <p className="text-[12px] text-mute mb-2">Optional, explicitly labelled fault injection to demonstrate real recovery. Injected faults are recorded on the execution.</p>
            <label className={`flex items-start gap-2 py-1.5 text-[12.5px] ${hasExtraction ? "" : "opacity-40"}`}>
              <input type="checkbox" className="mt-0.5 accent-violet" disabled={!hasExtraction} checked={faults.fail_primary_extraction} onChange={(e) => setFaults({ ...faults, fail_primary_extraction: e.target.checked })} />
              <span><span className="text-lav-50">Fail primary extractor</span><br /><span className="text-mute-dim">Forces retry, then node replacement with a fallback component.</span></span>
            </label>
            <label className={`flex items-start gap-2 py-1.5 text-[12.5px] ${hasRetrieval ? "" : "opacity-40"}`}>
              <input type="checkbox" className="mt-0.5 accent-violet" disabled={!hasRetrieval} checked={faults.degrade_retrieval} onChange={(e) => setFaults({ ...faults, degrade_retrieval: e.target.checked })} />
              <span><span className="text-lav-50">Drop first-pass evidence for one aspect</span><br /><span className="text-mute-dim">Causes a genuine validation failure, triggering adaptive replanning.</span></span>
            </label>
          </Panel>
          {err && <Notice kind="bad">{err}</Notice>}
          <button className="btn-primary w-full py-3 text-[14px]" onClick={approveAndRun} disabled={busy} data-testid="approve-execute">
            {busy ? <Loader2 size={16} className="animate-spin" /> : <PlayCircle size={16} />} Approve &amp; Execute Strategy
          </button>
          {s.approved_at && <div className="text-[11.5px] text-mute-dim text-center">Previously approved {new Date(s.approved_at).toLocaleString()}</div>}
          {(s.executions?.length ?? 0) > 0 && (
            <Panel title={<span className="flex items-center gap-1.5"><ListOrdered size={14} className="text-violet-soft" /> Previous runs of this strategy</span>}>
              {s.executions!.slice(0, 5).map((e) => (
                <Link key={e.id} to={`/executions/${e.id}/results`} className="flex items-center justify-between py-1.5 text-[12.5px] hover:text-violet-soft">
                  <span className="font-mono">#{e.id}</span><ExecStatus status={e.status} /><span className="font-mono text-mute">{ms(e.total_duration_ms)}</span>
                </Link>
              ))}
            </Panel>
          )}
          <div className="flex flex-wrap gap-1">{Object.entries(s.policy).filter(([k]) => ["retrieval", "top_k", "chunk_words", "tier"].includes(k)).map(([k, v]) => <Chip key={k}>{k}: {String(v)}</Chip>)}</div>
        </div>
      </div>
    </div>
  );
}
