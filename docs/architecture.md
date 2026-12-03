# NeuroRoute architecture

## 1. Flow

```
Request ──► Understanding ──► Capability discovery ──► Strategy generation (2–3 DAGs)
   │              │                                           │
   │      schema-validated TaskInterpretation        graph validation (cycles, contracts, components)
   ▼                                                          ▼
Attachments                                         Comparison + recommendation
                                                              │
                                              explicit user approval (POST /approve)
                                                              ▼
                       Execution record ─► Adaptive engine ─► events (DB) ─► SSE ─► live graph
                                              │  ▲
                                 validation ──┘  └── replanner (node replacement / additional retrieval / alt model)
                                              ▼
                                Telemetry · ValidationResult · ReplanningEvent · NodePayload
                                              ▼
                                  Result + trace + explainability + analytics
```

## 2. Intelligence layer (`backend/app/services/intelligence`)

| Module | Responsibility |
|---|---|
| `task_classifier.py` | Weighted keyword cues plus attachment types produce normalised **rule-match scores** (labelled as such, not as probabilities). |
| `request_understanding.py` | Builds a `TaskInterpretation`: objective, category, aspects, extraction fields, steps with dependencies, required/unavailable capabilities, constraints (preferences merged with cues in the text), validation needs, complexity, blocking issues. If an LLM is configured and privacy allows, it refines the objective and aspects through schema-validated JSON; the rules stay a guardrail (aspects are filtered to the registry vocabulary). |
| `strategy_generator.py` | **Policy-driven composition** (see §3). |
| `model_selector.py` | Picks a component per node by tier (best / balanced / cheap), privacy and budget. Records a `selection_reason` and an ordered `fallbacks` list. |
| `strategy_comparator.py` | Estimates (§4) and recommendations with constraint violations. |
| `adaptive_replanner.py` | Produces graph modifications (§5). |
| `confidence_evaluator.py` | Derives the overall confidence state from effective validations. |
| `validation_engine.py` | Catalogue of validators, their checks and recovery options. |
| `explainability.py` | Answers the "why" questions from persisted records only. |

## 3. Strategy generation: composition, not stored graphs

Each policy is a set of composition rules applied to the interpretation:

| Policy | Rules |
|---|---|
| Balanced | sentence chunking → TF-IDF index → one retrieval pass (top-5 per aspect) → one analysis node → evidence validation (≥ 0.75) → report |
| High-accuracy | section segmentation → **conditional gate** (≥ 3 sections → section-aware chunking, else fixed window) → index (join=any) → **one parallel retrieve+analyse branch per aspect** (hybrid ranking, top-8) → merge → cross-section reasoning → evidence validation (≥ 0.85) **plus** an independent BM25 retrieve/analyse path and an agreement validator |
| Cost-efficient | larger chunks → cue-lexicon prefilter → narrow BM25 retrieval (top-3, no index) → compact analysis → schema-level validation |
| Local-only | the balanced flow with every component forced local; kept only if it differs from another strategy |

What varies with the request:
- the number of parallel branches equals the number of analysis aspects;
- PDF vs. plain-text extraction;
- CSV pipelines (profile, then trends / anomalies / correlations / charts depending on the aspects requested);
- math (a single exact strategy);
- open generation;
- output format; minimum findings (1 for field extraction, 2 otherwise);
- privacy, budget and which components are usable.

Two strategies that come out with the same structural signature are **deduplicated**. When only one viable strategy remains, the reason is returned as a note (math, or generation without an LLM).

Every strategy passes `validate_spec` before it is persisted, and again at approval and execution time. The checks are:
- the graph is acyclic;
- there is exactly one entry node and a `final_output` sink;
- each node's declared input contract is produced by an ancestor;
- each component implements the node's operator and is usable, or has a usable fallback.

## 4. Estimates and their bases

| Metric | How it is computed | Label in UI |
|---|---|---|
| Tokens | input token count (local word-piece count) propagated through per-operator rules | "est." / local count |
| Latency | `base_ms + ms_per_1k × tokens` per component, replaced by a **telemetry calibration** once ≥ 2 runs exist; plus per-node orchestration overhead (measured from past runs, default 12 ms); **critical path** of the DAG | basis string shown |
| Cost | configured `$ / MTok` × estimated tokens. Local components cost $0. If any price is unknown the cost is `None` → "unknown" | basis string shown |
| Quality | structural heuristic 0–100: analyser tier, retrieval method/depth, validation depth, branching, cross-reasoning, replanning budget | "heuristic" |
| Reliability | fallbacks, retries, replans, validators | label + basis |

