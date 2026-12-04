export type Json = Record<string, any>;

export interface Attachment { id: number; name: string; kind: string; size_bytes: number; is_sample: boolean }

export interface ProcessingStep { id: string; name: string; capability: string; depends_on: string[]; rationale: string }

export interface Interpretation {
  primary_objective: string;
  task_category: string;
  category_scores: Record<string, number>;
  classifier_basis: string;
  aspects: string[];
  required_capabilities: string[];
  unavailable_capabilities: { capability: string; reason: string; impact: string }[];
  input_requirements: string[];
  inputs_detected: { name: string; kind: string; size_bytes: number; local_token_count: number; is_sample: boolean }[];
  expected_output: string;
  output_format: string;
  steps: ProcessingStep[];
  validation_requirements: string[];
  complexity: string;
  complexity_basis: string;
  constraints: Json;
  blocking_issues: string[];
  warnings: string[];
  interpretation_method: string;
  input_token_count: number;
}

export interface RequestRecord {
  id: number; original_request: string; status: string; created_at: string; attachments: Attachment[]; preferences: Json;
  output_requirements: string | null; structured_interpretation?: Interpretation | null; strategy_count?: number; execution_ids?: number[]; execution_count?: number;
}

export interface ComponentRef { id: string; model_type: string; provider: string; model_name: string; privacy: string | null; availability: string }

export interface GraphNode {
  key: string; id: number; node_type: string; name: string; operator: string; component: ComponentRef; description?: string; config: Json;
  inputs?: string[]; outputs?: string[]; estimate?: { input_tokens: number; output_tokens: number; latency_ms: number; cost_usd: number } | null; order?: number;
  // execution-only
  status?: string; attempts?: number; added_by_replan?: boolean; duration_ms?: number | null; started_at?: string | null; completed_at?: string | null;
  input_summary?: string | null; output_summary?: string | null; error_message?: string | null; processing_mode?: string | null; has_output?: boolean;
}

export interface GraphEdge {
  id: number; source: string; target: string; dependency_type: string; condition: string | null;
  active?: boolean; added_by_replan?: boolean; removed_by_replan?: boolean;
}

export interface Metrics {
  nodes: Record<string, { input_tokens: number; output_tokens: number; latency_ms: number; cost_usd: number }>;
  stages: number; edges: number; parallel_width: number;
  tokens: { processed_local_count: number; llm_input: number; llm_output: number; basis: string };
  latency_ms: { critical_path: number; serial_sum: number; basis: string };
  cost_usd: { value: number | null; basis: string; known: boolean };
  quality: { score: number; label: string; basis: string };
  reliability: { score: number; label: string; basis: string };
  validation_depth: string; validators: string[]; complexity: string;
  privacy: { label: string; cloud_nodes: string[] };
  processing_modes: { llm_nodes: string[]; deterministic_nodes: string[] };
  proposal?: Json | null;
  constraint_violations?: string[]; recommendation_reason?: string; generation_notes?: string[]; graph_warnings?: string[];
}

export interface Strategy {
  id: number; request_id: number; batch: number; name: string; description: string; strategy_type: string; objective: string;
  metrics: Metrics; proposal?: Json | null; policy: Json; is_recommended: boolean; approved_at: string | null; created_at: string;
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  request?: RequestRecord; executions?: ExecutionRecord[];
}

export interface ExecutionRecord {
  id: number; request_id: number; strategy_id: number; strategy_name: string; strategy_type: string; status: string; control: string;
  test_faults: Json; started_at: string | null; completed_at: string | null; total_duration_ms: number | null; confidence_state: string | null;
  error_message: string | null; created_at: string; request_text: string; nodes?: GraphNode[]; edges?: GraphEdge[];
  telemetry?: { tokens_in: number; tokens_out: number; llm_tokens: number; actual_cost: number | null; estimated_cost: number | null; estimated_latency_ms: number | null; node_calls: number; failed_calls: number };
  replans?: { id: number; action: string; original: string; replacement: string | null; reason: string; details: Json; timestamp: string }[];
  validations?: { node: string; type: string; result: string; score: number | null; explanation: string }[];
  tokens?: number; replans_count?: number;
}

export interface ExecEvent { id: number; type: string; node: string | null; data: Json; timestamp: string }
