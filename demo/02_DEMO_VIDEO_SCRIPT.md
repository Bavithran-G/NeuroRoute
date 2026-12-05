# NeuroRoute — Hackathon Demo Video Script (Target: 6:15)

**Note:** Timestamps are calibrated to observed live response times (`~1.3 s` for Request Understanding, `~14 s` for 3-Approach Generation, `~8 s` for Execution).

---

## Scene A — Opening (0:00 – 0:30)
1. **Timestamp:** `0:00 – 0:30`
2. **What appears on screen:** NeuroRoute Landing Page (`http://127.0.0.1:8000`) showing the animated logo, *"Don't just route intelligence. Design, execute & optimise how intelligence works."*, and the Sign In / Sign Up card.
3. **Exact action:** Pause 2 seconds on the landing page, then sign in with your pre-registered presenter account (or click **Sign In**).
4. **Exact narration:**  
   *"Hi everyone, I'm demonstrating NeuroRoute. Most AI tools today treat every problem the same way: you send a prompt to a single hardcoded model and hope for the best. There's no upfront architecture, no cost-vs-accuracy trade-off, and no verification. NeuroRoute flips that around. It's an adaptive intelligence orchestration engine: before executing anything, it analyses your problem, designs three genuinely different solution approaches, shows you their architectures, workflows, and resource estimates, and only executes the plan you approve."*
5. **Important visual element to highlight:** The NeuroRoute split-screen landing page and transition into the authenticated workspace (showing user isolation in the bottom-left sidebar).
6. **Expected result:** Authenticated workspace loads with `LLM providers enabled` (green indicator) in the sidebar.
7. **Transition:** Click **Model & Capability Registry** in the left sidebar (`0:30`).

---

## Scene B — User Request & Live Providers (0:30 – 1:10)
1. **Timestamp:** `0:30 – 1:10`
2. **What appears on screen:** Briefly show **Model & Capability Registry** (`neuroroute-local`, `gemini` connected, `groq` connected, `cloudflare` honestly marked `not configured`), then switch to **New Request**.
3. **Exact action:** Show the Registry for 5 seconds, click **New Request**, and paste the exact speaker diarization prompt into the **Request** box. Click **Submit request**.
4. **Exact narration:**  
   *"Here in the Registry, NeuroRoute only marks providers available when they actually pass live checks—Gemini and Groq are connected, while unconfigured providers are shown honestly. Now let's submit a real engineering challenge: designing a real-time AI-based speaker diarization system that handles live audio streams, overlapping speech, persistent speaker identities, and timestamped transcripts with low latency and scalable deployment."*
5. **Important visual element to highlight:** Live provider status badges (`available` vs `not configured`) and the **Submit request** button.
6. **Expected result:** Within `~1.3 s`, NeuroRoute navigates to **Stage 2 · Request Understanding**.
7. **Transition:** Keep screen on **Request Understanding** (`1:10`).

---

## Scene C — Intelligent Request Analysis (1:10 – 1:45)
1. **Timestamp:** `1:10 – 1:45`
2. **What appears on screen:** **Stage 2 · Request Understanding** showing the refined objective, `Task category: General Generation`, `Expected output: Technical design proposal`, `Method: deterministic rules + LLM refinement (groq/openai/gpt-oss-20b)`, rule-match score bars (`0.79` vs `0.21`), and `Input size: 47 tokens`.
3. **Exact action:** Hover over the **Interpretation** card and **Required capabilities**, then click **Generate strategies**.
4. **Exact narration:**  
   *"NeuroRoute immediately analysed the request using our rule classifier combined with Groq's `gpt-oss-20b` model. It identified the core objective—low-latency streaming diarization with overlap handling—classified the task, and checked required capabilities. Notice we haven't executed anything yet. Next, let's click Generate strategies to enter Phase 1 planning."*
5. **Important visual element to highlight:** `Method: deterministic rules + LLM refinement (groq/openai/gpt-oss-20b)` and the **Generate strategies** button.
6. **Expected result:** After `~14 s` (live `gemini-2.5-flash` planning), NeuroRoute navigates to **Compare execution strategies**.
7. **Transition:** Wait for the 3 strategy cards and comparison table to render (`1:45`).

