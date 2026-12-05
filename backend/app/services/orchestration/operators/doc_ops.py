"""Document pipeline operators (extraction, structure, retrieval, analysis, validation)."""
from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from app.services.orchestration.operators.base import OperatorError, OpContext, OpResult, operator, require
from app.services.processing import text as tx
from app.services.processing.documents import EXTRACTORS, ExtractionError


# ------------------------------------------------------------------ input
@operator("ingest_input", outputs=["request", "documents", "datasets"])
def ingest_input(ctx: OpContext) -> OpResult:
    req = ctx.request
    atts = req.get("attachments", [])
    docs = [a for a in atts if a["kind"] in ("pdf", "text")]
    data = [a for a in atts if a["kind"] == "csv"]
    for a in atts:
        if not Path(a["path"]).exists():
            raise OperatorError(f"attachment missing on disk: {a['name']}")
    out = {"request": {"text": req["text"], "preferences": req.get("preferences", {}), "output_requirements": req.get("output_requirements")},
           "documents": [{"name": d["name"], "path": d["path"], "kind": d["kind"]} for d in docs],
           "datasets": [{"name": d["name"], "path": d["path"]} for d in data]}
    return OpResult(out, input_tokens=tx.count_tokens(req["text"]), output_tokens=0)


# ------------------------------------------------------------------ extraction
@operator("extract_text", inputs=["documents"], outputs=["doc_text", "doc_meta"])
def extract_text(ctx: OpContext) -> OpResult:
    docs = require(ctx, "documents")
    if not docs:
        raise OperatorError("no documents to extract")
    fn = EXTRACTORS.get(ctx.component.id)
    if fn is None:
        raise OperatorError(f"component {ctx.component.id} is not an extractor")
    if ctx.test_faults.get("fail_primary_extraction") and ctx.component.id == ctx.original_component_id:
        raise ExtractionError("TEST FAULT (explicitly injected): primary extractor forced to fail")
    texts, meta = [], []
    for d in docs:
        t, m = fn(Path(d["path"]))
        texts.append(t if len(docs) == 1 else f"{d['name']}\n\n{t}")
        meta.append({"name": d["name"], "chars": len(t), "method": ctx.component.model_name, **m})
    full = "\n\n".join(texts)
    n = tx.count_tokens(full)
    return OpResult({"doc_text": full, "doc_meta": {"documents": meta, "tokens": n, "extractor": ctx.component.id}}, input_tokens=n, output_tokens=n)


@operator("segment_sections", inputs=["doc_text"], outputs=["sections"])
def segment_sections(ctx: OpContext) -> OpResult:
    text = require(ctx, "doc_text")
    secs = tx.segment_sections(text)
    for s in secs:
        s["tokens"] = tx.count_tokens(s["text"])
    return OpResult({"sections": secs}, input_tokens=tx.count_tokens(text), output_tokens=0,
                    notes=[f"{len(secs)} sections: {', '.join(s['title'] for s in secs)}"])


@operator("chunk_text", inputs=["doc_text"], outputs=["chunks"])
def chunk_text(ctx: OpContext) -> OpResult:
    text = require(ctx, "doc_text")
    max_words = int(ctx.config.get("max_words", 120))
    chunks = []
    secs = ctx.inputs.get("sections") or tx.segment_sections(text)
    if ctx.config.get("by_section"):
        for s in secs:
            if s["title"] in ("References", "Acknowledgements"):
                continue
            chunks += tx.chunk_text(s["text"], s["title"], max_words, start_id=len(chunks))
    else:
        body = "\n".join(s["text"] for s in secs if s["title"] not in ("References", "Acknowledgements")) or text
        chunks = tx.chunk_text(body, "Body", max_words)
    if not chunks:
        raise OperatorError("document produced no chunks")
    return OpResult({"chunks": chunks}, input_tokens=tx.count_tokens(text), output_tokens=0, notes=[f"{len(chunks)} chunks"])


