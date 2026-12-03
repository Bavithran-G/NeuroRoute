import { Activity, BarChart3, CheckCircle2, Clock, Coins, Cpu, Filter, RotateCcw, Workflow } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Empty, ErrorBox, PageHeader, Panel, SkeletonPage, Stat } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { ms, num, pct, usd } from "../utils/format";
import { STRATEGY_ACCENT } from "../utils/meta";

const tip = { background: "#19152A", border: "1px solid #29233B", borderRadius: 8, fontSize: 12, color: "#F5F3FF" };
const STATUS_COLOR: Record<string, string> = { completed: "#34D399", completed_with_warnings: "#FBBF24", failed: "#F87171", cancelled: "#6F6984", running: "#8B5CF6" };

export default function Analytics() {
  const [f, setF] = useState({ date_from: "", date_to: "", strategy: "", model: "", status: "" });
  const [applied, setApplied] = useState(f);
  const key = JSON.stringify(applied);
  const filters = useMemo(() => Object.fromEntries(Object.entries(applied).map(([k, v]) => [k, v ? (k.startsWith("date") ? (k === "date_to" ? `${v}T23:59:59` : `${v}T00:00:00`) : v) : undefined])), [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const ov = useAsync(() => api.analytics.overview(filters), [key]);
  const series = useAsync(() => api.analytics.telemetry(filters), [key]);
  const models = useAsync(() => api.analytics.models(filters), [key]);
  const strat = useAsync(() => api.analytics.strategies(filters), [key]);
  const allModels = useAsync(() => api.analytics.models(), []);

  if (ov.loading && !ov.data) return <SkeletonPage />;
  if (ov.error) return <ErrorBox error={ov.error} onRetry={() => ov.reload()} />;
  const o = ov.data!;
  const s = (series.data ?? []).map((r: any) => ({ ...r, label: `#${r.execution_id}`, seconds: r.duration_ms ? r.duration_ms / 1000 : null }));
  const statusData = Object.entries(o.status_distribution ?? {}).map(([k, v]) => ({ name: k, value: v as number }));

  return (
    <div className="space-y-4">
      <PageHeader title="Performance Analytics" subtitle="Computed exclusively from persisted execution records and node-level telemetry." />
      <Panel bodyClass="p-3">
        <div className="flex flex-wrap items-end gap-2.5 [&_input]:w-40 [&_select]:w-44">
          <Filter size={15} className="text-violet-soft mb-2" />
          <div><label className="label" htmlFor="df">From</label><input id="df" type="date" className="input mt-1 !py-1.5" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} /></div>
          <div><label className="label" htmlFor="dt">To</label><input id="dt" type="date" className="input mt-1 !py-1.5" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} /></div>
          <div><label className="label" htmlFor="fs">Strategy</label>
            <select id="fs" className="input mt-1 !py-1.5" value={f.strategy} onChange={(e) => setF({ ...f, strategy: e.target.value })}>
              <option value="">All</option>{["balanced", "high_accuracy", "cost_efficient", "local_private", "exact"].map((x) => <option key={x} value={x}>{x.replace(/_/g, " ")}</option>)}
            </select></div>
          <div><label className="label" htmlFor="fm">Model / component</label>
            <select id="fm" className="input mt-1 !py-1.5" value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })}>
              <option value="">All</option>{(allModels.data ?? []).map((m) => <option key={m.model} value={m.model}>{m.model}</option>)}
            </select></div>
          <div><label className="label" htmlFor="fst">Status</label>
            <select id="fst" className="input mt-1 !py-1.5" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
              <option value="">All</option>{["completed", "completed_with_warnings", "failed", "cancelled"].map((x) => <option key={x} value={x}>{x.replace(/_/g, " ")}</option>)}
            </select></div>
          <button className="btn-primary !py-1.5" onClick={() => setApplied(f)}>Apply</button>
          <button className="btn-ghost !py-1.5" onClick={() => { const e = { date_from: "", date_to: "", strategy: "", model: "", status: "" }; setF(e); setApplied(e); }}><RotateCcw size={13} /> Reset</button>
        </div>
      </Panel>

      {o.total_executions === 0 ? (
        <Panel><Empty icon={BarChart3} title="No executions match these filters" action={<Link to="/new" className="btn-primary">New request</Link>}>Analytics appear once executions are recorded.</Empty></Panel>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
            <Stat label="Executions" numeric={o.total_executions} icon={Activity} />
            <Stat label="Success rate" value={pct(o.success_rate)} icon={CheckCircle2} tone="ok" sub={`${o.successful_executions} clean · ${o.completed_with_warnings} with warnings`} />
            <Stat label="Avg latency" numeric={o.avg_execution_ms} format={(v) => ms(v)} icon={Clock} sub="measured" />
            <Stat label="Avg tokens / run" numeric={o.avg_tokens_per_execution} format={(v) => num(v)} icon={Cpu} sub="local counts + provider-reported" />
            <Stat label="Actual cost" value={usd(o.actual_cost_usd, o.actual_cost_usd !== null)} icon={Coins} sub={`estimated ${usd(o.estimated_cost_usd)} · local = $0`} />
            <Stat label="Replanning" numeric={o.replanning_events} icon={Workflow} tone={o.replanning_events ? "warn" : "default"} sub={`in ${o.executions_with_replanning} executions`} />
          </div>
          <div className="grid lg:grid-cols-2 gap-4">
            <Panel title="Execution latency (measured)">
              <ResponsiveContainer width="100%" height={230}>
                <LineChart data={s}><CartesianGrid stroke="#211B36" /><XAxis dataKey="label" stroke="#4A4560" fontSize={10} /><YAxis stroke="#4A4560" fontSize={10} unit="s" /><Tooltip contentStyle={tip} formatter={(v: number) => `${v?.toFixed(3)} s`} />
                  <Line dataKey="seconds" stroke="#A78BFA" strokeWidth={2} dot={{ r: 2.5, fill: "#8B5CF6" }} /></LineChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Token usage per execution">
              <ResponsiveContainer width="100%" height={230}>
                <BarChart data={s}><CartesianGrid stroke="#211B36" /><XAxis dataKey="label" stroke="#4A4560" fontSize={10} /><YAxis stroke="#4A4560" fontSize={10} /><Tooltip contentStyle={tip} cursor={{ fill: "rgba(139,92,246,.08)" }} />
                  <Bar dataKey="tokens" radius={[3, 3, 0, 0]}>{s.map((r: any) => <Cell key={r.execution_id} fill={STRATEGY_ACCENT[r.strategy_type] ?? "#8B5CF6"} />)}</Bar></BarChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Estimated vs actual cost (USD)">
              <ResponsiveContainer width="100%" height={210}>
                <BarChart data={s}><CartesianGrid stroke="#211B36" /><XAxis dataKey="label" stroke="#4A4560" fontSize={10} /><YAxis stroke="#4A4560" fontSize={10} /><Tooltip contentStyle={tip} /><Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="estimated_cost" name="estimated" fill="#6D28D9" /><Bar dataKey="actual_cost" name="actual" fill="#67E8F9" /></BarChart>
              </ResponsiveContainer>
              <p className="text-[11.5px] text-mute-dim">All-zero bars are accurate: only local components ran, which incur no provider cost.</p>
            </Panel>
            <Panel title="Execution status">
              <div className="flex items-center gap-4">
                <ResponsiveContainer width="55%" height={210}>
                  <PieChart><Pie data={statusData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={2} stroke="none">
                    {statusData.map((d) => <Cell key={d.name} fill={STATUS_COLOR[d.name] ?? "#8B5CF6"} />)}</Pie><Tooltip contentStyle={tip} /></PieChart>
                </ResponsiveContainer>
                <ul className="text-[12.5px] space-y-1.5">{statusData.map((d) => <li key={d.name} className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: STATUS_COLOR[d.name] }} />{d.name.replace(/_/g, " ")} <span className="font-mono text-mute">{d.value}</span></li>)}</ul>
              </div>
            </Panel>
          </div>
          <div className="grid lg:grid-cols-3 gap-4">
            <Panel title="Model / component usage" bodyClass="p-0" className="lg:col-span-2">
              <div className="overflow-x-auto max-h-[340px]">
                <table className="w-full table-clean"><thead><tr><th>Component</th><th>Provider</th><th>Mode</th><th>Calls</th><th>Failures</th><th>Avg duration</th><th>Tokens</th></tr></thead>
                  <tbody>{(models.data ?? []).map((m) => (
                    <tr key={m.model}><td className="mono text-lav-50">{m.model}</td><td className="text-mute text-[12px]">{m.provider}</td><td className="text-[12px]">{m.mode}</td><td className="font-mono">{m.calls}</td>
                      <td className={`font-mono ${m.failures ? "text-bad" : ""}`}>{m.failures}</td><td className="font-mono text-[12px]">{ms(m.avg_ms)}</td><td className="font-mono text-[12px]">{num(m.tokens)}</td></tr>
                  ))}</tbody></table>
              </div>
            </Panel>
            <Panel title="Node failures & retries">
              {(strat.data?.node_failures ?? []).length === 0 && (strat.data?.node_retries ?? []).length === 0 ? <span className="text-sm text-mute">No node failures recorded.</span> : (
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={[...(strat.data?.node_failures ?? []).map((x: any) => ({ op: x.operator, failures: x.failures, retries: 0 })), ...(strat.data?.node_retries ?? []).map((x: any) => ({ op: x.operator, failures: 0, retries: x.retries }))]} layout="vertical">
                    <XAxis type="number" allowDecimals={false} stroke="#4A4560" fontSize={10} /><YAxis type="category" dataKey="op" stroke="#A6A1B5" fontSize={10.5} width={110} /><Tooltip contentStyle={tip} /><Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="failures" stackId="a" fill="#F87171" /><Bar dataKey="retries" stackId="a" fill="#FBBF24" />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </Panel>
          </div>
          <Panel title="Strategy comparison (measured)" bodyClass="p-0">
            <table className="w-full table-clean"><thead><tr><th>Strategy type</th><th>Runs</th><th>Success rate</th><th>Avg duration</th><th>Replanning events</th><th>Replans / run</th></tr></thead>
              <tbody>{(strat.data?.strategies ?? []).map((x: any) => (
                <tr key={x.strategy_type}><td className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: STRATEGY_ACCENT[x.strategy_type] }} />{x.strategy_type.replace(/_/g, " ")}</td><td className="font-mono">{x.runs}</td>
                  <td className="font-mono">{pct(x.success_rate)}</td><td className="font-mono">{ms(x.avg_ms)}</td><td className="font-mono">{x.replans}</td><td className="font-mono">{(x.replans / x.runs).toFixed(2)}</td></tr>
              ))}</tbody></table>
          </Panel>
        </>
      )}
    </div>
  );
}
