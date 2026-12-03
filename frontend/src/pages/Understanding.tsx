import { ArrowRight, Brain, CheckCircle2, CircleSlash, FileText, GitCompareArrows, ListChecks, Loader2, Target } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Chip, ErrorBox, KV, Notice, PageHeader, Panel, SkeletonPage } from "../components/shared/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useUI } from "../stores/ui";
import { num, title } from "../utils/format";

export default function Understanding() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const { toast, setLastRequest } = useUI();
  const { data: req, error, loading, reload } = useAsync(() => api.getRequest(id), [id]);
  const [busy, setBusy] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);

  if (loading && !req) return <SkeletonPage />;
  if (error || !req) return <ErrorBox error={error ?? "not found"} onRetry={() => reload()} />;
  const it = req.structured_interpretation;

  const generate = async () => {
    setBusy(true);
    setGenError(null);
    try {
      await api.generate(id);
      setLastRequest(id);
      toast("success", "Strategies generated");
      nav(`/requests/${id}/strategies`);
    } catch (e) {
      setGenError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const reinterpret = async () => {
    setBusy(true);
    try {
      await api.understand(id);
      await reload(true);
    } finally {
      setBusy(false);
    }
  };

  if (!it) {
    return (
      <Panel><div className="flex items-center justify-between"><span className="text-sm text-mute">This request has not been interpreted yet.</span>
        <button className="btn-primary" onClick={reinterpret} disabled={busy}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Brain size={14} />} Understand request</button></div></Panel>
    );
  }
  const scores = Object.entries(it.category_scores).slice(0, 5);

  return (
    <div className="space-y-4">
      <PageHeader eyebrow={`Stage 2 · Request understanding · request #${req.id}`} title={it.primary_objective}
        subtitle={<span className="italic">“{req.original_request}”</span>}
        actions={<>
          {(req.strategy_count ?? 0) > 0 && <Link to={`/requests/${id}/strategies`} className="btn-ghost"><GitCompareArrows size={15} /> View strategies</Link>}
          <button className="btn-primary" onClick={generate} disabled={busy || it.blocking_issues.length > 0}>
            {busy ? <Loader2 size={15} className="animate-spin" /> : <GitCompareArrows size={15} />} {busy ? "Composing strategies…" : (req.strategy_count ?? 0) > 0 ? "Regenerate strategies" : "Generate strategies"}
          </button>
        </>} />
      {it.blocking_issues.map((b) => <Notice key={b} kind="bad">{b} <Link to="/new" className="underline ml-1">New request</Link></Notice>)}
      {genError && <Notice kind="bad">{genError}</Notice>}
      {it.warnings.map((w) => <Notice key={w} kind="warn">{w}</Notice>)}

      <div className="grid lg:grid-cols-3 gap-4">
        <Panel title="Interpretation" icon={Target}>
          <KV k="Task category" v={<Chip className="border-violet/40 text-violet-soft bg-violet/10">{title(it.task_category)}</Chip>} />
          <KV k="Expected output" v={it.expected_output} />
          <KV k="Complexity" v={<span title={it.complexity_basis}>{title(it.complexity)}</span>} />
          <KV k="Input size" v={`${num(it.input_token_count)} tokens (local count)`} mono />
          <KV k="Method" v={<span className="text-[11.5px] text-mute">{it.interpretation_method}</span>} />
          <div className="mt-3">
            <div className="label mb-1.5">Classifier rule-match scores</div>
            {scores.map(([k, v]) => (
              <div key={k} className="flex items-center gap-2 text-[12px] py-0.5">
                <span className="w-40 text-mute truncate">{title(k)}</span>
                <div className="flex-1 h-1.5 rounded bg-ink-700 overflow-hidden"><div className="h-full bg-gradient-to-r from-violet-deep to-violet-soft" style={{ width: `${v * 100}%` }} /></div>
                <span className="font-mono text-mute-dim w-10 text-right">{v.toFixed(2)}</span>
              </div>
            ))}
            <p className="text-[11px] text-mute-dim mt-1">{it.classifier_basis}. Normalised rule scores, not probabilities.</p>
          </div>
        </Panel>

        <Panel title="Identified processing steps" icon={ListChecks} className="lg:col-span-2">
          <ol className="relative space-y-2.5">
            {it.steps.map((s, i) => (
              <li key={s.id} className="flex gap-3 animate-fadeUp" style={{ animationDelay: `${i * 40}ms` }}>
                <div className="flex flex-col items-center">
                  <span className="h-6 w-6 rounded-full border border-violet/40 bg-violet/10 grid place-items-center text-[11px] font-mono text-violet-soft">{i + 1}</span>
                  {i < it.steps.length - 1 && <span className="w-px flex-1 bg-ink-600 mt-1" />}
                </div>
                <div className="pb-1 min-w-0">
                  <div className="text-[13.5px] text-lav-50 font-medium">{s.name} <span className="mono text-mute-dim ml-1">{s.capability}</span></div>
                  <div className="text-[12.5px] text-mute">{s.rationale}{s.depends_on.length > 0 && <span className="text-mute-dim"> · after {s.depends_on.join(", ")}</span>}</div>
                </div>
              </li>
            ))}
          </ol>
        </Panel>
      </div>

      <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
        <Panel title="Requested aspects">
          <div className="flex flex-wrap gap-1.5">{it.aspects.length ? it.aspects.map((a) => <Chip key={a}>{title(a)}</Chip>) : <span className="text-sm text-mute">None specific</span>}</div>
        </Panel>
        <Panel title="Required capabilities">
          <div className="flex flex-wrap gap-1.5">{it.required_capabilities.map((c) => <Chip key={c} className="border-ink-500 text-lav-200 bg-ink-700/50 font-mono">{c}</Chip>)}</div>
          {it.unavailable_capabilities.map((u) => (
            <div key={u.capability} className="mt-2 text-[12px] flex gap-1.5"><CircleSlash size={13} className="text-warn shrink-0 mt-0.5" /><span><span className="font-mono text-warn">{u.capability}</span> unavailable — {u.impact}</span></div>
          ))}
        </Panel>
        <Panel title="Inputs">
          {it.inputs_detected.length ? it.inputs_detected.map((d) => (
            <div key={d.name} className="flex items-start gap-2 text-[12.5px] py-1"><FileText size={13} className="text-violet-soft mt-0.5" />
              <div className="min-w-0"><div className="truncate text-lav-50">{d.name}</div><div className="text-mute-dim">{d.kind} · {num(d.size_bytes / 1024)} KB{d.local_token_count ? ` · ${num(d.local_token_count)} tokens` : ""}{d.is_sample ? " · synthetic sample" : ""}</div></div></div>
          )) : <div className="text-sm text-mute">Request text only</div>}
        </Panel>
        <Panel title="Constraints & validation">
          <KV k="Quality" v={it.constraints.quality} />
          <KV k="Privacy" v={it.constraints.privacy} />
          <KV k="Budget" v={it.constraints.max_budget_usd ?? "none"} />
          <KV k="Max latency" v={it.constraints.max_latency_s ? `${it.constraints.max_latency_s}s` : "none"} />
          <div className="mt-2 space-y-1">{it.validation_requirements.map((v) => <div key={v} className="text-[12px] flex gap-1.5 text-lav-200"><CheckCircle2 size={13} className="text-ok mt-0.5" />{v}</div>)}</div>
        </Panel>
      </div>
      <div className="flex justify-end">
        <button className="btn-primary" onClick={generate} disabled={busy || it.blocking_issues.length > 0}>Continue to strategy generation <ArrowRight size={15} /></button>
      </div>
    </div>
  );
}
