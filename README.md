# NeuroRoute — Adaptive Intelligence Orchestration Engine

> Don't just route intelligence. Design, execute and optimise how intelligence works.

NeuroRoute takes a natural-language computational request. It then:

1. interprets the request into a schema-validated task representation;
2. discovers which capabilities are actually available;
3. composes **2–3 genuinely different execution strategies**, each a typed DAG of nodes;
4. compares them on quality, cost, latency, tokens, privacy, validation depth and complexity, and recommends one with reasons;
5. runs only after you **explicitly approve** a strategy;
6. executes the approved graph on a **real backend engine** (dependency ordering, parallel branches, conditional routing, retries, timeouts, cancel, pause and resume);
7. validates intermediate results and **adapts**: it swaps in fallback components or **replans** the graph, recording every change;
8. records **measured telemetry** (durations and tokens per node, cost on a stated basis);
9. explains the result: why this strategy, why each component, why nodes failed, why it replanned, and what limitations apply.

The UI follows the specified dark violet identity: a React Flow graph, a live monitor driven by SSE, results, analytics and a registry.

---

## Quick start

Requirements: Python ≥ 3.10 and Node ≥ 18.

```bash
./run.sh                 # installs deps, builds the UI once, serves everything at http://127.0.0.1:8000
```

The repository already contains a pre-built UI in `frontend/dist`. If you skip `npm` entirely, this works too:

```bash
pip install -r backend/requirements.txt
cd backend && python -m uvicorn app.main:app --port 8000
```

Development mode (API reload plus Vite dev server on :5173):

```bash
pip install -r backend/requirements-dev.txt
(cd frontend && npm install)
./dev.sh
```

### Demo in 60 seconds
1. On **Overview**, click **Load the demo request**. It pre-fills the research-paper analysis with the bundled sample PDF.
2. Click **Submit request**. You'll see the request-understanding screen; click **Generate strategies**.
3. Compare the three strategies, then click **Inspect & select** on one.
4. Optionally tick **Controlled failure tests**, then click **Approve & Execute Strategy**.
5. Watch the monitor. **Replay recorded events** re-plays the persisted event log at a readable pace.
6. Click **View results** to see the report, validation, trace and explainability.

See [`docs/demo-guide.md`](docs/demo-guide.md) for the full script.

## Deterministic mode vs. LLM mode

Without configured API keys, NeuroRoute runs in **deterministic mode**, where every node is real local computation:

- PDF extraction with pypdf, with PDFium as the fallback;
- heading segmentation and sentence chunking;
- TF-IDF, BM25 and hybrid retrieval;
- cue-lexicon classification and extractive aspect analysis;
- TextRank summarisation;
- evidence validation and agreement checks;
- pandas/numpy statistics with independent recomputation;
- an AST-whitelisted calculator with exact rational verification.

Results are labelled as non-LLM output everywhere: report provenance, trace badges, explainability and the sidebar.

To enable real language models (including free-tier APIs), copy `.env.example` to `.env` and set keys for any of:
- **Google Gemini** (`NEURO_GEMINI_API_KEY`, models: `gemini-2.5-flash`, `gemini-2.0-flash`)
- **Groq** (`NEURO_GROQ_API_KEY`, models: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`)
- **Cloudflare Workers AI** (`NEURO_CLOUDFLARE_ACCOUNT_ID` + `NEURO_CLOUDFLARE_API_TOKEN`, models: `@cf/meta/llama-3.1-8b-instruct`, `@cf/meta/llama-3.3-70b-instruct-fp8-fast`)
- **Anthropic** (`NEURO_ANTHROPIC_API_KEY`), **OpenAI-compatible** (`NEURO_OPENAI_API_KEY`), or **Local Ollama** (`NEURO_OLLAMA_HOST`)

You can test live provider connectivity directly from the **Model & Capability Registry** page (`POST /api/providers/{provider}/test`). Provider errors and rate limits fall back cleanly to other available providers or deterministic components.
Costs are computed only from prices you configure; nothing is guessed.

## Multi-User Authentication & Data Isolation

- **Registration & Login**: New users register via `/api/auth/register` (PBKDF2-HMAC-SHA256 password hashing) and authenticate via `/api/auth/login` using HTTP-only session cookies and Bearer tokens.
- **Strict Isolation**: All requests, strategies, executions, events, uploaded files, and analytics are scoped to the authenticated `user_id`. Demo sessions (`/api/auth/demo`) create isolated ephemeral demo accounts labeled `DEMO` in the UI.

## Tests

```bash
cd backend && python -m pytest -q          # 33 tests: intelligence, engine, adaptive behaviour, API, analytics
cd frontend && npm test                    # 7 tests: layout, graph rendering, request flow, comparison, results, analytics
cd backend && python scripts/smoke.py      # in-process end-to-end run of all strategies
python backend/scripts/e2e_browser.py      # Playwright browser journey against a running server (needs playwright + chromium)
```

## Project layout

```text
backend/app/
  api/                 routes (FastAPI) + serialisers
  core/config.py       env-driven settings (credentials never leave the backend)
  database/, models/   SQLAlchemy (SQLite), normalised entities
  schemas/             Pydantic schemas for interpretations, strategy graphs, API bodies
  services/
    intelligence/      request_understanding, task_classifier, strategy_generator, strategy_comparator,
                       model_selector, adaptive_replanner, confidence_evaluator, validation_engine, explainability
    capabilities/      capability + component registry with real availability checks
    providers/         LLM adapters (Anthropic / OpenAI-compatible / Ollama) + structured-output validation
    orchestration/     graph validation, runtime graph, execution engine, operators (node implementations)
    processing/        text + document primitives (TF-IDF, BM25, TextRank, extraction)
    telemetry/         analytics from persisted records
    workflow.py        persistence-aware coordination
  tests/, scripts/     pytest suite, smoke run, browser E2E, sample generator
frontend/src/          React + TS + Vite + Tailwind + React Flow + Recharts + Zustand
docs/                  architecture, API, implementation checklist, demo guide
```

## Known limitations
- **Authentication is not implemented.** The app runs as a single local user, and all data is scoped to that user in the data model.
- **LLM adapters are unverified.** They are implemented, but no live call was made during the build (no credentials available).
- **Open-ended generation needs an LLM.** Without one, it produces a clearly labelled deterministic outline, not prose.
- **Strategy generation is policy-driven composition, not LLM-generated.** Graphs adapt to the request's aspects, inputs, output format, constraints and available components (see `docs/architecture.md`).
- **The pre-execution quality and reliability figures are structural heuristics**, labelled as such. Durations and tokens after execution are measured.
- **Interrupted executions can't be resumed.** Execution state lives in memory, so a run interrupted by a server restart is marked failed on startup.
- **No web research.** The capability is shown as unavailable, and research requests need attached documents.
- **The bundled sample paper and CSV are synthetic.** They were written for this demo and are labelled as such in the UI.
