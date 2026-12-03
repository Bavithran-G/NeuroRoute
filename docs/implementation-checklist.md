# Implementation checklist

Legend:
- ✅ verified by an automated test or the browser E2E run;
- 🟡 implemented, with partial verification (see note);
- ⬜ not implemented.

Verification commands:
- `pytest` (33 backend tests);
- `npm test` (7 frontend tests);
- `scripts/smoke.py`;
- `scripts/e2e_browser.py`: a Playwright journey through every screen, plus a 390 px mobile check.

## Core product
| Item | State | Evidence |
|---|---|---|
| Application starts; frontend and backend communicate | ✅ | E2E against uvicorn serving the built UI |
| Dark violet/purple identity consistent | ✅ | E2E screenshots of all 9 screens |
| Natural-language requests + attachments (PDF/TXT/MD/CSV), type/size/magic validation | ✅ | `test_request_creation_and_validation_errors`, `test_upload_and_blocked_planning` |
| Request understanding (schema-validated) | ✅ | `test_structured_interpretation_document`, `test_extraction_fields_detected` |
| Capability discovery with real availability | ✅ | `test_capability_matching_reports_fallback_only_without_llm`, `test_registry_endpoints` |
| Dynamic strategy generation | ✅ | `test_strategies_are_dynamic_and_distinct` (graphs change with aspects; one branch per aspect) |
| 2–3 meaningful alternatives, or an explanation | ✅ | dedup notes; `test_single_viable_strategy_is_explained` |
| Comparison + recommendation with reasons | ✅ | `test_approval_required_and_strategy_retrieval`, `test_recommendation_respects_privacy_constraint` |
| Explicit approval before execution | ✅ | 409 without approval (API test + UI flow) |

## Orchestration
| Item | State | Evidence |
|---|---|---|
| Backend-generated graph rendered in React Flow | ✅ | `FlowGraph` test; inspector screenshot |
| Graph interactive (zoom/pan/fit/select/details/connections/sequence) | ✅ | E2E clicks a node; details panel |
| Graph validation (cycles, contracts, components) | ✅ | `test_cycle_detection`, `test_contract_validation` |
| Real operations execute | ✅ | extraction, retrieval, analysis, statistics, math outputs asserted |
| Sequential execution in dependency order | ✅ | `test_sequential_execution_persistence_and_result` (timestamps per edge) |
| Parallel execution | ✅ | `test_parallel_execution_and_conditional_branch` |
| Conditional branching | ✅ | the same test (`chunk_flat` skipped) |
| Node states reflect backend events (SSE) | ✅ | E2E monitor timeline; replay is labelled |
| Retry handling | ✅ | `test_retry_logic` |
| Fallback component (node replacement) | ✅ | `test_node_failure_fallback_replacement` |
| Validation-driven adaptive replanning | ✅ | `test_validation_replanning_recovers` |
| Correctly reported unrecoverable failure | ✅ | `test_unrecoverable_validation_is_reported` |
| Cancel | ✅ | `test_cancellation` |
| Pause / resume (node boundaries) | ✅ | `test_pause_and_resume_at_node_boundaries` |
| Timeouts | 🟡 | implemented (`asyncio.wait_for` per node); no automated test |

## Intelligence & explainability
| Item | State | Evidence |
|---|---|---|
| Recommendations explainable | ✅ | recommendation text persisted and shown |
| Model/component selection reasons | ✅ | `selection_reason` per node; explainability panel |
| Validation results visible | ✅ | results page, monitor badges, trace |
| Replanning reasons recorded | ✅ | `ReplanningEvent`; UI panels |
| Estimated vs measured distinguished | ✅ | labels throughout; estimate bases returned by API |
| LLM-assisted interpretation and analysis | 🟡 | adapters + schema-validated structured calls implemented; **not exercised against live providers** (no credentials in the build environment) |

## Analytics
| Item | State | Evidence |
|---|---|---|
| Execution history persists | ✅ | history page; restart-safe (SQLite) |
| Node-level telemetry persists | ✅ | telemetry rows per attempt asserted |
| Token tracking (local counts vs provider-reported) | ✅ | `token_source` asserted |
| Cost accounting accurate to its basis | ✅ | `test_cost_calculation_uses_configured_pricing_only` |
| Latency tracked | ✅ | measured durations; telemetry-calibrated estimates |
| Analytics use stored records, with filters | ✅ | `test_analytics_reflect_records`; frontend Analytics test |

## Product quality
| Item | State | Evidence |
|---|---|---|
| No broken navigation | ✅ | E2E visits every sidebar item |
| No non-functional buttons | ✅ | every control calls a real endpoint or navigates |
| Responsive layout | 🟡 | 390 px mobile drawer verified; dense tables scroll horizontally on small screens |
| Error states | ✅ | API error shape; UI `ErrorBox`/`Notice`; blocked requests |
| Backend tests pass | ✅ | 33/33 |
| Frontend tests pass | ✅ | 7/7 |
| Primary E2E workflow passes | ✅ | `scripts/e2e_browser.py` |
| README and setup | ✅ | README, `.env.example`, `run.sh`, `dev.sh` |
| Demo reproducible | ✅ | `docs/demo-guide.md`; bundled synthetic samples |
| Authentication / multi-user | ⬜ | single local user; the data model is user-scoped and ready for it |
| Web research, image understanding, sandboxed code execution | ⬜ | registered as unavailable; reported to users when requested |

## Continuation points
1. Add authentication (the `User` table exists; replace `default_user` with a session dependency).
2. Live-test the LLM adapters with real keys. Then let an LLM *propose* graph edits, still validated by `validate_spec` and the registry.
3. Add a neural embedding component (e.g. a local sentence-embedding model) as another `embedding_generation` provider.
4. Persist engine checkpoints so interrupted executions can resume.