@operator("embed_chunks", inputs=["chunks"], outputs=["embedding"])
def embed_chunks(ctx: OpContext) -> OpResult:
    chunks = require(ctx, "chunks")
    idx = tx.build_tfidf([c["text"] for c in chunks])
    idx["chunk_ids"] = [c["id"] for c in chunks]
    return OpResult({"embedding": idx}, input_tokens=sum(tx.count_tokens(c["text"]) for c in chunks), output_tokens=0,
                    notes=[f"TF-IDF index: {len(idx['vocabulary'])} terms x {len(chunks)} chunks"])


@operator("classify_sentences", outputs=["sentence_labels"])
def classify_sentences(ctx: OpContext) -> OpResult:
    chunks = ctx.inputs.get("chunks")
    if chunks is None:
        req = require(ctx, "request")
        chunks = [{"id": "req_0", "text": req.get("text", "")}]
    aspects = ctx.config.get("aspects") or ["contributions", "limitations", "methods", "results", "future_work"]
    doc_aspects = [a for a in aspects if a in tx.ASPECT_CUES] or ["contributions", "limitations", "methods", "results"]
    labels, counts = [], {}
    for c in chunks:
        for s in tx.split_sentences(c["text"]):
            role, score, hits = tx.classify_sentence(s, doc_aspects)
            if role != "other":
                labels.append({"chunk_id": c["id"], "sentence": s, "role": role, "score": score, "cues": hits})
                counts[role] = counts.get(role, 0) + 1
    return OpResult({"sentence_labels": {"labels": labels, "counts": counts}}, input_tokens=sum(tx.count_tokens(c["text"]) for c in chunks), output_tokens=0)


# ------------------------------------------------------------------ retrieval
def _aspect_query(aspect: str) -> str:
    if aspect.startswith("field:"):
        return aspect.split(":", 1)[1]
    return tx.ASPECT_QUERIES.get(aspect, aspect.replace("_", " "))


@operator("retrieve_evidence", inputs=["chunks"], outputs=["evidence"])
def retrieve_evidence(ctx: OpContext) -> OpResult:
    chunks = [c for c in require(ctx, "chunks") if c.get("section") not in ("References",)]
    method = ctx.config.get("method", "tfidf")
    top_k = int(ctx.config.get("top_k", 5))
    degraded = bool(ctx.test_faults.get("degrade_retrieval")) and "__r" not in ctx.node_key and "independent" not in ctx.node_key
    aspects = ctx.config.get("aspects") or ["summary"]
    extra = ctx.config.get("extra_query", {})
    labels = (ctx.inputs.get("sentence_labels") or {}).get("labels", []) if ctx.config.get("prefilter") else []
    texts = [c["text"] for c in chunks]
    index = ctx.inputs.get("embedding")
    if method in ("tfidf", "hybrid") and (not index or index.get("chunk_ids") != [c["id"] for c in chunks]):
        index = tx.build_tfidf(texts)
    evidence, meta = {}, {}
    for a in aspects:
        q = _aspect_query(a) + " " + extra.get(a, "")
        if method == "bm25":
            scores = tx.bm25_scores(texts, q)
        elif method == "tfidf":
            scores = tx.tfidf_query(index, q)
        else:  # hybrid: reciprocal rank fusion
            s1, s2 = tx.tfidf_query(index, q), tx.bm25_scores(texts, q)
            r1 = {i: r for r, i in enumerate(sorted(range(len(texts)), key=lambda i: -s1[i]))}
            r2 = {i: r for r, i in enumerate(sorted(range(len(texts)), key=lambda i: -s2[i]))}
            scores = [1 / (60 + r1[i]) + 1 / (60 + r2[i]) for i in range(len(texts))]
        cand = list(range(len(chunks)))
        if labels:
            allowed = {lab["chunk_id"] for lab in labels if lab["role"] == a}
            filtered = [i for i in cand if chunks[i]["id"] in allowed]
            if filtered:
                cand = filtered
        ranked = sorted(cand, key=lambda i: -scores[i])[:top_k]
        top = max((scores[i] for i in ranked), default=0) or 1.0
        evidence[a] = [{"chunk_id": chunks[i]["id"], "section": chunks[i]["section"], "text": chunks[i]["text"],
                        "score": round(scores[i], 5), "norm_score": round(scores[i] / top, 4)} for i in ranked if scores[i] > 0]
        if degraded and a == aspects[-1]:
            evidence[a] = []  # TEST FAULT (explicitly injected): first-pass retrieval misses this aspect entirely
        meta[a] = {"query": q.strip(), "candidates": len(cand), "returned": len(evidence[a])}
    return OpResult({"evidence": evidence, "retrieval_meta": {"method": method, "top_k": top_k, "aspects": meta, "test_fault_degraded": degraded}},
                    input_tokens=sum(tx.count_tokens(t) for t in texts), output_tokens=0,
                    notes=[f"TEST FAULT: evidence for '{aspects[-1]}' dropped"] if degraded else [])