---

## Scene D — Three Independent Solution Approaches (1:45 – 2:55)
1. **Timestamp:** `1:45 – 2:55`
2. **What appears on screen:** **Compare execution strategies** showing the **Recommendation** banner, the **Phase 1 Proposal Ready (Pre-Execution)** summary (`domain: audio_processing`, `planning: gemini/gemini-2.5-flash · 1841 tok · 7.43 s`), and the three cards: **Balanced Generation**, **High-Accuracy Generation (Recommended)**, and **Cost-Efficient Generation**.
3. **Exact action:** Scroll slowly past the three cards down to the **Comparison table** (`Proposed approach`, `Architecture`, `Execution workflow`, `Compute requirements`, `Quality`, `Validation depth`).
4. **Exact narration:**  
   *"Before we ever click Execute, NeuroRoute generated three genuinely different technical solutions for the speaker diarization problem. Cost-Efficient Generation avoids heavy GPU clustering—it uses threshold VAD, fast local streaming ASR, and Groq's `gpt-oss-20b` on a 2-vCPU CPU-only footprint. Balanced Generation pairs local WebRTC VAD and d-vector online clustering with `Gemini 2.0 Flash` on a single T4 GPU. High-Accuracy Generation uses neural source separation for overlapping speech, GPU-accelerated diarization, parallel ASR, and `Gemini 2.5 Flash` as a semantic arbiter on an L4/A10G GPU."*
5. **Important visual element to highlight:** The `Proposed approach`, `Execution workflow`, and `Compute requirements` rows in the comparison table.
6. **Expected result:** Clear side-by-side differences in methodology, architecture, validation (`Basic` / `Standard` / `Extensive`), and compute (`CPU-only` vs `T4` vs `L4/A10G`).
7. **Transition:** Scroll back up and click **Inspect & select** on **Balanced Generation** (`2:55`).

---

## Scene E — Architecture, Workflow & Graphs (2:55 – 3:55)
1. **Timestamp:** `2:55 – 3:55`
2. **What appears on screen:** **Stage 6–7 · Graph inspector & approval** for **Balanced Generation**.
3. **Exact action:** Show the interactive React Flow canvas briefly, then scroll down to **Phase 1 Proposal & Resource Plan (Pre-Execution)** and click the **Architecture & Workflow** tab.
4. **Exact narration:**  
   *"Inside the Strategy Inspector, we strictly separate three graphs before execution. At the top is NeuroRoute's own inference graph. Here under Architecture & Workflow, Graph 1 shows the proposed speaker diarization system architecture—WebSocket ingestion, VAD and framing, parallel speech-to-text and speaker clustering, and transcript alignment. Graph 2 shows the proposed solution's runtime workflow, and Graph 3 shows NeuroRoute's internal inference pathway. You never confuse how the proposed app works with how NeuroRoute orchestrates the request."*
5. **Important visual element to highlight:** The three rendered Mermaid diagrams (`Graph 1`, `Graph 2`, `Graph 3`) in the **Architecture & Workflow** tab.
6. **Expected result:** All three Mermaid SVG diagrams render cleanly in dark violet.
7. **Transition:** Click the **Projected Resources** tab (`3:55`).

---

## Scene F — Resource Separation: Projected vs. Planning (3:55 – 4:40)
1. **Timestamp:** `3:55 – 4:40`
2. **What appears on screen:** **Projected Resources** tab (`4–12 engineering hours`, `~1,450 tokens/task`, `4 vCPU, 16 GB RAM, 1× T4 GPU`, `0.25×–0.4× RTF`, `5–15 streams`, `$9 / $36 / $132 per month`), followed by clicking **Planning Consumption** (`gemini / gemini-2.5-flash`, `1` API call, `412` in / `1,429` out = `1,841` total tokens, `7.43 s`, cost `Unavailable`).
3. **Exact action:** Click **Projected Resources**, pause 12 seconds, then click **Planning Consumption**, pause 12 seconds.
4. **Exact narration:**  
   *"NeuroRoute strictly separates three resource measurements. Under Projected Resources, we see what implementing and operating this Balanced speaker diarization system would require: 4 vCPUs, 16 GB RAM, a T4 GPU, 5 to 15 concurrent streams, and a $9 to $132 monthly operating range. Under Planning Consumption, we see what NeuroRoute itself actually spent to design these proposals: 1 API call to Gemini 2.5 Flash, 1,841 provider-reported tokens, and 7.43 seconds. Costs are marked Unavailable because we haven't configured token pricing—nothing is ever guessed."*
