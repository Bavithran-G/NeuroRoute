import { FileText, FlaskConical, Loader2, Paperclip, Send, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Notice, PageHeader, Panel } from "../components/shared/ui";
import { api } from "../services/api";
import { useUI } from "../stores/ui";

const DEMO = "Analyze an uploaded research paper, extract its main contributions, identify limitations, retrieve supporting evidence from the document, validate the findings and generate a structured research report.";
const EXAMPLES = [
  { text: DEMO, sample: "synthetic_raga_paper.pdf", tag: "Demo · research paper" },
  { text: "Analyze this dataset, identify trends and anomalies and generate visualizations.", sample: "synthetic_product_metrics.csv", tag: "Data analysis" },
  { text: "Extract the dataset size, accuracy and number of vocalists from this paper and validate them.", sample: "synthetic_raga_paper.pdf", tag: "Extraction" },
  { text: "Identify the limitations and future work of the attached paper, with evidence.", sample: "synthetic_raga_paper.pdf", tag: "Critique" },
  { text: "Calculate (1250 * 1.18) / 3 + 2**10 - 7.5", sample: null, tag: "Computation" },
  { text: "Compare REST versus GraphQL for a mobile backend.", sample: null, tag: "Open-ended" },
];

export default function NewRequest() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const { defaults, toast, setLastRequest } = useUI();
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [sample, setSample] = useState<string | null>(null);
  const [outputReq, setOutputReq] = useState("");
  const [quality, setQuality] = useState(defaults.quality);
  const [privacy, setPrivacy] = useState(defaults.privacy);
  const [format, setFormat] = useState(defaults.output_format);
  const [budget, setBudget] = useState("");
  const [latency, setLatency] = useState("");
  const [busy, setBusy] = useState<null | "submit" | "understand">(null);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (params.get("demo")) {
      setText(DEMO);
      setSample("synthetic_raga_paper.pdf");
    }
  }, [params]);

  const addFiles = (list: FileList | null) => {
    if (!list) return;
    const ok = Array.from(list).filter((f) => /\.(pdf|txt|md|csv)$/i.test(f.name));
    if (ok.length < list.length) toast("error", "Only PDF, TXT, MD and CSV files are supported.");
    setFiles((f) => [...f, ...ok].slice(0, 5));
  };

  const submit = async () => {
    setError(null);
    if (text.trim().length < 5) return setError("Describe the computational task (at least a few words).");
    const fd = new FormData();
    fd.append("request_text", text.trim());
    if (outputReq.trim()) fd.append("output_requirements", outputReq.trim());
    fd.append("preferences", JSON.stringify({ quality, privacy, output_format: format, max_budget_usd: budget ? Number(budget) : null, max_latency_s: latency ? Number(latency) : null }));
    files.forEach((f) => fd.append("files", f));
    if (sample) fd.append("sample", sample);
    try {
      setBusy("submit");
      const r = await api.createRequest(fd);
      setBusy("understand");
      await api.understand(r.id);
      setLastRequest(r.id);
      nav(`/requests/${r.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(null);
    }
  };

  return (
    <div className="max-w-5xl">
      <PageHeader eyebrow="Stage 1 · Request" title="New computational request" subtitle="Describe what you need in natural language. No model settings are required — NeuroRoute interprets the task and plans it." />
      <div className="grid lg:grid-cols-[1fr_300px] gap-4">
        <Panel bodyClass="p-0">
          <div className="p-4">
            <label htmlFor="req" className="label">Request</label>
            <textarea id="req" value={text} onChange={(e) => setText(e.target.value)} rows={7} placeholder="e.g. Analyze this paper, identify its limitations and validate the findings against the text…"
              className="input mt-1.5 resize-y text-[14.5px] leading-relaxed min-h-[150px]" onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit(); }} />
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <input ref={fileRef} type="file" multiple accept=".pdf,.txt,.md,.csv" className="hidden" onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} data-testid="file-input" />
              <button className="btn-ghost" onClick={() => fileRef.current?.click()}><Paperclip size={14} /> Attach files</button>
              {files.map((f, i) => (
                <span key={i} className="chip border-ink-500 bg-ink-700 text-lav-200 py-1"><FileText size={11} />{f.name}
                  <button aria-label={`Remove ${f.name}`} onClick={() => setFiles(files.filter((_, j) => j !== i))}><X size={11} /></button></span>
              ))}
              {sample && (
                <span className="chip border-info/40 bg-info/5 text-info py-1"><FlaskConical size={11} />{sample} · synthetic sample
                  <button aria-label="Remove sample" onClick={() => setSample(null)}><X size={11} /></button></span>
              )}
            </div>
            <div className="mt-4">
              <label htmlFor="outreq" className="label">Output requirements (optional)</label>
              <input id="outreq" value={outputReq} onChange={(e) => setOutputReq(e.target.value)} className="input mt-1.5" placeholder="e.g. cite the evidence for every finding" />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-600 px-4 py-3">
            <span className="text-[12px] text-mute-dim">PDF · TXT · MD · CSV up to 15 MB · ⌘/Ctrl + Enter to submit</span>
            <button className="btn-primary" onClick={submit} disabled={!!busy}>
              {busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
              {busy === "submit" ? "Uploading…" : busy === "understand" ? "Understanding request…" : "Submit request"}
            </button>
          </div>
          {error && <div className="px-4 pb-4"><Notice kind="bad">{error}</Notice></div>}
        </Panel>
        <Panel title="Execution preferences" bodyClass="p-4 space-y-3">
          <div>
            <label className="label" htmlFor="q">Quality requirement</label>
            <select id="q" className="input mt-1" value={quality} onChange={(e) => setQuality(e.target.value)}>
              <option value="fast">Fast / economical</option><option value="balanced">Balanced</option><option value="high">High quality</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="p">Privacy</label>
            <select id="p" className="input mt-1" value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
              <option value="standard">Standard</option><option value="sensitive">Sensitive (no cloud models, redacted trace)</option><option value="local_only">Local only</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="f">Output format</label>
            <select id="f" className="input mt-1" value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="markdown">Markdown report</option><option value="json">JSON</option><option value="table">Table</option>
            </select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div><label className="label" htmlFor="b">Budget (USD)</label><input id="b" type="number" min={0} step="0.01" className="input mt-1" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="none" /></div>
            <div><label className="label" htmlFor="l">Max latency (s)</label><input id="l" type="number" min={1} className="input mt-1" value={latency} onChange={(e) => setLatency(e.target.value)} placeholder="none" /></div>
          </div>
          <p className="text-[11.5px] text-mute-dim">All optional. Constraints filter and rank strategies; they never auto-execute anything.</p>
        </Panel>
      </div>
      <div className="mt-6">
        <div className="label mb-2 flex items-center gap-1.5"><Sparkles size={12} className="text-violet-soft" /> Example requests</div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {EXAMPLES.map((ex) => (
            <button key={ex.text} onClick={() => { setText(ex.text); setSample(ex.sample); setFiles([]); }}
              className="panel text-left p-3 hover:border-violet/50 transition-colors group">
              <div className="flex items-center justify-between"><span className="label text-violet-soft/80">{ex.tag}</span>
                {ex.sample && <span className="text-[10.5px] text-info">+ synthetic sample</span>}</div>
              <div className="text-[13px] text-lav-200 mt-1 line-clamp-3 group-hover:text-lav-50">{ex.text}</div>
            </button>
          ))}
        </div>
        <p className="text-[11.5px] text-mute-dim mt-2">Sample files are synthetic documents written for this demo — they describe no real study.</p>
      </div>
    </div>
  );
}
