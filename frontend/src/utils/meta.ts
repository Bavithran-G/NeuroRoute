import {
  ArrowRightLeft, Boxes, Braces, CheckCircle2, CircleDashed, CircleDot, Database, FileInput, FileOutput, FileText, Filter, GitBranch, GitMerge,
  Layers, Loader2, type LucideIcon, RefreshCw, Search, ShieldCheck, Sigma, Sparkles, Split, Workflow, XCircle, Ban, Clock,
} from "lucide-react";

export const NODE_TYPE: Record<string, { icon: LucideIcon; label: string }> = {
  input: { icon: FileInput, label: "Input" },
  task_classification: { icon: Filter, label: "Classification" },
  document_extraction: { icon: FileText, label: "Extraction" },
  embedding_generation: { icon: Braces, label: "Embedding" },
  retrieval: { icon: Search, label: "Retrieval" },
  model_inference: { icon: Sparkles, label: "Inference" },
  tool_execution: { icon: Sigma, label: "Tool" },
  data_transformation: { icon: Layers, label: "Transform" },
  conditional_decision: { icon: GitBranch, label: "Decision" },
  parallel_processing: { icon: Split, label: "Parallel" },
  validation: { icon: ShieldCheck, label: "Validation" },
  merge: { icon: GitMerge, label: "Merge" },
  retry: { icon: RefreshCw, label: "Retry" },
  replanning: { icon: Workflow, label: "Replan" },
  final_output: { icon: FileOutput, label: "Output" },
};
export const nodeTypeMeta = (t: string) => NODE_TYPE[t] ?? { icon: Boxes, label: t };

export const STATUS: Record<string, { color: string; ring: string; text: string; icon: LucideIcon; label: string }> = {
  pending: { color: "#4A4560", ring: "border-ink-600", text: "text-mute-dim", icon: CircleDashed, label: "Pending" },
  ready: { color: "#A78BFA", ring: "border-violet-soft/50", text: "text-violet-soft", icon: CircleDot, label: "Ready" },
  running: { color: "#8B5CF6", ring: "border-violet", text: "text-violet-soft", icon: Loader2, label: "Running" },
  completed: { color: "#34D399", ring: "border-ok/40", text: "text-ok", icon: CheckCircle2, label: "Completed" },
  failed: { color: "#F87171", ring: "border-bad/60", text: "text-bad", icon: XCircle, label: "Failed" },
  retrying: { color: "#FBBF24", ring: "border-warn/60", text: "text-warn", icon: RefreshCw, label: "Retrying" },
  skipped: { color: "#3A3352", ring: "border-ink-600 border-dashed", text: "text-mute-faint", icon: ArrowRightLeft, label: "Skipped" },
  blocked: { color: "#b45353", ring: "border-bad/30 border-dashed", text: "text-bad/70", icon: Ban, label: "Blocked" },
  paused: { color: "#FBBF24", ring: "border-warn/60", text: "text-warn", icon: Clock, label: "Paused" },
};
export const statusMeta = (s?: string) => STATUS[s ?? "pending"] ?? STATUS.pending;

export const EXEC_STATUS: Record<string, string> = {
  created: "text-mute border-ink-500 bg-ink-700/50",
  running: "text-violet-soft border-violet/40 bg-violet/10",
  paused: "text-warn border-warn/40 bg-warn/10",
  completed: "text-ok border-ok/30 bg-ok/10",
  completed_with_warnings: "text-warn border-warn/30 bg-warn/10",
  failed: "text-bad border-bad/30 bg-bad/10",
  cancelled: "text-mute border-ink-500 bg-ink-700/50",
};

export const CONFIDENCE: Record<string, string> = {
  Verified: "text-ok border-ok/30 bg-ok/10",
  "Partially verified": "text-info border-info/30 bg-info/10",
  "Needs review": "text-warn border-warn/30 bg-warn/10",
  Unverified: "text-mute border-ink-500 bg-ink-700/40",
  Failed: "text-bad border-bad/30 bg-bad/10",
};

export const STRATEGY_ACCENT: Record<string, string> = {
  balanced: "#8B5CF6", high_accuracy: "#C4B5FD", cost_efficient: "#67E8F9", local_private: "#34D399", exact: "#A78BFA",
};

export { Database };
