import {
  BarChart3, Brain, ChevronDown, ChevronRight, ClipboardCopy, Download, FileText, GitCompareArrows, ListTree, Network, PlusCircle, ShieldCheck, Workflow,
} from "lucide-react";
import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { Chip, Confidence, ErrorBox, ExecStatus, KV, Markdown, ModeBadge, NodeStatus, Notice, PageHeader, Panel, SkeletonPage, Tabs } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useUI } from "../stores/ui";
import type { Json } from "../types";
import { ms, num, usd } from "../utils/format";

const COLORS = ["#A78BFA", "#67E8F9", "#34D399", "#FBBF24"];
const tip = { background: "#19152A", border: "1px solid #29233B", borderRadius: 8, fontSize: 12, color: "#F5F3FF" };

function ChartView({ c }: { c: Json }) {
  return (
    <div className="panel p-3">
      <div className="text-[12.5px] text-lav-200 mb-2">{c.title}</div>
      <ResponsiveContainer width="100%" height={220}>
        {c.type === "line" ? (
          <LineChart data={c.data}><CartesianGrid stroke="#211B36" /><XAxis dataKey={c.x} stroke="#4A4560" fontSize={10} /><YAxis stroke="#4A4560" fontSize={10} /><Tooltip contentStyle={tip} /><Legend wrapperStyle={{ fontSize: 11 }} />
            {c.series.map((s: string, i: number) => <Line key={s} dataKey={s} stroke={COLORS[i % 4]} dot={false} strokeWidth={1.8} />)}</LineChart>
        ) : c.type === "bar" ? (
          <BarChart data={c.data}><CartesianGrid stroke="#211B36" /><XAxis dataKey={c.x} stroke="#4A4560" fontSize={10} /><YAxis stroke="#4A4560" fontSize={10} /><Tooltip contentStyle={tip} cursor={{ fill: "rgba(139,92,246,.08)" }} />
            {c.series.map((s: string, i: number) => <Bar key={s} dataKey={s} fill={COLORS[i % 4]} radius={[4, 4, 0, 0]} />)}</BarChart>
        ) : (
          <ScatterChart><CartesianGrid stroke="#211B36" /><XAxis dataKey={c.x} name={c.x} stroke="#4A4560" fontSize={10} /><YAxis dataKey={c.series[0]} name={c.series[0]} stroke="#4A4560" fontSize={10} /><Tooltip contentStyle={tip} /><Scatter data={c.data} fill="#A78BFA" /></ScatterChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}

export default function ExecutionResults() {
  const id = Number(useParams().id);
  const { toast } = useUI();
  const ex = useAsync(() => api.getExecution(id), [id]);
  const res = useAsync(() => api.result(id), [id]);
  const trace = useAsync(() => api.trace(id), [id]);
  const [tab, setTab] = useState<"result" | "trace" | "explain">("result");
  const [view, setView] = useState<"rendered" | "markdown" | "json">("rendered");
  const [open, setOpen] = useState<string | null>(null);

  if ((ex.loading && !ex.data) || (res.loading && !res.data)) return <SkeletonPage />;
  if (ex.error || !ex.data) return <ErrorBox error={ex.error} onRetry={() => ex.reload()} />;
  if (res.error) return <div className="space-y-3"><ErrorBox error={res.error} onRetry={() => res.reload()} /><Link to={`/executions/${id}`} className="btn-ghost">Open monitor</Link></div>;
  const e = ex.data, r = res.data!, x = r.explain, result = r.result;
  const t = e.telemetry!;
  const nodes = e.nodes ?? [];
  const completedOps = nodes.filter((n) => n.status === "completed").length;
  const failedOps = nodes.filter((n) => n.status === "failed" || n.status === "blocked");
  const skippedOps = nodes.filter((n) => n.status === "skipped");
  const retries = nodes.reduce((s, n) => s + Math.max(0, (n.attempts ?? 0) - 1), 0);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(view === "json" ? JSON.stringify(result?.json, null, 2) : result?.markdown ?? "");
      toast("success", "Result copied to clipboard");
    } catch {
      toast("error", "Clipboard is not available in this browser context");
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader eyebrow={`Execution results · execution #${e.id}`} title={e.strategy_name}
        subtitle={<span className="flex flex-wrap items-center gap-2"><ExecStatus status={e.status} /><Confidence state={r.confidence_state} /><span className="text-mute truncate max-w-[560px]">“{e.request_text}”</span></span>}
        actions={<>
          <Link to={`/executions/${e.id}`} className="btn-ghost"><Network size={14} /> Execution graph</Link>
          <Link to="/analytics" className="btn-ghost"><BarChart3 size={14} /> Telemetry</Link>
          <Link to={`/requests/${e.request_id}/strategies`} className="btn-ghost"><GitCompareArrows size={14} /> Run another strategy</Link>
          <Link to="/new" className="btn-primary"><PlusCircle size={14} /> New request</Link>
        </>} />

      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2.5 text-[12px]">
        {[
          ["Duration", ms(e.total_duration_ms), "measured"],
          ["Est. latency", ms(t.estimated_latency_ms), "pre-execution"],
          ["Tokens", num(t.tokens_in + t.tokens_out), t.llm_tokens ? `${num(t.llm_tokens)} LLM` : "local counts"],
          ["Cost", usd(t.actual_cost, t.actual_cost !== null), `est. ${usd(t.estimated_cost ?? 0)}`],
          ["Completed ops", `${completedOps}/${nodes.length}`, `${skippedOps.length} skipped`],
          ["Failed ops", String(failedOps.length), failedOps.map((f) => f.key).join(", ") || "none"],
          ["Retries", String(retries), "node re-attempts"],
          ["Replans", String(e.replans?.length ?? 0), "adaptive changes"],
        ].map(([k, v, s]) => (
          <div key={k} className="panel px-3 py-2"><div className="label">{k}</div><div className="font-mono text-[15px] text-lav-50 mt-0.5">{v}</div><div className="text-mute-dim truncate">{s}</div></div>
        ))}
      </div>

      {r.error_message && <Notice kind="bad">{r.error_message}</Notice>}
      {e.status === "completed_with_warnings" && <Notice kind="warn">At least one validation failed and no permitted recovery remained. Findings are returned but flagged for review — see Validation and Explainability.</Notice>}

      <Tabs value={tab} onChange={setTab} items={[{ id: "result", label: "Final result" }, { id: "trace", label: "Execution trace" }, { id: "explain", label: "Explainability" }]} />

      {tab === "result" && (
        <div className="grid xl:grid-cols-[1fr_360px] gap-4">
          <Panel title="Final result" icon={FileText} actions={
            <div className="flex items-center gap-1.5">
              <Tabs value={view} onChange={setView} items={[{ id: "rendered", label: "Rendered" }, { id: "markdown", label: "Markdown" }, { id: "json", label: "JSON" }]} />
              <button className="btn-ghost !py-1.5" onClick={copy} disabled={!result} aria-label="Copy result"><ClipboardCopy size={14} /></button>
              <a className={`btn-ghost !py-1.5 ${!result ? "pointer-events-none opacity-40" : ""}`} href={api.downloadUrl(e.id, "md")} download><Download size={14} /> .md</a>
              <a className={`btn-ghost !py-1.5 ${!result ? "pointer-events-none opacity-40" : ""}`} href={api.downloadUrl(e.id, "json")} download><Download size={14} /> .json</a>
            </div>}>
            {!result ? <div className="text-sm text-mute">No final output was produced.</div> : view === "rendered" ? (
              <div className="space-y-4 animate-fadeUp"><Markdown text={result.markdown} />
                {result.charts?.length > 0 && <div className="grid md:grid-cols-2 gap-3">{result.charts.map((c: Json, i: number) => <ChartView key={i} c={c} />)}</div>}</div>
            ) : (
              <pre className="max-h-[640px] overflow-auto rounded-lg border border-ink-600 bg-ink-900 p-3 text-[12px] text-lav-200 font-mono whitespace-pre-wrap">{view === "json" ? JSON.stringify(result.json, null, 2) : result.markdown}</pre>
            )}
          </Panel>
          <div className="space-y-4">
            <Panel title="Validation" icon={ShieldCheck}>
              {(e.validations ?? []).length === 0 ? <span className="text-sm text-mute">No validators ran.</span> : e.validations!.map((v, i) => (
                <div key={i} className="py-2 border-b border-ink-700 last:border-0">
                  <div className="flex items-center justify-between gap-2"><span className="mono text-lav-200 truncate">{v.node}</span>
                    <Chip className={v.result === "passed" ? "border-ok/30 text-ok bg-ok/10" : "border-bad/30 text-bad bg-bad/10"}>{v.result} {v.score != null ? v.score.toFixed(2) : ""}</Chip></div>
                  <div className="text-[12px] text-mute mt-1">{v.explanation}</div>
                </div>
              ))}
              <p className="text-[11px] text-mute-dim mt-2">Validation scores come from validator nodes. Overall confidence ({r.confidence_state}) is derived from the effective (non-superseded) validations; no model-reported confidence was available.</p>
            </Panel>
            {(e.replans?.length ?? 0) > 0 && (
              <Panel title="Replanning explanation" icon={Workflow}>
                {e.replans!.map((p) => <div key={p.id} className="text-[12.5px] text-lav-200 py-1.5 border-b border-ink-700 last:border-0"><span className="chip border-warn/40 text-warn mr-1.5">{p.action.replace(/_/g, " ")}</span>{p.reason}</div>)}
              </Panel>
            )}
          </div>
        </div>
      )}

      {tab === "trace" && (
        <Panel title="Execution trace" icon={ListTree} bodyClass="p-0" actions={trace.data?.redacted ? <Chip className="border-warn/40 text-warn">sensitive · inputs redacted</Chip> : undefined}>
          <div className="overflow-x-auto">
            <table className="w-full table-clean" data-testid="trace-table">
              <thead><tr><th /><th>Operation</th><th>Component</th><th>Status</th><th>Duration</th><th>Tokens</th><th>Validation</th></tr></thead>
              <tbody>
                {(trace.data?.nodes ?? []).map((n: Json) => {
                  const isOpen = open === n.key;
                  const tok = n.telemetry.reduce((s: number, tt: Json) => s + (tt.input_tokens ?? 0) + (tt.output_tokens ?? 0), 0);
                  return (
                    <Fragment key={n.key}>
                      <tr className="hover:bg-ink-750/50 cursor-pointer" onClick={() => setOpen(isOpen ? null : n.key)}>
                        <td className="w-6 text-mute">{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td>
                        <td><div className="text-lav-50">{n.name}{n.added_by_replan && <span className="chip border-warn/40 text-warn ml-1.5">replan</span>}</div><div className="mono text-mute-dim">{n.key}</div></td>
                        <td><div className="mono text-lav-200">{n.component.model_name}</div><ModeBadge mode={n.processing_mode ?? (n.component.model_type === "llm" ? "llm" : "deterministic")} /></td>
                        <td><NodeStatus status={n.status} />{n.attempts > 1 && <span className="mono text-warn ml-1">×{n.attempts}</span>}</td>
                        <td className="font-mono text-[12px]">{ms(n.duration_ms)}</td>
                        <td className="font-mono text-[12px]">{tok ? num(tok) : "—"}</td>
                        <td>{n.validation ? <Chip className={n.validation.result === "passed" ? "border-ok/30 text-ok bg-ok/10" : "border-bad/30 text-bad bg-bad/10"}>{n.validation.result} {n.validation.score?.toFixed(2)}</Chip> : <span className="text-mute-dim">—</span>}</td>
                      </tr>
                      {isOpen && (
                        <tr><td colSpan={7} className="bg-ink-850">
                          <div className="grid md:grid-cols-2 gap-4 py-1">
                            <div>
                              <KV k="Input summary" v={n.input_summary ?? "—"} mono />
                              <KV k="Output summary" v={n.output_summary ?? "—"} mono />
                              {n.error_message && <KV k="Error" v={<span className="text-bad">{n.error_message}</span>} />}
                              {n.validation && <KV k="Validation" v={n.validation.explanation} />}
                              <KV k="Why this component" v={n.config.selection_reason ?? "added by replanning"} />
                            </div>
                            <div>
                              <div className="label mb-1">Attempts (telemetry)</div>
                              {n.telemetry.map((tt: Json, i: number) => (
                                <div key={i} className="mono text-[11.5px] text-lav-200 py-0.5">#{tt.attempt} {tt.success ? "ok" : "failed"} · {ms(tt.duration_ms)} · {tt.input_tokens ?? "—"}/{tt.output_tokens ?? "—"} tok ({tt.token_source ?? "n/a"}) · {tt.cost_basis}</div>
                              ))}
                            </div>
                          </div>
                        </td></tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {tab === "explain" && x && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Panel title="Why was this strategy selected?" icon={Brain}><p className="text-[13px] text-lav-200 leading-relaxed">{x.why_strategy}</p></Panel>
          <Panel title="What limitations affected the result?" icon={ShieldCheck}>
            <ul className="space-y-1.5 text-[13px] text-lav-200 list-disc pl-4">{x.limitations.map((l: string) => <li key={l}>{l}</li>)}</ul>
          </Panel>
          <Panel title="Why were these models / components used?" icon={Network} bodyClass="p-0">
            <div className="max-h-[360px] overflow-y-auto">
              <table className="w-full table-clean"><tbody>{x.why_models.map((m: Json) => (
                <tr key={m.node}><td className="w-[38%]"><div className="text-lav-50 text-[12.5px]">{m.name}</div><div className="mono text-mute-dim">{m.component}</div></td><td className="text-[12px] text-mute">{m.reason}{m.replanned && <span className="chip border-warn/40 text-warn ml-1">replan</span>}</td></tr>
              ))}</tbody></table>
            </div>
          </Panel>
          <Panel title="Why were these operations necessary?" icon={ListTree} bodyClass="p-0">
            <div className="max-h-[360px] overflow-y-auto">
              <table className="w-full table-clean"><tbody>{x.why_operations.map((o: Json) => (
                <tr key={o.node}><td className="w-[38%] text-[12.5px] text-lav-50">{o.name}</td><td className="text-[12px] text-mute">{o.rationale}</td></tr>
              ))}</tbody></table>
            </div>
          </Panel>
          <Panel title="Why did nodes fail?" icon={Workflow}>
            {x.why_failures.length === 0 ? <span className="text-sm text-mute">No node failed.</span> : x.why_failures.map((f: Json) => (
              <div key={f.node} className="text-[12.5px] py-1.5 border-b border-ink-700 last:border-0"><span className="text-lav-50">{f.name}</span> <span className="text-mute">({f.status})</span><div className="mono text-bad mt-0.5 break-words">{f.error}</div></div>
            ))}
          </Panel>
          <Panel title="Why did NeuroRoute replan?" icon={Workflow}>
            {x.why_replanning.length === 0 ? <span className="text-sm text-mute">No replanning was needed.</span> : x.why_replanning.map((p: Json, i: number) => (
              <div key={i} className="text-[12.5px] py-1.5 border-b border-ink-700 last:border-0"><span className="chip border-warn/40 text-warn mr-1.5">{p.action.replace(/_/g, " ")}</span><span className="text-lav-200">{p.reason}</span>
                <div className="mono text-mute-dim mt-0.5">{p.original} → {p.replacement} · new: {p.new_nodes.join(", ")}</div></div>
            ))}
          </Panel>
        </div>
      )}
    </div>
  );
}
