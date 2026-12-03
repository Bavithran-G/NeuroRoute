import { History as HistoryIcon, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Confidence, Empty, ErrorBox, ExecStatus, PageHeader, Panel, SkeletonPage } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { ago, ms, num } from "../utils/format";

const STATUSES = ["", "completed", "completed_with_warnings", "failed", "cancelled", "running"];

export default function History() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const { data, error, loading, reload } = useAsync(() => api.listExecutions(status || undefined), [status]);
  const rows = useMemo(() => (data ?? []).filter((e) => !q || `${e.strategy_name} ${e.request_text}`.toLowerCase().includes(q.toLowerCase())), [data, q]);
  if (loading && !data) return <SkeletonPage />;
  if (error) return <ErrorBox error={error} onRetry={() => reload()} />;
  return (
    <div>
      <PageHeader title="Execution History" subtitle="Every execution is persisted with its graph, events, telemetry and results." />
      <Panel bodyClass="p-0" title={
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative"><Search size={13} className="absolute left-2.5 top-2.5 text-mute-dim" />
            <input aria-label="Search executions" className="input !pl-8 !py-1.5 w-60" placeholder="Search request or strategy" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <select aria-label="Filter by status" className="input !py-1.5 !w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s ? s.replace(/_/g, " ") : "All statuses"}</option>)}
          </select>
        </div>} actions={<span className="text-[12px] text-mute-dim">{rows.length} executions</span>}>
        {rows.length === 0 ? <Empty icon={HistoryIcon} title="No executions match" action={<Link to="/new" className="btn-primary">New request</Link>} /> : (
          <div className="overflow-x-auto">
            <table className="w-full table-clean" data-testid="history-table">
              <thead><tr><th>#</th><th>Request / strategy</th><th>Status</th><th>Confidence</th><th>Duration</th><th>Tokens</th><th>Replans</th><th>When</th><th /></tr></thead>
              <tbody>{rows.map((e) => (
                <tr key={e.id} className="hover:bg-ink-750/50">
                  <td className="font-mono text-mute">{e.id}</td>
                  <td className="max-w-[420px]"><div className="text-lav-50">{e.strategy_name}</div><div className="text-[12px] text-mute truncate">{e.request_text}</div></td>
                  <td><ExecStatus status={e.status} /></td>
                  <td><Confidence state={e.confidence_state} /></td>
                  <td className="font-mono text-[12px]">{ms(e.total_duration_ms)}</td>
                  <td className="font-mono text-[12px]">{num(e.tokens)}</td>
                  <td className="font-mono text-[12px]">{(e as any).replans ?? 0}</td>
                  <td className="text-[12px] text-mute">{ago(e.created_at)}</td>
                  <td className="whitespace-nowrap text-[12px]"><Link className="text-violet-soft hover:underline mr-3" to={`/executions/${e.id}/results`}>Results</Link><Link className="text-mute hover:text-lav-50" to={`/executions/${e.id}`}>Graph</Link></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