# ------------------------------------------------------------------ analysis
FIELD_PATTERNS = {
    "date": r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? \d{4}|\d{4})\b",
    "amount": r"(?:[$€£₹]\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:usd|eur|inr|dollars|rupees))",
    "percent": r"\d+(?:\.\d+)?\s?%",
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
}


def _sentence_score(sentence: str, aspect: str) -> tuple[float, list[str]]:
    if aspect.startswith("field:"):
        field = aspect.split(":", 1)[1]
        terms = tx.tokenize(field)
        hits = [t for t in terms if t in sentence.lower()]
        score = float(len(hits))
        for key, pat in FIELD_PATTERNS.items():
            if key in field and re.search(pat, sentence, re.IGNORECASE):
                score += 2
                hits.append(f"pattern:{key}")
        return score, hits
    return tx.cue_score(sentence, aspect)


DOC_ROLES = ["contributions", "limitations", "methods", "results", "future_work"]


def _deterministic_findings(evidence: dict, aspects: list[str], max_findings: int, labels: list[dict]) -> dict:
    label_map = {(lab["chunk_id"], lab["sentence"]): lab["role"] for lab in labels}
    findings = {}
    for a in aspects:
        cands = []
        for ev in evidence.get(a, []):
            for s in tx.split_sentences(ev["text"]):
                cue, hits = _sentence_score(s, a)
                if cue <= 0:
                    continue
                if a in tx.ASPECT_CUES:
                    # role exclusivity: a sentence whose cues point more strongly to another role is not used for this aspect
                    rivals = max((tx.cue_score(s, r)[0] for r in DOC_ROLES if r != a), default=0.0)
                    if rivals > cue or cue < 1.5:
                        continue
                boost = 1.0 if label_map.get((ev["chunk_id"], s)) == a else 0.0
                cands.append({"claim": s, "evidence_chunk_ids": [ev["chunk_id"]], "section": ev["section"],
                              "score": round(cue + 2 * ev.get("norm_score", 0) + boost, 3), "cues": hits})
        cands.sort(key=lambda c: -c["score"])
        chosen = []
        for c in cands:
            if any(tx.jaccard(tx.tokenize(c["claim"]), tx.tokenize(x["claim"])) > 0.7 for x in chosen):
                continue
            chosen.append(c)
            if len(chosen) >= max_findings:
                break
        findings[a] = chosen
    return findings


class _LLMFinding(BaseModel):
    claim: str = Field(min_length=3)
    evidence_chunk_ids: list[str] = Field(min_length=1)


class _LLMFindings(BaseModel):
    findings: dict[str, list[_LLMFinding]]


