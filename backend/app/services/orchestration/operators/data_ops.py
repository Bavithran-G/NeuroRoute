"""Dataset, math and generation operators."""
from __future__ import annotations

import ast
import math
import operator as op
import re
from fractions import Fraction
from pathlib import Path

import numpy as np

from app.services.orchestration.operators.base import OperatorError, OpContext, OpResult, operator, require
from app.services.processing import text as tx
from app.services.processing.documents import load_csv


def _df(ctx: OpContext):
    ds = require(ctx, "dataset")
    return load_csv(Path(ds["path"])), ds


def _time_axis(df, time_col):
    import pandas as pd

    if time_col:
        parsed = pd.to_datetime(df[time_col], errors="coerce")
        if parsed.notna().mean() > 0.8:
            return (parsed - parsed.min()).dt.days.astype(float).to_numpy(), parsed.dt.strftime("%Y-%m-%d").tolist()
        nums = pd.to_numeric(df[time_col], errors="coerce")
        if nums.notna().mean() > 0.8:
            return nums.astype(float).to_numpy(), df[time_col].astype(str).tolist()
    return np.arange(len(df), dtype=float), [str(i) for i in range(len(df))]


@operator("load_dataset", inputs=["datasets"], outputs=["dataset"])
def load_dataset(ctx: OpContext) -> OpResult:
    sets = require(ctx, "datasets")
    if not sets:
        raise OperatorError("no CSV attached")
    d = sets[0]
    df = load_csv(Path(d["path"]))
    time_col = next((c for c in df.columns if re.search(r"date|time|year|month|day|period", str(c), re.I)), None)
    return OpResult({"dataset": {"name": d["name"], "path": d["path"], "n_rows": int(len(df)), "columns": [str(c) for c in df.columns],
                                 "dtypes": {str(c): str(t) for c, t in df.dtypes.items()}, "time_column": time_col,
                                 "preview": df.head(8).astype(str).to_dict(orient="records")}},
                    input_tokens=int(df.size), output_tokens=0, token_source="local_count", notes=["tokens = number of cells"])


@operator("profile_data", inputs=["dataset"], outputs=["profile"])
def profile_data(ctx: OpContext) -> OpResult:
    df, ds = _df(ctx)
    num = df.select_dtypes("number")
    cols = {}
    for c in num.columns:
        s = num[c].dropna()
        cols[str(c)] = {"mean": float(s.mean()), "std": float(s.std(ddof=1)) if len(s) > 1 else 0.0, "min": float(s.min()), "max": float(s.max()),
                        "median": float(s.median()), "missing": int(num[c].isna().sum())}
    cats = {}
    for c in df.columns:
        if c not in num.columns and str(c) != ds.get("time_column"):
            vc = df[c].astype(str).value_counts().head(5)
            cats[str(c)] = {"unique": int(df[c].nunique()), "top": {str(k): int(v) for k, v in vc.items()}}
    return OpResult({"profile": {"numeric": cols, "categorical": cats, "n_rows": int(len(df)), "missing_total": int(df.isna().sum().sum())}},
                    input_tokens=int(df.size), output_tokens=0)


