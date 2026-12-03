"""Overall execution confidence.

Four signals are kept distinct and never averaged into a decorative percentage:
* model-reported confidence  — only if a provider returns one (none of the
  current adapters do, so it is reported as unavailable);
* validation score            — produced by validator nodes (evidence support,
  schema checks, agreement, recomputation);
* heuristic quality score     — the structural estimate used when comparing
  strategies (pre-execution);
* overall execution confidence — an explicit state derived from the effective
  (non-superseded) validation results.
"""
from __future__ import annotations


def overall_confidence(effective: list[dict], had_failures: bool) -> dict:
    if not effective:
        return {"state": "Unverified", "basis": "no validation node ran", "validation_scores": [], "model_reported": None}
    passed = [v for v in effective if v["result"] == "passed"]
    scores = [{"type": v["type"], "score": v["score"], "result": v["result"]} for v in effective]
    content_checks = [v for v in effective if v["type"] != "structured_output"]
    if len(passed) == len(effective) and not content_checks:
        state = "Partially verified"
        basis = "only the output structure was validated; content correctness was not verified" + (" (passed after adaptive recovery)" if had_failures else "")
    elif len(passed) == len(effective):
        state = "Verified"
        basis = "all effective validations passed" + (" after adaptive recovery" if had_failures else "")
    elif passed:
        state = "Partially verified"
        basis = f"{len(passed)}/{len(effective)} effective validations passed"
    else:
        state = "Needs review"
        basis = "every effective validation failed and no permitted recovery remained"
    return {"state": state, "basis": basis, "validation_scores": scores, "model_reported": None,
            "note": "Model-reported confidence is not available from the configured components."}
