import { Activity, ArrowRight, CheckCircle2, Clock, Coins, Cpu, PlusCircle, Sparkles, Workflow } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Logo } from "../components/layout/Layout";
import { Confidence, Empty, ErrorBox, ExecStatus, Panel, SkeletonPage, Stat } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { ago, ms, num, usd } from "../utils/format";
import { STRATEGY_ACCENT } from "../utils/meta";

const tooltipStyle = { background: "#19152A", border: "1px solid #29233B", borderRadius: 8, fontSize: 12, color: "#F5F3FF" };

function OrchestrationGlyph() {
  const stages = ["Understand", "Discover", "Strategise", "Compare", "Approve", "Execute", "Validate", "Adapt"];
  return (
    <div className="relative overflow-x-auto">
      <svg viewBox="0 0 860 92" className="w-full min-w-[640px]" aria-label="Orchestration pipeline">
        <defs>
          <linearGradient id="ov-line" x1="0" x2="1"><stop stopColor="#6D28D9" /><stop offset=".5" stopColor="#A78BFA" /><stop offset="1" stopColor="#6D28D9" /></linearGradient>
        </defs>
        <path d="M30 40 H830" stroke="url(#ov-line)" strokeWidth="1.5" strokeDasharray="4 5">
          <animate attributeName="stroke-dashoffset" from="18" to="0" dur="1.3s" repeatCount="indefinite" />
        </path>
        <path d="M640 40 C 700 -4, 760 -4, 805 40" stroke="#FBBF24" strokeOpacity=".5" strokeWidth="1.2" fill="none" strokeDasharray="3 4" />
        {stages.map((s, i) => {
          const x = 30 + i * 114;
          return (
            <g key={s}>
              <circle cx={x} cy={40} r={i === 5 ? 8 : 6} fill={i === 5 ? "#8B5CF6" : "#19152A"} stroke="#A78BFA" strokeWidth="1.5">
                {i === 5 && <animate attributeName="r" values="7;9;7" dur="1.6s" repeatCount="indefinite" />}
              </circle>
              <text x={x} y={72} textAnchor="middle" fontSize="11" fill="#A6A1B5" fontFamily="Inter, ui-sans-serif, system-ui, sans-serif">{s}</text>
            </g>
          );
        })}
        <text x="722" y="12" textAnchor="middle" fontSize="9.5" fill="#FBBF24" fillOpacity=".8" fontFamily="JetBrains Mono, ui-monospace, monospace">replan loop</text>
      </svg>
    </div>
  );
}