Recommendation: a utility function weighted by the quality preference (fast / balanced / high). Latency and cost are normalised against your limits. Strategies that break the privacy, budget or latency limits are excluded, and the reasons are listed.

## 5. Execution engine (`services/orchestration/engine.py`)

- **Scheduling:** each loop iteration resolves readiness for every pending node:
  - `all` join: every live in-edge is satisfied;
  - `any` join: at least one satisfied, the rest terminal;
  - all in-edges dead (inactive conditional edges or skipped sources) → the node is **skipped**;
  - a failed or blocked dependency under an `all` join → the node is **blocked**.

  Ready nodes start concurrently (`asyncio` + worker threads, bounded by `NEURO_MAX_PARALLEL`).
- **Data flow:** a node receives the merged outputs of all completed ancestors in topological order (direct parents last). Superseded nodes are excluded when their replacement is also an ancestor.
- **Failures:** each node gets a timeout and `max_retries` with backoff. After retries run out, `plan_node_replacement` creates `<key>__altN` with the next usable fallback component. The incoming edges are copied, the outgoing edges are moved, and the original stays failed.
- **Validation recovery:** `plan_validation_recovery` is permitted up to the approved policy's `max_replans`, and **stops when the previous recovery did not improve the score**. For `insufficient_coverage`, `unsupported_claims` or `malformed_output` it:
  - copies the retrieval → … → validator chain, plus any affected downstream nodes that already ran;
  - doubles retrieval depth, switches to hybrid ranking and expands queries for the missing aspects (or swaps the analyser model if an alternative exists);
  - rewires pending consumers to the copies.

  When no permitted path remains, downstream continues, the run ends `completed_with_warnings`, and an explicit event explains why.
- **Controls:** `pause`, `resume` and `cancel` are read from the DB at every iteration and take effect at node boundaries; running nodes finish.
- **Persistence:**
  - `ExecutionNode` / `ExecutionEdge` hold the runtime graph, including replan additions and removed edges;
  - `ExecutionEvent` holds every state change;
  - `NodePayload` holds node outputs;
  - `Telemetry` holds one row per attempt;
  - `ValidationResult` and `ReplanningEvent` hold validations and graph changes.

  The original `Strategy` rows are never modified.
- **Streaming:** `GET /api/executions/{id}/stream` (SSE) replays persisted events and then tails new ones, so it survives refreshes.

## 6. Confidence: four distinct signals
1. **Model-reported confidence:** none of the configured components report one, and it is shown as unavailable.
2. **Validation score:** per validator node (evidence support × aspect coverage, schema checks, agreement, recomputation).
3. **Heuristic quality score:** pre-execution only.
4. **Overall execution confidence:** an explicit state:
   - `Verified`: all effective content validations passed;
   - `Partially verified`: mixed results, or only structure was validated;
   - `Needs review`: every effective validation failed and no permitted recovery remained;
   - `Unverified`: no validator ran;
   - `Failed`: no output was produced.

## 7. Persistence model
These entities follow the spec:
- `User`, `Request`, `Attachment`, `Capability`, `ModelProvider`;
- `Strategy`, `StrategyNode`, `StrategyEdge`;
- `Execution`, `ExecutionNode`, `ExecutionEdge`, `ExecutionEvent`, `NodePayload`;
- `Telemetry`, `ValidationResult`, `ReplanningEvent`.

They use foreign keys with cascading deletes and indexes on lookup columns. JSON columns hold only small, scoped structures such as node configuration and event payloads.

## 8. Security
- Credentials are read from the backend environment only, and no API returns them.
- Uploads are checked for extension, size and PDF magic bytes, then stored under sanitised random names inside per-request folders.
- No user code is executed. Arithmetic uses a whitelisted AST evaluator. The code-execution capability is registered as disabled by policy.
- LLM output is accepted only after Pydantic validation. Operators and components are checked against the registry before execution.
- Sensitive or local-only requests have their trace inputs redacted, and intermediate payloads cannot be retrieved for them.