@operator("analyze_aspects", inputs=["evidence"], outputs=["findings"])
def analyze_aspects(ctx: OpContext) -> OpResult:
    evidence = require(ctx, "evidence")
    aspects = ctx.config.get("aspects") or list(evidence)
    max_f = int(ctx.config.get("max_findings", 5))
    out_key = ctx.config.get("output_key", "findings")
    if ctx.test_faults.get("fail_node_once") == ctx.node_key and ctx.attempt == 1:
        raise OperatorError("TEST FAULT (explicitly injected): first attempt forced to fail")
    tokens_in = sum(tx.count_tokens(e["text"]) for a in aspects for e in evidence.get(a, []))
    if ctx.component.model_type == "llm":
        from app.services.providers.llm_service import structured_call

        passages = "\n".join(f"[{e['chunk_id']}] ({e['section']}) {e['text']}" for a in aspects for e in evidence.get(a, []))
        parsed, results = structured_call(
            ctx.component,
            "You are an analytical component inside an orchestration engine. Use ONLY the passages provided. "
            "Return {\"findings\": {aspect: [{\"claim\": str, \"evidence_chunk_ids\": [chunk ids]}]}}.",
            f"Aspects: {', '.join(aspects)} (max {max_f} findings each).\nPassages:\n{passages}", _LLMFindings,
        )
        findings = {a: [{"claim": f.claim, "evidence_chunk_ids": f.evidence_chunk_ids, "section": None, "score": None, "cues": []}
                        for f in parsed.findings.get(a, [])][:max_f] for a in aspects}
        return OpResult({out_key: findings}, input_tokens=sum(r.input_tokens or 0 for r in results), output_tokens=sum(r.output_tokens or 0 for r in results),
                        token_source="provider_reported", processing_mode="llm")
    labels = (ctx.inputs.get("sentence_labels") or {}).get("labels", [])
    findings = _deterministic_findings(evidence, aspects, max_f, labels)
    return OpResult({out_key: findings}, input_tokens=tokens_in, output_tokens=sum(tx.count_tokens(f["claim"]) for v in findings.values() for f in v),
                    notes=["extractive: findings are source sentences selected by cue score + retrieval rank"])


@operator("summarize", inputs=["chunks"], outputs=["summary"])
def summarize(ctx: OpContext) -> OpResult:
    n = int(ctx.config.get("sentences", 4))
    if ctx.config.get("source") == "evidence" and ctx.inputs.get("evidence"):
        texts = [e["text"] for v in ctx.inputs["evidence"].values() for e in v]
    else:
        texts = [c["text"] for c in require(ctx, "chunks")]
    sents = list(dict.fromkeys(s for t in texts for s in tx.split_sentences(t)))
    tok = sum(tx.count_tokens(s) for s in sents)
    if ctx.component.model_type == "llm":
        from app.services.providers.llm_service import complete

        res = complete(ctx.component, "Summarise faithfully using only the given text.", f"Write a {n}-sentence summary:\n\n" + "\n".join(texts)[:24000])
        return OpResult({"summary": {"text": res.text.strip(), "method": ctx.component.id}}, input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                        token_source="provider_reported", processing_mode="llm")
    ranked = tx.textrank_sentences(sents, top_n=n)
    picked = [sents[i] for i, _ in ranked]
    return OpResult({"summary": {"sentences": picked, "text": " ".join(picked), "method": "TextRank (extractive)"}}, input_tokens=tok,
                    output_tokens=sum(tx.count_tokens(s) for s in picked))


@operator("cross_section_reasoning", inputs=["findings"], outputs=["findings"])
def cross_section_reasoning(ctx: OpContext) -> OpResult:
    findings = require(ctx, "findings")
    seen: dict[str, tuple[str, float]] = {}
    for a, items in findings.items():
        for f in items:
            key = f["claim"]
            if key not in seen or (f.get("score") or 0) > seen[key][1]:
                seen[key] = (a, f.get("score") or 0)
    consolidated, removed = {}, 0
    for a, items in findings.items():
        keep = [f for f in items if seen[f["claim"]][0] == a]
        removed += len(items) - len(keep)
        consolidated[a] = keep
    xrefs = []
    contrib = consolidated.get("contributions", [])
    for lim in consolidated.get("limitations", []):
        lt = set(tx.tokenize(lim["claim"]))
        best = max(contrib, key=lambda c: len(lt & set(tx.tokenize(c["claim"]))), default=None)
        if best and len(lt & set(tx.tokenize(best["claim"]))) >= 2:
            xrefs.append({"limitation": lim["claim"], "related_contribution": best["claim"], "shared_terms": sorted(lt & set(tx.tokenize(best["claim"])))[:6]})
    return OpResult({"findings": consolidated, "cross_references": xrefs}, input_tokens=sum(tx.count_tokens(f["claim"]) for v in findings.values() for f in v), output_tokens=0,
                    notes=[f"removed {removed} cross-aspect duplicates; {len(xrefs)} limitation↔contribution links"])