def _ols(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    mask = ~np.isnan(y)
    x, y = x[mask], y[mask]
    if len(x) < 3 or np.ptp(x) == 0:
        return 0.0, float(y.mean()) if len(y) else 0.0, 0.0
    xm, ym = x.mean(), y.mean()
    slope = float(((x - xm) * (y - ym)).sum() / ((x - xm) ** 2).sum())
    intercept = float(ym - slope * xm)
    ss_res = float(((y - (slope * x + intercept)) ** 2).sum())
    ss_tot = float(((y - ym) ** 2).sum()) or 1e-12
    return slope, intercept, 1 - ss_res / ss_tot


@operator("analyze_trends", inputs=["dataset", "profile"], outputs=["trends"])
def analyze_trends(ctx: OpContext) -> OpResult:
    df, ds = _df(ctx)
    x, _ = _time_axis(df, ds.get("time_column"))
    out = {}
    for c in df.select_dtypes("number").columns:
        if str(c) == ds.get("time_column"):
            continue
        y = df[c].astype(float).to_numpy()
        slope, icpt, r2 = _ols(x, y)
        first, last = y[~np.isnan(y)][0], y[~np.isnan(y)][-1]
        pct = (last - first) / abs(first) * 100 if first else None
        direction = "increasing" if slope > 0 and r2 > 0.3 else "decreasing" if slope < 0 and r2 > 0.3 else "no clear trend"
        out[str(c)] = {"slope": slope, "intercept": icpt, "r2": round(r2, 4), "direction": direction, "pct_change_first_last": round(pct, 2) if pct is not None else None,
                       "x_unit": "days" if ds.get("time_column") else "row index"}
    return OpResult({"trends": out}, input_tokens=int(df.size), output_tokens=0)


@operator("detect_anomalies", inputs=["dataset", "profile"], outputs=["anomalies"])
def detect_anomalies(ctx: OpContext) -> OpResult:
    df, ds = _df(ctx)
    _, labels = _time_axis(df, ds.get("time_column"))
    out = {}
    for c in df.select_dtypes("number").columns:
        s = df[c].astype(float)
        sd = s.std(ddof=1)
        if not sd:
            continue
        z = (s - s.mean()) / sd
        idx = z[abs(z) > 3].index.tolist()
        out[str(c)] = [{"at": labels[i], "value": float(s[i]), "z": round(float(z[i]), 2)} for i in idx[:10]]
    return OpResult({"anomalies": out}, input_tokens=int(df.size), output_tokens=0)


@operator("analyze_correlations", inputs=["dataset", "profile"], outputs=["correlations"])
def analyze_correlations(ctx: OpContext) -> OpResult:
    df, _ = _df(ctx)
    num = df.select_dtypes("number")
    pairs = []
    if num.shape[1] >= 2:
        corr = num.corr(method="pearson")
        cols = list(corr.columns)
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                r = corr.iloc[i, j]
                if not math.isnan(r):
                    pairs.append({"a": str(cols[i]), "b": str(cols[j]), "r": round(float(r), 4)})
    pairs.sort(key=lambda p: -abs(p["r"]))
    return OpResult({"correlations": {"pairs": pairs[:10], "strong": [p for p in pairs if abs(p["r"]) >= 0.5]}}, input_tokens=int(num.size), output_tokens=0)


@operator("build_charts", inputs=["dataset", "profile"], outputs=["charts"])
def build_charts(ctx: OpContext) -> OpResult:
    df, ds = _df(ctx)
    _, labels = _time_axis(df, ds.get("time_column"))
    num_cols = [str(c) for c in df.select_dtypes("number").columns if str(c) != ds.get("time_column")]
    step = max(1, len(df) // 200)
    charts = []
    if num_cols:
        series = num_cols[:3]
        data = [{"x": labels[i], **{c: (None if math.isnan(float(df[c].iloc[i])) else round(float(df[c].iloc[i]), 4)) for c in series}} for i in range(0, len(df), step)]
        charts.append({"type": "line", "title": f"{', '.join(series)} over {ds.get('time_column') or 'rows'}", "x": "x", "series": series, "data": data})
        means = ctx.inputs.get("profile", {}).get("numeric", {})
        charts.append({"type": "bar", "title": "Column means", "x": "column", "series": ["mean"], "data": [{"column": c, "mean": round(means[c]["mean"], 4)} for c in num_cols if c in means]})
    if len(charts) < int(ctx.config.get("max_charts", 2)) and len(num_cols) >= 2:
        a, b = num_cols[0], num_cols[1]
        charts.append({"type": "scatter", "title": f"{a} vs {b}", "x": a, "series": [b], "data": [{a: float(df[a].iloc[i]), b: float(df[b].iloc[i])} for i in range(0, len(df), step)]})
    return OpResult({"charts": charts[: int(ctx.config.get("max_charts", 2)) + 1]}, input_tokens=int(df.size), output_tokens=0)


@operator("validate_statistics", inputs=["dataset", "profile"], outputs=["validation"])
def validate_statistics(ctx: OpContext) -> OpResult:
    df, ds = _df(ctx)
    tol = float(ctx.config.get("tolerance", 1e-6))
    profile = require(ctx, "profile")
    checks = []
    for c, st in profile["numeric"].items():
        vals = df[c].dropna().astype(float).to_numpy()
        manual = float(np.sum(vals) / len(vals)) if len(vals) else 0.0
        checks.append({"check": f"mean({c})", "reported": st["mean"], "recomputed": manual, "ok": abs(manual - st["mean"]) <= tol * max(1, abs(manual))})
    if ctx.config.get("full"):
        x, _ = _time_axis(df, ds.get("time_column"))
        for c, t in (ctx.inputs.get("trends") or {}).items():
            y = df[c].astype(float).to_numpy()
            m = ~np.isnan(y)
            slope = float(np.polyfit(x[m], y[m], 1)[0]) if m.sum() >= 3 and np.ptp(x[m]) else 0.0
            checks.append({"check": f"slope({c})", "reported": t["slope"], "recomputed": slope, "ok": abs(slope - t["slope"]) <= 1e-6 * max(1, abs(slope))})
        for p in (ctx.inputs.get("correlations") or {}).get("pairs", [])[:5]:
            r = float(np.corrcoef(df[p["a"]].astype(float), df[p["b"]].astype(float))[0, 1])
            checks.append({"check": f"r({p['a']},{p['b']})", "reported": p["r"], "recomputed": round(r, 4), "ok": abs(round(r, 4) - p["r"]) <= 1e-4})
    score = sum(c["ok"] for c in checks) / len(checks) if checks else 0.0
    passed = bool(checks) and score == 1.0
    v = {"type": "statistics_recompute", "passed": passed, "score": round(score, 4), "details": {"checks": checks},
         "explanation": f"{sum(c['ok'] for c in checks)}/{len(checks)} statistics matched independent recomputation.", "failure_kind": None if passed else "statistics_mismatch"}
    return OpResult({"validation": {ctx.node_key: v}}, input_tokens=int(df.size), output_tokens=0, validation=v)


# ------------------------------------------------------------------ math
_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}
_UN = {ast.UAdd: op.pos, ast.USub: op.neg}
_FUN = {"sqrt": math.sqrt, "log": math.log, "log10": math.log10, "exp": math.exp, "sin": math.sin, "cos": math.cos, "tan": math.tan, "abs": abs, "round": round}
EXPR_RE = re.compile(r"[\d\s.+\-*/^%()a-z,]+")


def _find_expression(text: str) -> str:
    low = text.lower().replace("×", "*").replace("÷", "/").replace("^", "**")
    cands = [m.group(0).strip(" ,.") for m in EXPR_RE.finditer(low)]
    cands = [c for c in cands if re.search(r"\d", c) and re.search(r"[-+*/%]|sqrt|log|exp|sin|cos|tan", c)]
    if not cands:
        raise OperatorError("no arithmetic expression found in request")
    expr = max(cands, key=len)
    expr = re.sub(r"\b(?!sqrt|log10|log|exp|sin|cos|tan|abs|round)[a-z]+\b", " ", expr).strip()
    return re.sub(r"\s+", " ", expr)


def _eval(node, exact: bool):
    if isinstance(node, ast.Expression):
        return _eval(node.body, exact)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return Fraction(str(node.value)) if exact else node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        l, r = _eval(node.left, exact), _eval(node.right, exact)
        if isinstance(node.op, ast.Pow) and exact and (not isinstance(r, Fraction) or r.denominator != 1 or abs(r) > 1000):
            raise OperatorError("non-integer power: exact verification not possible")
        if isinstance(node.op, ast.Pow) and not exact and abs(r) > 1000:
            raise OperatorError("exponent too large")
        return _BIN[type(node.op)](l, r)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
        return _UN[type(node.op)](_eval(node.operand, exact))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUN and not node.keywords:
        if exact:
            raise OperatorError("function call: exact rational verification not possible")
        return _FUN[node.func.id](*[_eval(a, exact) for a in node.args])
    raise OperatorError(f"disallowed syntax: {type(node).__name__}")


@operator("compute_math", inputs=["request"], outputs=["math"])
def compute_math(ctx: OpContext) -> OpResult:
    expr = _find_expression(require(ctx, "request")["text"])
    try:
        tree = ast.parse(expr, mode="eval")
        val = _eval(tree, exact=False)
    except ZeroDivisionError as e:
        raise OperatorError("division by zero") from e
    except SyntaxError as e:
        raise OperatorError(f"could not parse expression '{expr}'") from e
    return OpResult({"math": {"expression": expr, "value": float(val)}}, input_tokens=tx.count_tokens(expr), output_tokens=1)


@operator("verify_math", inputs=["math"], outputs=["validation"])
def verify_math(ctx: OpContext) -> OpResult:
    m = require(ctx, "math")
    try:
        exact = _eval(ast.parse(m["expression"], mode="eval"), exact=True)
        diff = abs(float(exact) - m["value"])
        passed = diff <= 1e-9 * max(1, abs(float(exact)))
        v = {"type": "exact_recompute", "passed": passed, "score": 1.0 if passed else 0.0, "details": {"exact": str(exact), "float": m["value"], "abs_diff": diff},
             "explanation": f"Exact rational result {exact} vs floating result {m['value']} (|Δ|={diff:.2e}).", "failure_kind": None if passed else "numeric_mismatch"}
    except OperatorError as e:
        v = {"type": "exact_recompute", "passed": False, "score": 0.0, "details": {"reason": str(e)}, "explanation": f"Partially verified: {e}.", "failure_kind": "not_verifiable"}
    return OpResult({"validation": {ctx.node_key: v}}, input_tokens=0, output_tokens=0, validation=v)


# ------------------------------------------------------------------ generation
@operator("generate_text", inputs=["request"], outputs=["draft"])
def generate_text(ctx: OpContext) -> OpResult:
    req = require(ctx, "request")
    if ctx.component.model_type == "llm":
        from app.services.providers.llm_service import complete_with_fallback

        interp = req.get("interpretation") or {}
        cat = interp.get("task_category", "general_generation")
        complexity = interp.get("complexity", "medium")
        sys_prompt = (
            "You are NeuroRoute's principal solutions architect and technical writer. "
            "Produce a clear, accurate, domain-tailored Markdown response for the user's request. "
            "Match the depth to the task complexity (" + str(complexity) + ", category=" + str(cat) + "): "
            "for simple questions give a concise direct answer; for engineering, ML, or business design problems "
            "provide concrete components, trade-offs, technology choices, implementation steps, and realistic resource assumptions. "
            "Never invent fake runtime measurements or claim unverified live tool outputs."
        )
        res = complete_with_fallback(ctx.component, sys_prompt, req["text"], max_tokens=1800)
        return OpResult(
            {"draft": {"markdown": res.text, "method": f"{res.provider}/{res.model}"}},
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            token_source="provider_reported",
            processing_mode="llm",
        )
    filler = {"compare", "comparison", "versus", "vs", "write", "draft", "explain", "describe", "generate", "create", "approaches", "please"}
    terms = [t for t in tx.key_terms(req["text"], 12) if t not in filler][:8]
    parts = re.split(r"\b(?:vs\.?|versus|and|or)\b|,", req["text"])
    items = [p.strip(" .?") for p in parts if 2 < len(p.strip()) < 60][:4]
    md = ["> **Deterministic outline — no language model is configured.** This is a structural scaffold derived from the request's own terms; "
          "it contains no generated reasoning. Configure a provider in `.env` for substantive content.", "", "## Scope", f"- Request: {req['text']}",
          f"- Key terms: {', '.join(terms) or '—'}", "", "## Proposed structure"]
    for t in terms[:5]:
        md.append(f"- **{t.title()}** — definition, current practice, open questions")
    if len(items) >= 2:
        md += ["", "## Comparison matrix (to be completed)", "| Criterion | " + " | ".join(items) + " |", "|---|" + "---|" * len(items)]
        for crit in ("Accuracy / quality", "Cost", "Latency", "Complexity", "Maturity"):
            md.append(f"| {crit} | " + " | ".join("—" for _ in items) + " |")
    return OpResult({"draft": {"markdown": "\n".join(md), "method": "deterministic outline template"}}, input_tokens=tx.count_tokens(req["text"]), output_tokens=len(md) * 8)
