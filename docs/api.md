# NeuroRoute API

Base path `/api`. Errors share the shape `{"error": {"status", "message", ...}}`. Validation failures add `problems`, and blocked planning adds `blocking_issues`.
Interactive OpenAPI docs are served at `/docs` when the backend is running.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/samples` | Bundled synthetic sample files |
| POST | `/requests` | multipart: `request_text`, `output_requirements?`, `preferences` (JSON), `files[]` (≤5; pdf/txt/md/csv), `sample?` |
| GET | `/requests` · `/requests/{id}` | List / get |
| DELETE | `/requests` | Clear all history (409 while an execution runs) |
| POST | `/requests/{id}/understand` | Builds and stores the `TaskInterpretation` |
| GET | `/capabilities` · `/providers` · `/providers/health` | Registry with live availability; health also probes Ollama if configured |
| POST | `/requests/{id}/strategies/generate` | Composes, validates, estimates and persists 2–3 strategies (422 if blocked) |
| GET | `/requests/{id}/strategies?batch=latest\|all` | Strategies with metrics and graphs |
| GET | `/strategies/{id}` · `/strategies/{id}/graph` | Strategy (+ past executions) / backend graph |
| POST | `/strategies/compare` | `{strategy_ids}` → comparison table, recommendation, node-level differences, violations |
| POST | `/strategies/{id}/approve` | Re-validates the graph and records approval |
| POST | `/executions` | `{strategy_id, test_faults?}`. 409 unless approved. Optional faults: `fail_primary_extraction`, `degrade_retrieval`, `fail_node_once: <node key>` |
| GET | `/executions` · `/executions/{id}` | List / snapshot (runtime graph, telemetry totals, replans, validations) |
| GET | `/executions/{id}/events?after=N` | Persisted events (JSON) |
| GET | `/executions/{id}/stream?after=N` | **SSE** live stream: replays, tails, then sends `end` |
| POST | `/executions/{id}/pause` · `/resume` · `/cancel` | Take effect at node boundaries |
| GET | `/executions/{id}/result` | Final output + explainability |
| GET | `/executions/{id}/result/download?fmt=md\|json` | Download |
| GET | `/executions/{id}/trace` | Per-node trace with telemetry attempts and validation |
| GET | `/executions/{id}/nodes/{key}/output` | Node payload (403 for sensitive requests) |
| GET | `/executions/{id}/explain` | Explainability only |
| GET | `/analytics/overview` · `/telemetry` · `/models` · `/strategies` | Filters: `date_from`, `date_to`, `strategy`, `model`, `status` |
| GET | `/settings` | Non-secret runtime settings and provider status |