@operator("merge", outputs=[])
def merge(ctx: OpContext) -> OpResult:
    merged = {}
    for key, out in ctx.upstream.items():
        for k, v in out.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
    return OpResult({**merged, "merged_from": sorted(ctx.upstream)}, input_tokens=0, output_tokens=0)


@operator("decide", outputs=["branch"])
def decide(ctx: OpContext) -> OpResult:
    field, test, value = ctx.config["field"], ctx.config.get("test", "truthy"), ctx.config.get("value")
    v = ctx.inputs.get(field)
    if test == "len_gte":
        ok = len(v or []) >= value
        observed = len(v or [])
    elif test == "eq":
        ok, observed = v == value, v
    else:
        ok, observed = bool(v), bool(v)
    branch = ctx.config["if_true"] if ok else ctx.config["if_false"]
    return OpResult({"branch": branch, "decision": {"field": field, "test": test, "threshold": value, "observed": observed, "branch": branch}}, input_tokens=0, output_tokens=0)


# ------------------------------------------------------------------ validation
def _validation(vtype, passed, score, details, explanation, failure_kind=None, node_key=""):
    return {"type": vtype, "passed": passed, "score": round(score, 4), "details": details, "explanation": explanation, "failure_kind": failure_kind}


def _relevant(claim: str, aspect: str) -> bool:
    """Aspect relevance: cue-lexicon match or shared terms with the aspect query (independent of the analyzer's ranking)."""
    if aspect.startswith("field:"):
        return bool(set(tx.tokenize(aspect.split(":", 1)[1])) & set(tx.tokenize(claim))) or bool(re.search(r"\d", claim))
    if aspect not in tx.ASPECT_CUES:
        return True
    return tx.cue_score(claim, aspect)[0] > 0 or len(set(tx.tokenize(tx.ASPECT_QUERIES.get(aspect, ""))) & set(tx.tokenize(claim))) >= 2


@operator("validate_evidence", inputs=["findings", "chunks"], outputs=["validation"])
def validate_evidence(ctx: OpContext) -> OpResult:
    findings = require(ctx, "findings")
    chunks = {c["id"]: c["text"] for c in require(ctx, "chunks")}
    threshold = float(ctx.config.get("threshold", 0.75))
    min_f = int(ctx.config.get("min_findings", 2))
    required = ctx.config.get("required_aspects") or list(findings)
    per_claim, unsupported = [], []
    supported_per_aspect = {}
    for a, items in findings.items():
        ok = 0
        for f in items:
            cited = [chunks.get(cid, "") for cid in f.get("evidence_chunk_ids", [])]
            support = max((tx.token_overlap(f["claim"], t) for t in cited), default=0.0)
            relevant = _relevant(f["claim"], a)
            good = support >= 0.6 and relevant
            ok += good
            per_claim.append({"aspect": a, "claim": f["claim"][:160], "support": round(support, 3), "relevant": relevant, "supported": good})
            if not good:
                unsupported.append(f["claim"][:120])
        supported_per_aspect[a] = ok
    total = len(per_claim)
    support_rate = (sum(c["supported"] for c in per_claim) / total) if total else 0.0
    coverage = {a: supported_per_aspect.get(a, 0) for a in required}
    missing = [a for a, n in coverage.items() if n < min_f]
    coverage_rate = (sum(1 for n in coverage.values() if n >= min_f) / len(coverage)) if coverage else 1.0
    score = 0.5 * support_rate + 0.5 * coverage_rate
    passed = score >= threshold and not missing
    kind = None if passed else ("insufficient_coverage" if missing else "unsupported_claims")
    expl = (f"{sum(c['supported'] for c in per_claim)}/{total} claims supported by their cited passage (token overlap ≥ 0.6) and relevant to their aspect; "
            f"aspect coverage {coverage_rate:.0%} (need ≥{min_f} supported findings each)" + (f"; missing: {', '.join(missing)}" if missing else "")
            + f". Score {score:.2f} vs threshold {threshold:.2f}.")
    v = _validation("evidence_support", passed, score, {"support_rate": round(support_rate, 4), "coverage_rate": round(coverage_rate, 4), "coverage": coverage,
                    "missing_aspects": missing, "claims": per_claim, "threshold": threshold}, expl, kind)
    return OpResult({"validation": {ctx.node_key: v}}, input_tokens=total * 30, output_tokens=0, validation=v)