5. **Important visual element to highlight:** `412 / 1429 / 1841` provider-reported planning tokens vs. `$9/mo / $36/mo / $132/mo` projected system cost.
6. **Expected result:** Clear, auditable separation between Phase 1 planning cost and target system projections.
7. **Transition:** Scroll to the right-hand **Approve & Execute Strategy** button (`4:40`).

---

## Scene G — Approve & Execute (4:40 – 5:25)
1. **Timestamp:** `4:40 – 5:25`
2. **What appears on screen:** Right-hand approval panel and **Approve & Execute Strategy** button, transitioning to the live **Execution Monitor**.
3. **Exact action:** Click **Approve & Execute Strategy**. Watch the live SSE execution graph update node statuses (`Request Input` → `Requirement Cue Extraction` → `Balanced Solution Generation` → `Selective Structure Validation` → `Deliverable` → `Final Output`).
4. **Exact narration:**  
   *"We're selecting Balanced Generation because it hits our low-latency, moderate-cost target without needing an L4 GPU cluster. Note that clicking Execute runs this exact approved plan—it doesn't regenerate a different pipeline. Our execution monitor streams real backend SSE events as each node runs. To be completely transparent: NeuroRoute is executing the technical design and validation workflow here, not deploying a live audio server."*
5. **Important visual element to highlight:** Live SSE node status transitions on the React Flow graph (`running` pulse → `completed` green) and the **View results** button activating after `~8 s`.
6. **Expected result:** All `6/6` nodes complete (`completed`, `Partially verified`).
7. **Transition:** Click **View results** (`5:25`).

---

## Scene H — Final Results & Actual Execution Analytics (5:25 – 6:05)
1. **Timestamp:** `5:25 – 6:05`
2. **What appears on screen:** **Execution Results** showing the KPI bar (`7.58 s` measured, `2,824` tokens / `1,961` LLM, `6/6` completed, `0` failed, `0` retries), the 13-section Universal Output Contract (`A`–`M`) with rendered Mermaid diagrams, and the **Execution trace** tab.
3. **Exact action:** Scroll briefly through the rendered solution (`A. Input Understanding` through `K. Actual NeuroRoute Execution Analytics`), then click **Execution trace**.
4. **Exact narration:**  
   *"Here is the final output following our Universal Output Contract. In the KPI strip and Execution Trace, we see the third resource measurement—Actual Execution Consumption: 7.58 seconds total, 1,961 provider-reported tokens from Gemini 2.0 Flash, and 863 local word-piece counts from deterministic tools, kept strictly separate from LLM tokens. Structural validation passed 1.00."*
5. **Important visual element to highlight:** `gemini-2.0-flash` (`7.30 s`, `1,961` LLM tokens) vs. deterministic nodes (`1–9 ms`, `local_count`) in the **Execution trace** table.
6. **Expected result:** Complete, auditable trace and rendered Mermaid report.
7. **Transition:** Keep on **Execution Results** or **Overview** for closing (`6:05`).

---

## Scene I — Closing (6:05 – 6:25)
1. **Timestamp:** `6:05 – 6:25`
2. **What appears on screen:** NeuroRoute **Execution Results** / **Overview**.
3. **Exact action:** Hold steady on screen.
4. **Exact narration:**  
   *"NeuroRoute turns AI from a single black-box prompt into an auditable engineering workflow: it analyses your problem, designs three distinct solution approaches with their own architectures and workflows before execution, separates planning, projected, and actual resources, and executes only what you approve. Thank you."*
5. **Expected result:** Clean, confident finish under 6.5 minutes.
