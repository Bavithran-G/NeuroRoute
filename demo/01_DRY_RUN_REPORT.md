# NeuroRoute — End-to-End Dry Run Report

**Date:** 2026-12-05  
**Test Environment:** Local `uvicorn` (`127.0.0.1:8011`) serving built React/Vite frontend (`frontend/dist`) + SQLite isolated dry-run DB + live `.env` provider credentials, driven end-to-end via headless Microsoft Edge (Playwright).  
**Test Prompt:**  
> *"Design a real-time AI-based speaker diarization system that can process live audio streams, identify multiple speakers, distinguish overlapping speech, maintain speaker identities throughout a conversation, and generate timestamped speaker-labelled transcripts. The system should support low-latency processing, scalable deployment and reliable speaker identification. Propose a complete technical solution."*

---

## 1. Startup & Provider Health Check

| Provider | Status | Detail | Measured Latency |
|---|---|---|---|
| `neuroroute-local` | `available` | 28 built-in deterministic components | — |
| `gemini` | `available` | Connected (50 models listed: `gemini-2.5-flash`, `gemini-2.0-flash`) | `447.5 ms` |
| `groq` | `available` | Connected (11 models listed: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`) | `606.7 ms` |
| `cloudflare` | `not_configured` | `NEURO_CLOUDFLARE_ACCOUNT_ID` / `NEURO_CLOUDFLARE_API_TOKEN` not set in `.env` | — |
| `anthropic`, `openai`, `ollama` | `not_configured` | Not configured in `.env` | — |

- Backend `/api/health` returned `{"status": "ok"}` in `4.14 s`.
- Registration (`POST /api/auth/register`) and landing-to-workspace transition completed in `2.90 s` with `0` console/page errors.

---

## 2. Phase-by-Phase Observations

### Phase 1 — Request Analysis (`/requests/1`)
- **Duration:** `1.30 s`
- **Model Used:** `groq/openai/gpt-oss-20b` (LLM refinement on top of deterministic rules).
- **Observed Output:**
  - Refined objective: *"Design a low-latency, scalable real‑time AI speaker diarization system that processes live audio streams, identifies multiple speakers (including overlapping speech), maintains speaker identities throughout a conversation, and generates timestamped, speaker‑labelled transcripts."*
  - Task Category: `General Generation` (Rule-match scores: `General Generation 0.79`, `Information Extraction 0.21`).
  - Expected Output: `Technical design proposal`.
  - Complexity: `Low` (47 local input tokens, 4 steps).
- **Bug Found & Fixed During Dry Run:** Initially, `task_classifier` / `request_understanding` misclassified the prompt as `information_extraction` because no PDF was attached and blocked `Generate strategies`. Adding system-design cues (`design`, `propose`, `architecture`, `solution`, `system`) to `general_generation` and gating `_extraction_fields` resolved the block.

### Phase 2 — Three Independent Solution Approaches (`/requests/1/strategies`)
- **Duration:** `14.19 s` (includes live `gemini/gemini-2.5-flash` Phase-1 planning call taking `7.43 s`).
- **Observed Strategies:**
  1. **Balanced Generation** (6 nodes, `Standard` validation, quality `82`, est. latency `1.01 s`, est. LLM tokens `1,450`, projected compute `4 vCPU, 16 GB RAM, 1× T4 GPU`): Hybrid WebSocket + local WebRTC VAD + d-vector embeddings + online cosine clustering + ASR + `Gemini 2.0 Flash`.
  2. **High-Accuracy Generation (Recommended)** (6 nodes, `Extensive` validation, quality `95`, est. latency `1.01 s`, est. LLM tokens `1,950`, projected compute `8 vCPU, 32 GB RAM, 1× L4/A10G GPU`): Multi-stage GPU pipeline with neural source separation + neural diarization + parallel ASR + `Gemini 2.5 Flash` semantic arbiter.
  3. **Cost-Efficient Generation** (5 nodes, `Basic` validation, quality `64`, est. latency `0.43 s`, est. LLM tokens `900`, projected compute `2 vCPU, 4 GB RAM (CPU-only)`): Threshold VAD + fast local streaming ASR + heuristic turn-taking + `Groq GPT-OSS-20B`.

### Phase 3 — Visualization & Comparison (`/strategies/1`)
- **Comparison Table:** Rendered all 14 rows including `Proposed approach`, `Architecture`, `Execution workflow`, `Compute requirements`, `Quality`, `Estimated cost`, `Estimated latency`, `Tokens processed`, `LLM tokens`, `Reliability`, `Privacy`, `Stages`, `Validation depth`, and `Complexity`.
- **Mermaid Diagrams:** All **3** diagrams rendered cleanly (`3` rendered SVGs, `0` fallbacks) under `Architecture & Workflow`:
  - **Graph 1:** Proposed Solution Architecture (strategy-specific).
  - **Graph 2:** Proposed Solution Execution Workflow (domain-specific: `Audio Buffering → VAD → Embeddings & ASR → Clustering → Speaker-Labelled Output`).
  - **Graph 3:** NeuroRoute Internal Inference Graph (plus interactive React Flow canvas).

### Phase 4 — Resource Separation
- **Planning Consumption** (`gemini/gemini-2.5-flash`, `1` call, `412` in / `1,429` out = `1,841` tokens, `7.43 s`, cost `Unavailable`) is displayed in its own tab, strictly separated from **Projected Resources** (`$9/$36/$132/mo` for Balanced) and **Actual Execution Consumption**.

### Phase 5 & 6 — Selection, Execution & Analytics (`/executions/1/results`)
- Selected **Balanced Generation** and clicked **Approve & Execute Strategy**.
- **Duration:** `8.16 s` end-to-end (`7.58 s` measured engine duration).
- **Nodes:** `6/6` completed, `0` failed, `0` retries, `0` replans.
- **Live LLM Node:** `generate` (`gemini-2.0-flash`) completed in `7.30 s` with `1,961` provider-reported tokens.
- **Validation:** `validate` (`schema-validator`) `passed 1.00`; confidence `Partially verified`.
- **Results View:** Rendered all 13 Universal Output Contract sections (`A`–`M`) and all `3` Mermaid diagrams cleanly.

---

## 3. Defects & Observations Recorded
1. **Card/KPI Cost Label Minor Inconsistency:** The Strategy Comparison table displays `Unavailable` when pricing is not configured, whereas `StrategyCard` and the `ExecutionResults` KPI tile still display `unknown` (matching `est. $0.00` when local/unpriced).
2. **Complexity Heuristic on Short Design Prompts:** A 47-word system-design prompt with no attached files scores `Low` complexity under the rule-based token/step formula, so `High-Accuracy` keeps 6 nodes instead of spawning a parallel critic branch (which activates for `medium`/`high` complexity).
3. **Runtime Scope:** NeuroRoute executed the **technical design and report-generation pipeline** for the speaker diarization system; it did not deploy or process live audio streams.
