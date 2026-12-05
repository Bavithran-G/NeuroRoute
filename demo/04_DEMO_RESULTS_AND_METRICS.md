# NeuroRoute — Observed Demo Results & Metrics

All figures below were captured verbatim from the live dry run (`dry_run_report.json`) on `2026-12-05`.

---

## 1. End-to-End Timing Breakdown

| Stage | Observed Duration |
|---|---|
| Server startup (`/api/health`) | `4.14 s` |
| User registration & workspace entry | `2.90 s` |
| Model & Capability Registry load + live checks | `1.53 s` |
| Request submission + Phase 1 Understanding (`groq/openai/gpt-oss-20b`) | `1.30 s` |
| Strategy & Three-Approach Proposal Generation (`gemini/gemini-2.5-flash`) | `14.19 s` |
| Strategy Inspector load | `0.16 s` |
| Approve & Execute (`Balanced Generation`, `gemini/gemini-2.0-flash`) | `8.16 s` (engine measured: `7.58 s`) |
| Results page & Mermaid SVG rendering | `1.78 s` |

---

## 2. Strictly Separated Resource Reports

### A. Planning Consumption (Phase 1 — Before Execute)
| Metric | Observed Value |
|---|---|
| Planning Mode | `llm` |
| Planning Provider / Model | `gemini / gemini-2.5-flash` |
| Request Refinement Provider / Model | `groq / openai/gpt-oss-20b` |
| Planning API Calls | `1` (plus `1` refinement call in `understand`) |
| Planning Input Tokens (provider-reported) | `412` |
| Planning Output Tokens (provider-reported) | `1,429` |
| Total Planning Tokens | `1,841` |
| Planning Latency | `7.43 s` |
| Planning API Cost | `Unavailable` (no token pricing configured in `.env`) |

### B. Projected Solution Requirements (Estimated — Target Speaker Diarization System)
| Dimension | Balanced Generation | High-Accuracy Generation | Cost-Efficient Generation |
|---|---|---|---|
| Stages / Validation | `6` / `Standard` | `6` / `Extensive` | `5` / `Basic` |
| Heuristic Quality Score | `82` (`Very High`) | `95` (`Very High`) | `64` (`Moderate`) |
| Est. NeuroRoute Latency | `1.01 s` | `1.01 s` | `0.43 s` |
| Est. Runtime LLM Tokens/Task | `1,450` | `1,950` | `900` |
| Projected Compute | `4 vCPU, 16 GB RAM, 1× T4 GPU` | `8 vCPU, 32 GB RAM, 1× L4/A10G GPU` | `2 vCPU, 4 GB RAM (CPU-only)` |
| Projected Latency / Throughput | `0.25×–0.4× RTF` | *Calculated per strategy* | *Calculated per strategy* |
| Projected Concurrency | `5–15 streams` | *Higher GPU tier* | *Lower CPU tier* |
| Projected Monthly Cost (Low / Exp / High) | `$9 / $36 / $132` | *Higher GPU tier* | *Lowest CPU tier* |

### C. Actual Execution Consumption (Phase 2 — `Balanced Generation`, Execution #1)
| Operation (`key`) | Component | Mode | Status | Measured Duration | Tokens (Source) | Validation |
|---|---|---|---|---|---|---|
| Request Input (`input`) | `input-ingest` | `deterministic` | `completed` | `4.4 ms` | `44` (`local_count`) | — |
| Requirement Cue Extraction (`analyze_reqs`) | `cue-lexicon` | `deterministic` | `completed` | `7.0 ms` | `44` (`local_count`) | — |
| Balanced Solution Generation (`generate`) | `gemini-2.0-flash` | `llm` | `completed` | `7.30 s` | `1,961` (`provider_reported`) | — |
| Selective Structure Validation (`validate`) | `schema-validator` | `deterministic` | `completed` | `1.7 ms` | `0` | `passed 1.00` |
| Deliverable (`report`) | `report-builder` | `deterministic` | `completed` | `9.4 ms` | `775` (`local_count`) | — |
| Final Output (`output`) | `final-output` | `deterministic` | `completed` | `1.2 ms` | `0` | — |

- **Total Measured Execution Duration:** `7,581.67 ms` (`7.58 s`)
- **Total LLM API Calls:** `1` (`gemini/gemini-2.0-flash`)
- **Total Provider-Reported LLM Tokens:** `1,961`
- **Total Deterministic Word-Piece Tokens:** `863` (never counted as LLM tokens)
- **Combined Processed Tokens:** `2,824`
- **Retries / Replans:** `0` retries / `0` replans
- **Actual API Cost:** `Unavailable` (no token pricing configured in `.env`)
- **Confidence State:** `Partially verified` (`1/1` structural check passed)
