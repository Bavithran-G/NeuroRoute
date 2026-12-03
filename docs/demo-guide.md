# Demo guide (≈ 6 minutes)

Start: `./run.sh`, then open http://127.0.0.1:8000. For a clean slate, use **Settings → Clear all requests and executions**.

## 1. Request (30 s)
On **Overview**, click **Load the demo request**. This pre-fills:

> Analyze an uploaded research paper, extract its main contributions, identify limitations, retrieve supporting evidence from the document, validate the findings and generate a structured research report.

It also attaches `synthetic_raga_paper.pdf`, which is labelled as synthetic: it was written for this demo and describes no real study. Click **Submit request**.

## 2. Understanding (40 s)
Point out:
- the category (Document Analysis) and the classifier's rule-match scores;
- the aspects (contributions, limitations, results);
- the required capabilities;
- the 9 processing steps with dependencies;
- the constraint inferred from "validate" (quality → high).

Click **Generate strategies**.

## 3. Strategy comparison (60 s)
- Three structurally different graphs:
  - **Balanced:** 9 nodes, TF-IDF.
  - **High-Accuracy:** 21 nodes, with a conditional section gate, 3 parallel aspect branches, cross-section reasoning and an independent validation path.
  - **Cost-Efficient:** 9 nodes, with a cue prefilter, BM25 and schema validation.
- The note that the local-only strategy was **dropped** because it would be identical to Balanced. Alternatives are not invented.
- The recommendation text, the comparison table and the node-level differences.
- All values are labelled as heuristic or estimated.

Click **Inspect & select** on **Balanced Analysis**. This shows that you can override the recommendation.

## 4. Graph inspector and approval (60 s)
- Click the **Evidence Validation** node and show its contract, component, selection reason, fallbacks and estimate.
- Open the **Execution sequence** tab.
- Show the **Recovery policy**: 1 retry per node, 1 automatic replan.
- Under **Controlled failure tests**, tick both boxes. They are explicit, labelled fault injection.
- Click **Approve & Execute Strategy**.

## 5. Execution monitor (90 s)
The run finishes in under a second. Click **Replay recorded events**, which replays the persisted event log at a readable pace. You'll see:
1. The primary extractor fails, retries, fails again. **Replanning (node replacement)** adds `extract__alt1` (PDFium), which succeeds.
2. Retrieval completes, but the "results" evidence was dropped (the injected fault). **Evidence Validation fails** with a score of 0.83 ("missing: results").
3. **Replanning (additional retrieval)** adds amber nodes: expanded hybrid retrieval, re-analysis and re-validation. The re-validation **passes at 1.00**.
4. The report and final output complete. Confidence is **Verified**, with the basis "all effective validations passed after adaptive recovery".

## 6. Results (60 s)
- **Final result:** the provenance banner says no LLM was used. Each finding has an evidence chunk and a support score. Show **.md / .json** download and Copy.
- **Validation panel:** the original failed validation and the recovery validation, side by side.
- **Execution trace:** expand the extractor row to see two failed attempts in telemetry with the injected-fault error.
- **Explainability:** why this strategy (the user chose a non-recommended one), why each component, why nodes failed, why it replanned, and the limitations.

## 7. Analytics and registry (40 s)
- **Performance Analytics:**
  - all figures come from persisted records;
  - filter by strategy or status;
  - the cost chart is zero and labelled accurately (local compute).
- **Registry:**
  - the deterministic components are available;
  - Anthropic, OpenAI and Ollama show *not configured*;
  - web research, vision and code execution show *unavailable*.

## Optional extras
- On **New Request**, the "Data analysis" example runs CSV profiling, trends, anomaly detection and charts. Statistics are verified by independent recomputation. The `errors` spike is detected at z ≈ 4.5.
- "Identify the limitations and future work…" on **High-Accuracy** shows an *unrecoverable* validation failure. The paper has only one future-work sentence, so one replan is tried, then stopped because the score did not improve. The result is flagged *Partially verified*.
- "Calculate (1250 * 1.18) / 3 + 2**10 - 7.5" shows **one viable strategy, with the reason**.
