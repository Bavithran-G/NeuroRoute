import { KeyRound, Save, SlidersHorizontal, Trash2 } from "lucide-react";
import { useState } from "react";
import { Chip, ErrorBox, KV, Notice, PageHeader, Panel, SkeletonPage } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useUI } from "../stores/ui";

export default function Settings() {
  const { data, error, loading, reload } = useAsync(() => api.settings(), []);
  const { defaults, setDefaults, toast } = useUI();
  const [d, setD] = useState(defaults);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  if (loading && !data) return <SkeletonPage />;
  if (error) return <ErrorBox error={error} onRetry={() => reload()} />;

  const clear = async () => {
    setBusy(true);
    try {
      const r = await api.clearHistory();
      toast("success", `Deleted ${r.deleted_requests} requests and ${r.deleted_executions} executions`);
      setConfirm(false);
    } catch (e) {
      toast("error", e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 max-w-4xl">
      <PageHeader title="Settings" />
      <Panel title="Default request preferences" icon={SlidersHorizontal}>
        <div className="grid sm:grid-cols-3 gap-3">
          <div><label className="label" htmlFor="sq">Quality</label><select id="sq" className="input mt-1" value={d.quality} onChange={(e) => setD({ ...d, quality: e.target.value })}><option value="fast">Fast</option><option value="balanced">Balanced</option><option value="high">High</option></select></div>
          <div><label className="label" htmlFor="sp">Privacy</label><select id="sp" className="input mt-1" value={d.privacy} onChange={(e) => setD({ ...d, privacy: e.target.value })}><option value="standard">Standard</option><option value="sensitive">Sensitive</option><option value="local_only">Local only</option></select></div>
          <div><label className="label" htmlFor="sf">Output format</label><select id="sf" className="input mt-1" value={d.output_format} onChange={(e) => setD({ ...d, output_format: e.target.value })}><option value="markdown">Markdown</option><option value="json">JSON</option><option value="table">Table</option></select></div>
        </div>
        <button className="btn-primary mt-3" onClick={() => { setDefaults(d); toast("success", "Defaults saved in this browser"); }}><Save size={14} /> Save defaults</button>
      </Panel>
      <Panel title="Provider configuration" icon={KeyRound}>
        <Notice kind="info">Credentials are read from backend environment variables (<span className="font-mono">.env</span>) and are never sent to the browser. Restart the backend after changing them.</Notice>
        <div className="mt-3">
          {data!.providers.map((p: any) => <KV key={p.provider} k={p.provider} v={<span className="flex items-center gap-2 justify-end"><span className="text-mute text-[12px]">{p.detail}</span><Chip>{p.status.replace("_", " ")}</Chip></span>} />)}
        </div>
      </Panel>
      <Panel title="Runtime limits">
        <KV k="Max upload size" v={`${data!.max_upload_mb} MB`} mono />
        <KV k="Allowed file types" v={data!.allowed_extensions.join(" ")} mono />
        <KV k="Node timeout" v={`${data!.node_timeout_s} s`} mono />
        <KV k="Max parallel nodes" v={data!.max_parallel_nodes} mono />
        <KV k="Database" v={data!.database} mono />
      </Panel>
      <Panel title="Data">
        {!confirm ? <button className="btn-danger" onClick={() => setConfirm(true)}><Trash2 size={14} /> Clear all requests and executions</button> : (
          <div className="flex flex-wrap items-center gap-2"><span className="text-sm text-lav-200">This permanently deletes every request, strategy, execution, telemetry record and uploaded file.</span>
            <button className="btn-danger" onClick={clear} disabled={busy}>Delete everything</button><button className="btn-ghost" onClick={() => setConfirm(false)}>Cancel</button></div>
        )}
      </Panel>
    </div>
  );
}