@operator("validate_structure", outputs=["validation"])
def validate_structure(ctx: OpContext) -> OpResult:
    min_f = int(ctx.config.get("min_findings", 2))
    required = ctx.config.get("required_aspects") or []
    required_keys = ctx.config.get("required_keys") or []
    threshold = float(ctx.config.get("threshold", 0.6))
    checks = []
    findings = ctx.inputs.get("findings")
    if required:
        if not isinstance(findings, dict):
            checks.append({"check": "findings is an object", "ok": False})
        else:
            for a in required:
                items = findings.get(a, [])
                well_formed = all(isinstance(f.get("claim"), str) and f.get("evidence_chunk_ids") for f in items)
                checks.append({"check": f"'{a}' has ≥{min_f} well-formed findings", "ok": len(items) >= min_f and well_formed, "count": len(items)})
    for k in required_keys:
        val = ctx.inputs.get(k)
        checks.append({"check": f"'{k}' present and non-empty", "ok": bool(val)})
    score = sum(c["ok"] for c in checks) / len(checks) if checks else 1.0
    missing = [a for a in required if not any(c["ok"] for c in checks if c["check"].startswith(f"'{a}'"))]
    passed = score >= threshold and not missing and all(c["ok"] for c in checks if c["check"].endswith("non-empty"))
    v = _validation("structured_output", passed, score, {"checks": checks, "missing_aspects": missing, "threshold": threshold},
                    f"{sum(c['ok'] for c in checks)}/{len(checks)} structural checks passed" + (f"; missing: {', '.join(missing)}" if missing else "") + ".",
                    None if passed else "insufficient_coverage" if missing else "malformed_output")
    return OpResult({"validation": {ctx.node_key: v}}, input_tokens=0, output_tokens=0, validation=v)


@operator("validate_agreement", inputs=["findings", "independent_findings"], outputs=["validation"])
def validate_agreement(ctx: OpContext) -> OpResult:
    a = ctx.upstream.get(ctx.config.get("primary"), {}).get("findings") or require(ctx, "findings")
    b = ctx.upstream.get(ctx.config.get("independent"), {}).get("independent_findings") or require(ctx, "independent_findings")
    threshold = float(ctx.config.get("threshold", 0.3))
    per = {}
    for asp in set(a) | set(b):
        ca, cb = a.get(asp, []), b.get(asp, [])
        ids = tx.jaccard({i for f in ca for i in f["evidence_chunk_ids"]}, {i for f in cb for i in f["evidence_chunk_ids"]})
        claim_match = (sum(max((tx.token_overlap(x["claim"], y["claim"]) for y in cb), default=0) for x in ca) / len(ca)) if ca else (1.0 if not cb else 0.0)
        per[asp] = {"evidence_jaccard": round(ids, 3), "claim_agreement": round(claim_match, 3)}
    score = sum((v["evidence_jaccard"] + v["claim_agreement"]) / 2 for v in per.values()) / len(per) if per else 0.0
    passed = score >= threshold
    v = _validation("independent_agreement", passed, score, {"per_aspect": per, "threshold": threshold},
                    f"Agreement between primary and independent analyses: {score:.2f} (threshold {threshold:.2f}).", None if passed else "low_agreement")
    return OpResult({"validation": {ctx.node_key: v}}, input_tokens=0, output_tokens=0, validation=v)
