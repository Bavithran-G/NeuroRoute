import { Boxes, Cpu, Network, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import { Chip, ErrorBox, PageHeader, Panel, SkeletonPage, Tabs } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";

const AVAIL: Record<string, string> = {
  available: "border-ok/30 text-ok bg-ok/10",
  configured: "border-info/30 text-info bg-info/10",
  fallback_only: "border-warn/30 text-warn bg-warn/10",
  unavailable: "border-bad/30 text-bad bg-bad/10",
  not_configured: "border-ink-500 text-mute bg-ink-700/50",
};

export default function Registry() {
  const health = useAsync(() => api.providerHealth(), []);
  const providers = useAsync(() => api.providers(), []);
  const caps = useAsync(() => api.capabilities(), []);
  const [tab, setTab] = useState<"components" | "capabilities">("components");
  const [kind, setKind] = useState("");
  const [testing, setTesting] = useState<string | null>(null);
  const rows = useMemo(() => (providers.data ?? []).filter((p) => !kind || p.model_type === kind), [providers.data, kind]);
  if (health.loading && !health.data) return <SkeletonPage />;
  if (health.error) return <ErrorBox error={health.error} onRetry={() => health.reload()} />;
  const h = health.data!;

  const testProv = async (prov: string) => {
    setTesting(prov);
    try {
      await api.testProvider(prov);
      health.reload();
      providers.reload();
      caps.reload();
    } finally {
      setTesting(null);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader title="Model & Capability Registry" subtitle="Only components that passed a live connection or dependency check are marked available."
        actions={<button className="btn-ghost" onClick={() => { health.reload(); providers.reload(); caps.reload(); }}><RefreshCw size={14} /> Re-check</button>} />
      <div className="grid md:grid-cols-4 gap-3">
        {h.providers.map((p: any) => (
          <div key={p.provider} className="panel p-3 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between gap-2"><span className="text-[13.5px] font-medium">{p.provider}</span><Chip className={AVAIL[p.status] || AVAIL.not_configured}>{p.status.replace("_", " ")}</Chip></div>
              <div className="text-[12px] text-mute mt-1.5">{p.detail}</div>
            </div>
            <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t border-ink-700/70">
              <div className="text-[11px] text-mute-dim font-mono">
                {p.models} model(s){p.latency_ms != null ? ` · ${p.latency_ms}ms` : ""}
              </div>
              {p.provider !== "neuroroute-local" && p.status !== "not_configured" && (
                <button
                  className="text-[11px] text-violet-soft hover:text-lav-50 font-medium disabled:opacity-50"
                  disabled={testing === p.provider}
                  onClick={() => void testProv(p.provider)}
                >
                  {testing === p.provider ? "Testing…" : "Test"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
      <Tabs value={tab} onChange={setTab} items={[{ id: "components", label: `Components (${providers.data?.length ?? 0})` }, { id: "capabilities", label: `Capabilities (${caps.data?.length ?? 0})` }]} />
      {tab === "components" ? (
        <Panel bodyClass="p-0" title={<span className="flex items-center gap-2"><Cpu size={14} className="text-violet-soft" /> Registered components</span>}
          actions={<select aria-label="Filter component type" className="input !py-1 !w-auto text-[12px]" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All types</option><option value="deterministic">Deterministic</option><option value="llm">LLM</option></select>}>
          <div className="overflow-x-auto">
            <table className="w-full table-clean" data-testid="registry-table">
              <thead><tr><th>Component</th><th>Provider</th><th>Type</th><th>Capabilities</th><th>Availability</th><th>Cost metadata</th><th>Latency metadata</th><th>Privacy</th></tr></thead>
              <tbody>{rows.map((p) => (
                <tr key={p.component_id}>
                  <td><div className="mono text-lav-50">{p.component_id}</div><div className="text-[11.5px] text-mute max-w-[280px]">{p.description}</div></td>
                  <td className="text-[12px]">{p.provider}</td>
                  <td>{p.model_type === "llm" ? <Chip className="border-violet/40 text-violet-soft bg-violet/10">LLM</Chip> : <Chip className="border-info/30 text-info bg-info/5">deterministic</Chip>}</td>
                  <td><div className="flex flex-wrap gap-1 max-w-[240px]">{p.capabilities.map((c: string) => <Chip key={c} className="border-ink-600 text-mute bg-transparent font-mono">{c}</Chip>)}</div></td>
                  <td><Chip className={AVAIL[p.availability]}>{p.availability}</Chip><div className="text-[11px] text-mute-dim mt-0.5 max-w-[200px]">{p.availability_detail}</div></td>
                  <td className="text-[11.5px] font-mono">{p.pricing.basis === "local compute" ? "$0 (local)" : p.pricing.input_per_mtok_usd != null ? `$${p.pricing.input_per_mtok_usd}/$${p.pricing.output_per_mtok_usd} per MTok` : "not configured"}</td>
                  <td className="text-[11.5px] font-mono text-mute">{p.latency_default.base_ms} ms + {p.latency_default.ms_per_1k_tokens} ms/1k tok<div className="text-mute-dim">default calibration</div></td>
                  <td className="text-[12px]">{p.privacy}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Panel>
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
          {(caps.data ?? []).map((c) => (
            <div key={c.name} className="panel p-3.5">
              <div className="flex items-center justify-between gap-2"><span className="flex items-center gap-1.5 text-[13.5px] font-medium"><Network size={13} className="text-violet-soft" />{c.name}</span><Chip className={AVAIL[c.availability]}>{c.availability.replace("_", " ")}</Chip></div>
              <div className="text-[12px] text-mute mt-1">{c.description}</div>
              <div className="text-[11px] text-mute-dim mt-1.5 font-mono">{c.category} · in: {c.input_schema.types.join(", ")} · out: {c.output_schema.types.join(", ")}</div>
              {c.note && <div className="text-[11.5px] text-warn/90 mt-1.5">{c.note}</div>}
              <div className="flex flex-wrap gap-1 mt-2">{c.usable_components.length ? c.usable_components.map((u: string) => <Chip key={u} className="border-ink-600 text-lav-200 bg-ink-750 font-mono">{u}</Chip>) : <span className="text-[11.5px] text-mute-dim flex items-center gap-1"><Boxes size={11} /> no usable component</span>}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
