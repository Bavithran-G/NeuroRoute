import { ArrowDownToLine, ArrowUpFromLine, Eye, X } from "lucide-react";
import { useState } from "react";
import { api } from "../../services/api";
import type { GraphEdge, GraphNode } from "../../types";
import { ms, num, usd } from "../../utils/format";
import { nodeTypeMeta } from "../../utils/meta";
import { Chip, KV, ModeBadge, NodeStatus } from "../shared/ui";

const HIDE = new Set(["fallbacks", "selection_reason", "processing_mode", "rationale"]);

export default function NodeDetails({ node, edges, nodes, executionId, validation, onClose, onSelect }: {
  node: GraphNode; edges: GraphEdge[]; nodes: GraphNode[]; executionId?: number; validation?: { result: string; score: number | null; explanation?: string } | null;
  onClose: () => void; onSelect: (k: string) => void;
}) {
  const [output, setOutput] = useState<string | null>(null);
  const [loadingOut, setLoadingOut] = useState(false);
  const tm = nodeTypeMeta(node.node_type);
  const incoming = edges.filter((e) => e.target === node.key && !e.removed_by_replan);
  const outgoing = edges.filter((e) => e.source === node.key && !e.removed_by_replan);
  const name = (k: string) => nodes.find((n) => n.key === k)?.name ?? k;
  const cfg = Object.entries(node.config ?? {}).filter(([k]) => !HIDE.has(k) && !k.startsWith("_"));
  const live = node.status !== undefined;

  const loadOutput = async () => {
    if (!executionId) return;
    setLoadingOut(true);
    try {
      const r = await api.nodeOutput(executionId, node.key);
      setOutput(JSON.stringify(r.output, null, 2));
    } catch (e) {
      setOutput(e instanceof Error ? e.message : String(e));
    } finally {
      setLoadingOut(false);
    }
  };

  return (
    <div className="panel-elev h-full flex flex-col animate-fadeUp" data-testid="node-details">
      <div className="flex items-start justify-between gap-2 px-4 py-3 border-b border-ink-600">
        <div className="min-w-0">
          <div className="label text-violet-soft/80">{tm.label} node</div>
          <div className="h-title mt-0.5">{node.name}</div>
          <div className="mono text-mute-dim mt-0.5 break-all">{node.key}</div>
        </div>
        <button onClick={onClose} className="text-mute hover:text-lav-50" aria-label="Close details"><X size={16} /></button>
      </div>
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4 text-sm">
        {node.description && <p className="text-[13px] text-lav-200 leading-relaxed">{node.description}</p>}
        <div>
          <KV k="Component" v={<span className="font-mono text-[11.5px]">{node.component.id}</span>} />
          <KV k="Kind" v={<ModeBadge mode={node.component.model_type === "llm" ? "llm" : "deterministic"} />} />
          <KV k="Operator" v={node.operator} mono />
          {live && <KV k="Status" v={<NodeStatus status={node.status} />} />}
          {live && <KV k="Attempts" v={node.attempts ?? 0} mono />}
          {live && <KV k="Measured duration" v={ms(node.duration_ms)} mono />}
          {node.estimate && <KV k="Estimate (tokens / latency)" v={`${num(node.estimate.input_tokens)} in · ${ms(node.estimate.latency_ms)} · ${usd(node.estimate.cost_usd)}`} mono />}
        </div>
        {(node.config?.selection_reason || node.config?.rationale) && (
          <div>
            <div className="label mb-1">Why this node / component</div>
            {node.config?.rationale && <p className="text-[12.5px] text-lav-200">{node.config.rationale}</p>}
            {node.config?.selection_reason && <p className="text-[12.5px] text-mute mt-1">{node.config.selection_reason}</p>}
            {node.config?.fallbacks?.length > 0 && <div className="mt-1.5 flex flex-wrap gap-1">{node.config.fallbacks.map((f: string) => <Chip key={f}>fallback: {f}</Chip>)}</div>}
          </div>
        )}
        {(node.inputs?.length || node.outputs?.length) ? (
          <div>
            <div className="label mb-1">Contract</div>
            <div className="flex flex-wrap gap-1">
              {node.inputs?.map((i) => <Chip key={"i" + i} className="border-info/30 text-info bg-info/5">in: {i}</Chip>)}
              {node.outputs?.map((o) => <Chip key={"o" + o} className="border-violet/30 text-violet-soft bg-violet/5">out: {o}</Chip>)}
            </div>
          </div>
        ) : null}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <div className="label mb-1 flex items-center gap-1"><ArrowDownToLine size={11} /> Incoming</div>
            {incoming.length ? incoming.map((e) => (
              <button key={e.id} onClick={() => onSelect(e.source)} className="block text-left text-[12px] text-lav-200 hover:text-violet-soft truncate w-full">
                {name(e.source)}{e.condition ? <span className="text-mute-dim"> [{e.condition}]</span> : null}{e.active === false ? <span className="text-mute-dim"> (inactive)</span> : null}
              </button>
            )) : <div className="text-[12px] text-mute-dim">entry node</div>}
          </div>
          <div>
            <div className="label mb-1 flex items-center gap-1"><ArrowUpFromLine size={11} /> Outgoing</div>
            {outgoing.length ? outgoing.map((e) => (
              <button key={e.id} onClick={() => onSelect(e.target)} className="block text-left text-[12px] text-lav-200 hover:text-violet-soft truncate w-full">
                {name(e.target)}{e.condition ? <span className="text-mute-dim"> [{e.condition}]</span> : null}
              </button>
            )) : <div className="text-[12px] text-mute-dim">sink</div>}
          </div>
        </div>
        {cfg.length > 0 && (
          <div>
            <div className="label mb-1">Configuration</div>
            {cfg.map(([k, v]) => <KV key={k} k={k} v={typeof v === "object" ? JSON.stringify(v) : String(v)} mono />)}
          </div>
        )}
        {validation && (
          <div className={`rounded-lg border px-3 py-2 ${validation.result === "passed" ? "border-ok/30 bg-ok/5" : "border-bad/30 bg-bad/5"}`}>
            <div className="label mb-0.5">Validation result</div>
            <div className={`text-[12.5px] font-medium ${validation.result === "passed" ? "text-ok" : "text-bad"}`}>{validation.result} {validation.score != null && `· score ${validation.score.toFixed(2)}`}</div>
            {validation.explanation && <div className="text-[12px] text-lav-200 mt-1">{validation.explanation}</div>}
          </div>
        )}
        {live && (node.input_summary || node.output_summary || node.error_message) && (
          <div className="space-y-2">
            {node.input_summary && <div><div className="label mb-0.5">Input summary</div><div className="mono text-lav-200 break-words">{node.input_summary}</div></div>}
            {node.output_summary && <div><div className="label mb-0.5">Output summary</div><div className="mono text-lav-200 break-words">{node.output_summary}</div></div>}
            {node.error_message && <div><div className="label mb-0.5 text-bad">Error</div><div className="mono text-bad break-words">{node.error_message}</div></div>}
          </div>
        )}
        {executionId && node.has_output && (
          <div>
            <button className="btn-ghost w-full" onClick={loadOutput} disabled={loadingOut}><Eye size={14} /> {output ? "Reload output" : "Inspect output payload"}</button>
            {output && <pre className="mt-2 max-h-72 overflow-auto rounded-lg border border-ink-600 bg-ink-900 p-2 text-[11px] text-lav-200 font-mono whitespace-pre-wrap break-all">{output}</pre>}
          </div>
        )}
      </div>
    </div>
  );
}