export default function Overview() {
  const ov = useAsync(() => api.analytics.overview(), []);
  const ex = useAsync(() => api.listExecutions(), []);
  if (ov.loading && !ov.data) return <SkeletonPage />;
  if (ov.error) return <ErrorBox error={ov.error} onRetry={() => ov.reload()} />;
  const o = ov.data!;
  const recent = (ex.data ?? []).slice(0, 7);
  const stratData = Object.entries(o.strategy_distribution ?? {}).map(([k, v]) => ({ name: k.replace(/_/g, " "), key: k, runs: v as number }));
  const modelData = Object.entries(o.model_usage ?? {}).map(([k, v]) => ({ name: k, calls: v as number })).sort((a, b) => b.calls - a.calls).slice(0, 8);

  return (
    <div className="space-y-5">
      <section className="panel relative overflow-hidden p-5 md:p-6 animate-fadeUp">
        <div className="absolute -right-24 -top-24 h-72 w-72 rounded-full bg-violet/20 blur-3xl pointer-events-none" />
        <div className="relative flex flex-wrap items-center gap-5 justify-between">
          <div className="flex items-start gap-4 min-w-0">
            <Logo size={48} animated />
            <div className="min-w-0">
              <div className="label text-violet-soft/80">Adaptive Intelligence Orchestration Engine</div>
              <h1 className="text-[22px] font-semibold tracking-tight mt-0.5">Design, execute and optimise how intelligence works.</h1>
              <p className="text-sm text-mute mt-1 max-w-2xl">Describe a computational task. NeuroRoute interprets it, composes alternative execution strategies from the components it can verify, lets you compare and approve one, then executes it as a live graph that validates and adapts.</p>
            </div>
          </div>
          <Link to="/new" className="btn-primary"><PlusCircle size={16} /> New Request</Link>
        </div>
        <div className="relative mt-5"><OrchestrationGlyph /></div>
      </section>

      {o.total_executions === 0 ? (
        <Panel>
          <Empty icon={Sparkles} title="No executions yet" action={<Link to="/new?demo=1" className="btn-primary"><Sparkles size={15} /> Load the demo request</Link>}>
            Every figure on this page comes from persisted execution records. Run your first request — the demo pre-fills a research-paper analysis using a clearly labelled synthetic sample paper.
          </Empty>
        </Panel>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">
            <Stat label="Total executions" numeric={o.total_executions} icon={Activity} sub={`${o.cancelled_executions} cancelled · ${o.failed_executions} failed`} />
            <Stat label="Successful" numeric={o.successful_executions} icon={CheckCircle2} tone="ok" sub={`${o.completed_with_warnings} completed with warnings`} />
            <Stat label="Avg execution time" numeric={o.avg_execution_ms} format={(v) => ms(v)} icon={Clock} sub="measured, completed runs" />
            <Stat label="Tokens processed" numeric={o.total_tokens_processed} format={(v) => num(v)} icon={Cpu} sub={`${num(o.llm_tokens_provider_reported)} provider-reported LLM tokens`} />
            <Stat label="Provider cost" value={usd(o.actual_cost_usd, o.actual_cost_usd !== null)} icon={Coins} sub={`estimated ${usd(o.estimated_cost_usd)} · local compute is $0`} />
          </div>
          <div className="grid lg:grid-cols-3 gap-4">
            <Panel title="Recent executions" icon={Activity} className="lg:col-span-2" bodyClass="p-0"
              actions={<Link to="/history" className="text-[12px] text-violet-soft hover:underline inline-flex items-center gap-1">All <ArrowRight size={12} /></Link>}>
              <div className="overflow-x-auto">
                <table className="w-full table-clean">
                  <thead><tr><th>#</th><th>Strategy</th><th>Status</th><th>Confidence</th><th>Duration</th><th>When</th></tr></thead>
                  <tbody>
                    {recent.map((e) => (
                      <tr key={e.id} className="hover:bg-ink-750/50">
                        <td className="font-mono text-mute">{e.id}</td>
                        <td><Link className="hover:text-violet-soft" to={e.status === "running" || e.status === "paused" ? `/executions/${e.id}` : `/executions/${e.id}/results`}>{e.strategy_name}</Link>
                          <div className="text-[11.5px] text-mute-dim truncate max-w-[340px]">{e.request_text}</div></td>
                        <td><ExecStatus status={e.status} /></td>
                        <td><Confidence state={e.confidence_state} /></td>
                        <td className="font-mono text-[12px]">{ms(e.total_duration_ms)}</td>
                        <td className="text-mute text-[12px]">{ago(e.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
            <Panel title="Recent adaptive replanning" icon={Workflow}>
              {o.recent_replans.length === 0 ? <div className="text-sm text-mute">No replanning events recorded yet.</div> : (
                <ul className="space-y-3">
                  {o.recent_replans.map((r: any, i: number) => (
                    <li key={i} className="text-[12.5px]">
                      <div className="flex items-center gap-2"><span className="chip border-warn/40 text-warn bg-warn/5">{r.action.replace(/_/g, " ")}</span>
                        <Link to={`/executions/${r.execution_id}/results`} className="text-mute hover:text-violet-soft font-mono">exec #{r.execution_id}</Link></div>
                      <div className="text-lav-200 mt-1 line-clamp-3">{r.reason}</div>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>
          <div className="grid md:grid-cols-2 gap-4">
            <Panel title="Strategy distribution">
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={stratData} layout="vertical" margin={{ left: 20 }}>
                  <XAxis type="number" allowDecimals={false} stroke="#4A4560" fontSize={11} />
                  <YAxis type="category" dataKey="name" stroke="#A6A1B5" fontSize={11} width={110} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(139,92,246,.08)" }} />
                  <Bar dataKey="runs" radius={[0, 4, 4, 0]}>{stratData.map((d) => <Cell key={d.key} fill={STRATEGY_ACCENT[d.key] ?? "#8B5CF6"} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Component / model usage (successful node calls)">
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={modelData} layout="vertical" margin={{ left: 20 }}>
                  <XAxis type="number" allowDecimals={false} stroke="#4A4560" fontSize={11} />
                  <YAxis type="category" dataKey="name" stroke="#A6A1B5" fontSize={10.5} width={130} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(139,92,246,.08)" }} />
                  <Bar dataKey="calls" fill="#7C3AED" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
