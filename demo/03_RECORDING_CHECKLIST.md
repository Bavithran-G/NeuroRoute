# NeuroRoute — Pre-Recording & Live Recording Checklist

## Before Recording
- [ ] Verify `.env` is in the project root with valid `NEURO_GEMINI_API_KEY` and `NEURO_GROQ_API_KEY` (never open `.env` on camera!).
- [ ] Start NeuroRoute backend + built UI from `backend/`:
  ```powershell
  cd backend
  python -m uvicorn app.main:app --port 8000
  ```
- [ ] Open `http://127.0.0.1:8000` in a clean browser window (`1440×900` or `1920×1080`, zoom `100%`).
- [ ] Pre-register or verify your presenter account (`presenter@neuroroute.dev`) so you can sign in smoothly in Scene A, OR clear history in **Settings** if you want a clean workspace.
- [ ] Copy the exact speaker diarization prompt to your clipboard before hitting Record:
  > `Design a real-time AI-based speaker diarization system that can process live audio streams, identify multiple speakers, distinguish overlapping speech, maintain speaker identities throughout a conversation, and generate timestamped speaker-labelled transcripts. The system should support low-latency processing, scalable deployment and reliable speaker identification. Propose a complete technical solution.`
- [ ] Close IDE panels containing `.env` or API keys.

## During Recording
- [ ] **Scene B:** Show **Model & Capability Registry** briefly to prove `gemini` and `groq` are live and `cloudflare` is honestly `not configured`.
- [ ] **Scene C:** Pause 2 seconds on **Request Understanding** to highlight `groq/openai/gpt-oss-20b` refinement before clicking **Generate strategies**.
- [ ] **Scene D:** Allow `~14–16 s` for Phase 1 three-approach generation (`gemini-2.5-flash`); narrate the problem framing while it loads, or trim dead air in editing.
- [ ] **Scene E–F:** Click through **Architecture & Workflow**, **Projected Resources**, and **Planning Consumption** tabs *before* clicking **Approve & Execute Strategy**.
- [ ] **Scene G:** State clearly that NeuroRoute is executing the approved technical design & validation graph (not deploying a live audio server).
- [ ] **Scene H:** Open **Execution trace** to show `1,961` provider-reported LLM tokens (`gemini-2.0-flash`) separated from deterministic tool counts.

## Fallback Plan (If an API Rate Limit Occurs)
- If Gemini hits a `429` rate limit during recording, NeuroRoute's `complete_with_fallback` automatically falls back to Groq (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`), or deterministic planning if all providers are unavailable. Narrate the fallback honestly as a live demonstration of NeuroRoute's resilience.
