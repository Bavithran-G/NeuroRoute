"""Report assembly and final output."""
from __future__ import annotations

import json

from app.services.orchestration.operators.base import OpContext, OpResult, operator, require
from app.services.processing import text as tx

ASPECT_TITLES = {"contributions": "Main Contributions", "limitations": "Limitations", "methods": "Methods", "results": "Results", "future_work": "Future Work"}


def _title(a: str) -> str:
    return ASPECT_TITLES.get(a, a.split(":", 1)[-1].replace("_", " ").title())


def _fmt(x):
    if isinstance(x, float):
        return f"{x:.4g}"
    return str(x)


@operator("generate_report", outputs=["report"])
def generate_report(ctx: OpContext) -> OpResult:
    inp = ctx.inputs
    fmt = ctx.config.get("format", "markdown")
    title = ctx.config.get("title") or "NeuroRoute Report"
    md: list[str] = [f"# {title}", ""]
    js: dict = {"title": title}

    validations = inp.get("validation") or {}
    llm_nodes = [k for k, p in ctx.provenance.items() if p.get("mode") == "llm"]
    det_nodes = [k for k, p in ctx.provenance.items() if p.get("mode") == "deterministic"]
    if not llm_nodes:
        if inp.get("findings") or inp.get("summary"):
            what = ("extraction, TF-IDF/BM25 retrieval, cue-lexicon scoring, TextRank). No language-model inference was used. "
                    "Findings are *selected source sentences*, not generated text.")
        elif inp.get("profile"):
            what = "pandas/numpy statistics, least-squares trends, z-scores, Pearson correlation). No language-model inference was used."
        elif inp.get("math"):
            what = "whitelisted AST evaluation, exact rational verification). No language-model inference was used."
        else:
            what = "template-based outline). No language-model inference was used."
        md += ["> **Processing provenance:** every step was performed by deterministic local components (" + what, ""]
    else:
        md += [f"> **Processing provenance:** language-model nodes: {', '.join(llm_nodes)}; deterministic nodes: {len(det_nodes)}.", ""]
    js["provenance"] = {"llm_nodes": llm_nodes, "deterministic_nodes": det_nodes}

    if inp.get("doc_meta"):
        docs = inp["doc_meta"]["documents"]
        md += ["**Source:** " + "; ".join(f"{d['name']} ({d.get('pages', '?')} pages, extracted with {d['method']})" for d in docs), ""]
        js["sources"] = docs

    if inp.get("summary"):
        s = inp["summary"]
        md += ["## Overview", s.get("text", ""), f"*Method: {s.get('method')}*", ""]
        js["summary"] = s

    findings = inp.get("findings") or {}
    if findings:
        claim_support = {}
        for v in validations.values():
            for c in (v.get("details") or {}).get("claims", []):
                claim_support[c["claim"]] = c
        js["findings"] = findings
        if fmt == "table":
            md += ["## Findings", "| Aspect | Finding | Evidence | Support |", "|---|---|---|---|"]
        for a, items in findings.items():
            if fmt != "table":
                md += [f"## {_title(a)}"]
                if not items:
                    md += ["*No supported findings were identified for this aspect.*"]
            for i, f in enumerate(items, 1):
                sup = claim_support.get(f["claim"][:160])
                sup_txt = f"support {sup['support']:.2f}" if sup else "not validated"
                ev = ", ".join(f.get("evidence_chunk_ids", []))
                sec = f" · {f['section']}" if f.get("section") else ""
                if fmt == "table":
                    md.append(f"| {_title(a)} | {f['claim'].replace('|', '/')} | {ev}{sec} | {sup_txt} |")
                else:
                    md.append(f"{i}. {f['claim']}  \n   <sub>evidence: {ev}{sec} · {sup_txt}</sub>")
            md.append("")
    if inp.get("cross_references"):
        md += ["## Cross-References", *[f"- Limitation “{x['limitation'][:110]}…” relates to contribution “{x['related_contribution'][:110]}…” (shared: {', '.join(x['shared_terms'])})" for x in inp["cross_references"]], ""]
        js["cross_references"] = inp["cross_references"]

    if inp.get("profile"):
        p = inp["profile"]
        ds = inp.get("dataset", {})
        md += ["## Dataset", f"{ds.get('name', '')}: {p['n_rows']} rows, {len(ds.get('columns', []))} columns, {p['missing_total']} missing cells.", "",
               "| Column | Mean | Std | Min | Max |", "|---|---|---|---|---|"]
        md += [f"| {c} | {_fmt(s['mean'])} | {_fmt(s['std'])} | {_fmt(s['min'])} | {_fmt(s['max'])} |" for c, s in p["numeric"].items()]
        md.append("")
        js["profile"] = p
    if inp.get("trends"):
        md += ["## Trends (least squares)", *[f"- **{c}**: {t['direction']} (slope {t['slope']:.4g}/{t['x_unit'].split()[0]}, R² {t['r2']:.2f}"
                                               + (f", {t['pct_change_first_last']:+.1f}% first→last" if t["pct_change_first_last"] is not None else "") + ")" for c, t in inp["trends"].items()], ""]
        js["trends"] = inp["trends"]
    if inp.get("anomalies") is not None and "anomalies" in inp:
        total = sum(len(v) for v in inp["anomalies"].values())
        md += ["## Anomalies (|z| > 3)", f"{total} anomalous observations." if total else "No observations exceeded |z| > 3."]
        md += [f"- {c}: " + ", ".join(f"{a['at']} ({a['value']:.4g}, z={a['z']})" for a in v) for c, v in inp["anomalies"].items() if v]
        md.append("")
        js["anomalies"] = inp["anomalies"]
    if inp.get("correlations"):
        pairs = inp["correlations"]["pairs"][:5]
        md += ["## Correlations (Pearson)", *[f"- {p['a']} ↔ {p['b']}: r = {p['r']:.3f}" for p in pairs], ""]
        js["correlations"] = inp["correlations"]
    charts = inp.get("charts") or []
    if charts:
        md += [f"*{len(charts)} chart(s) are rendered in the results view.*", ""]
    if inp.get("math"):
        m = inp["math"]
        md += ["## Result", f"`{m['expression']}` = **{m['value']:.12g}**", ""]
        js["math"] = m
    if inp.get("draft"):
        md += [inp["draft"]["markdown"], ""]
        js["draft"] = inp["draft"]

    if validations:
        md += ["## Validation", "| Validator | Result | Score | Explanation |", "|---|---|---|---|"]
        for k, v in validations.items():
            md.append(f"| {k} | {'passed' if v['passed'] else 'FAILED'} | {v['score']:.2f} | {v['explanation']} |")
        md.append("")
    js["validation"] = validations
    markdown = "\n".join(md)
    report = {"markdown": markdown, "json": js, "format": fmt, "charts": charts}
    if fmt == "json":
        report["rendered"] = json.dumps(js, indent=2, default=str)
    return OpResult({"report": report}, input_tokens=tx.count_tokens(json.dumps(findings, default=str)) if findings else 0, output_tokens=tx.count_tokens(markdown))


@operator("final_output", inputs=["report"], outputs=["result"])
def final_output(ctx: OpContext) -> OpResult:
    rep = require(ctx, "report")
    return OpResult({"result": rep}, input_tokens=0, output_tokens=0)
