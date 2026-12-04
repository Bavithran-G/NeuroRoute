import { AlertTriangle, CheckCircle2, Info, X, XCircle, type LucideIcon } from "lucide-react";
import mermaid from "mermaid";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useUI } from "../../stores/ui";
import { CONFIDENCE, EXEC_STATUS, statusMeta } from "../../utils/meta";

export function PageHeader({ title, subtitle, actions, eyebrow }: { title: string; subtitle?: ReactNode; actions?: ReactNode; eyebrow?: string }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5 animate-fadeUp">
      <div className="min-w-0">
        {eyebrow && <div className="label mb-1 text-violet-soft/80">{eyebrow}</div>}
        <h1 className="text-[20px] font-semibold tracking-tight text-lav-50">{title}</h1>
        {subtitle && <div className="text-sm text-mute mt-1 max-w-3xl">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({ title, icon: Icon, actions, children, className = "", bodyClass = "p-4" }: { title?: ReactNode; icon?: LucideIcon; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={`panel ${className}`}>
      {title && (
        <header className="flex items-center justify-between gap-2 px-4 py-2.5 border-b border-ink-600/80">
          <div className="flex items-center gap-2 h-title text-[13.5px]">
            {Icon && <Icon size={15} className="text-violet-soft" />}
            {title}
          </div>
          {actions}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function useCountUp(target: number | null | undefined, duration = 600) {
  const [v, setV] = useState(target ?? 0);
  const from = useRef(0);
  useEffect(() => {
    if (target === null || target === undefined) return;
    const start = performance.now();
    const a = from.current;
    let raf = 0;
    const step = (t: number) => {
      const p = Math.min(1, (t - start) / duration);
      const val = a + (target - a) * (1 - Math.pow(1 - p, 3));
      setV(val);
      if (p < 1) raf = requestAnimationFrame(step);
      else from.current = target;
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);
  return v;
}

export function Stat({ label, value, sub, icon: Icon, numeric, format, tone = "default" }: { label: string; value?: ReactNode; sub?: ReactNode; icon?: LucideIcon; numeric?: number | null; format?: (n: number) => string; tone?: "default" | "ok" | "warn" | "bad" }) {
  const animated = useCountUp(numeric ?? null);
  const color = { default: "text-lav-50", ok: "text-ok", warn: "text-warn", bad: "text-bad" }[tone];
  return (
    <div className="panel px-4 py-3 min-w-0">
      <div className="flex items-center justify-between">
        <span className="label">{label}</span>
        {Icon && <Icon size={14} className="text-mute-dim" />}
      </div>
      <div className={`mt-1.5 text-[22px] font-semibold tracking-tight font-mono ${color}`}>
        {numeric !== undefined && numeric !== null ? (format ? format(animated) : Math.round(animated).toLocaleString()) : value ?? "—"}
      </div>
      {sub && <div className="text-[11.5px] text-mute-dim mt-0.5 truncate">{sub}</div>}
    </div>
  );
}

export function Chip({ children, className = "", title }: { children: ReactNode; className?: string; title?: string }) {
  return <span title={title} className={`chip ${className || "border-ink-500 text-lav-200 bg-ink-700/60"}`}>{children}</span>;
}

export function ExecStatus({ status }: { status: string }) {
  return <Chip className={EXEC_STATUS[status] ?? EXEC_STATUS.created}>{status.replace(/_/g, " ")}</Chip>;
}

export function Confidence({ state }: { state?: string | null }) {
  if (!state) return null;
  return <Chip title="Overall execution confidence derived from effective validation results" className={CONFIDENCE[state] ?? CONFIDENCE.Unverified}>{state}</Chip>;
}

export function NodeStatus({ status }: { status?: string }) {
  const m = statusMeta(status);
  const Icon = m.icon;
  return (
    <span className={`inline-flex items-center gap-1 text-[11px] font-medium ${m.text}`}>
      <Icon size={12} className={status === "running" ? "animate-spin" : ""} />
      {m.label}
    </span>
  );
}

export function ModeBadge({ mode }: { mode?: string | null }) {
  if (!mode) return null;
  return mode === "llm" ? <Chip className="border-violet/40 text-violet-soft bg-violet/10">LLM</Chip> : <Chip className="border-info/30 text-info bg-info/5" title="Deterministic local component — not language-model output">deterministic</Chip>;
}

export function Empty({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6 animate-fadeUp">
      <div className="h-12 w-12 rounded-xl border border-ink-600 bg-ink-750 grid place-items-center mb-3 shadow-glow/0">
        <Icon size={20} className="text-violet-soft" />
      </div>
      <div className="h-title">{title}</div>
      {children && <div className="text-sm text-mute mt-1 max-w-md">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Skeleton({ className = "h-4 w-full" }: { className?: string }) {
  return <div className={`skeleton ${className}`} />;
}

export function SkeletonPage() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-7 w-72" />
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-20" />)}</div>
      <Skeleton className="h-72" />
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="panel border-bad/30 p-4 flex items-start gap-3">
      <XCircle className="text-bad shrink-0 mt-0.5" size={18} />
      <div className="text-sm">
        <div className="text-lav-50 font-medium">Something went wrong</div>
        <div className="text-mute mt-0.5">{error instanceof Error ? error.message : String(error)}</div>
        {onRetry && <button className="btn-ghost mt-3" onClick={onRetry}>Retry</button>}
      </div>
    </div>
  );
}

export function Notice({ kind = "info", children }: { kind?: "info" | "warn" | "bad"; children: ReactNode }) {
  const map = { info: ["border-info/25 bg-info/5 text-lav-200", Info, "text-info"], warn: ["border-warn/25 bg-warn/5 text-lav-200", AlertTriangle, "text-warn"], bad: ["border-bad/30 bg-bad/5 text-lav-200", XCircle, "text-bad"] } as const;
  const [cls, Icon, ic] = map[kind];
  return (
    <div className={`flex gap-2.5 rounded-lg border px-3 py-2 text-[13px] ${cls}`}>
      <Icon size={15} className={`${ic} shrink-0 mt-0.5`} />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

let mermaidReady = false;
function initMermaid() {
  if (mermaidReady) return;
  mermaidReady = true;
  mermaid.initialize({
    startOnLoad: false,
    theme: "dark",
    securityLevel: "strict",
    themeVariables: {
      darkMode: true,
      background: "#0D0B18",
      primaryColor: "#19152A",
      primaryTextColor: "#F5F3FF",
      primaryBorderColor: "#8B5CF6",
      lineColor: "#A78BFA",
      secondaryColor: "#131020",
      tertiaryColor: "#211B36",
      fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif",
      fontSize: "13px",
    },
  });
}

function MermaidBlock({ chart }: { chart: string }) {
  const uid = useId().replace(/:/g, "_");
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    try {
      initMermaid();
      mermaid
        .render(`nr_mmd_${uid}`, chart)
        .then(({ svg: rendered }) => {
          if (!cancelled) setSvg(rendered);
        })
        .catch(() => {
          if (!cancelled) setFailed(true);
        });
    } catch {
      setFailed(true);
    }
    return () => {
      cancelled = true;
    };
  }, [chart, uid]);

  if (failed || !svg) {
    return (
      <pre className="my-3 overflow-x-auto rounded-lg border border-ink-600 bg-ink-900 p-3 font-mono text-[12px] text-lav-200" data-testid="mermaid-fallback">
        <code>{chart}</code>
      </pre>
    );
  }
  return (
    <div
      className="my-3 overflow-x-auto rounded-xl border border-ink-600/80 bg-ink-900/90 p-4 flex justify-center"
      data-testid="mermaid-diagram"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}

export function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          sub: ({ children }) => <sub>{children}</sub>,
          code({ className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || "");
            const raw = String(children).replace(/\n$/, "");
            if (match?.[1] === "mermaid") {
              return <MermaidBlock chart={raw} />;
            }
            return (
              <code className={className} {...props}>
                {children}
              </code>
            );
          },
        }}
        skipHtml={false}
      >
        {text.replace(/<sub>(.*?)<\/sub>/g, "_$1_")}
      </ReactMarkdown>
    </div>
  );
}

export function Toasts() {
  const { toasts, dismiss } = useUI();
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-[340px] max-w-[calc(100vw-2rem)]" aria-live="polite">
      {toasts.map((t) => {
        const Icon = t.kind === "success" ? CheckCircle2 : t.kind === "error" ? XCircle : Info;
        const c = t.kind === "success" ? "text-ok" : t.kind === "error" ? "text-bad" : "text-violet-soft";
        return (
          <div key={t.id} className="panel-elev flex items-start gap-2.5 px-3 py-2.5 animate-fadeUp">
            <Icon size={16} className={`${c} mt-0.5 shrink-0`} />
            <div className="text-sm text-lav-200 flex-1">{t.text}</div>
            <button aria-label="Dismiss" onClick={() => dismiss(t.id)} className="text-mute-dim hover:text-lav-50"><X size={14} /></button>
          </div>
        );
      })}
    </div>
  );
}

export function KV({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1.5 border-b border-ink-700/70 last:border-0">
      <span className="text-[12.5px] text-mute shrink-0">{k}</span>
      <span className={`text-[12.5px] text-lav-50 text-right min-w-0 break-words ${mono ? "font-mono" : ""}`}>{v}</span>
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { id: T; label: ReactNode }[] }) {
  return (
    <div role="tablist" className="inline-flex rounded-lg border border-ink-600 bg-ink-900 p-0.5">
      {items.map((it) => (
        <button key={it.id} role="tab" aria-selected={value === it.id} onClick={() => onChange(it.id)}
          className={`px-3 py-1.5 text-[12.5px] rounded-md transition-colors ${value === it.id ? "bg-ink-700 text-lav-50 shadow-[inset_0_0_0_1px_rgba(139,92,246,.35)]" : "text-mute hover:text-lav-200"}`}>
          {it.label}
        </button>
      ))}
    </div>
  );
}
