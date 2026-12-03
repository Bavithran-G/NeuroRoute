"""Deterministic text-processing primitives used by local components.

Everything here is real computation (regex segmentation, TF-IDF, BM25, TextRank,
cue-lexicon scoring). None of it is a language model, and the rest of the system
labels its outputs as deterministic.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable

import numpy as np

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-']+|\d+(?:\.\d+)?%?")
SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")

STOPWORDS = set(
    """a an the and or of to in on for with by from as at is are was were be been being this that these those it its
    we our us you your they their them he she his her i me my not no but if then than so such into over under about
    can could may might will would should do does did done has have had which who whom whose what when where why how
    also more most other some any each both all very via using use used upon within without between per et al""".split()
)

HEADING_ALIASES = {
    "abstract": "Abstract",
    "introduction": "Introduction",
    "background": "Background",
    "related work": "Related Work",
    "method": "Methods",
    "methods": "Methods",
    "methodology": "Methods",
    "approach": "Methods",
    "experiments": "Experiments",
    "experimental setup": "Experiments",
    "evaluation": "Evaluation",
    "results": "Results",
    "discussion": "Discussion",
    "limitations": "Limitations",
    "conclusion": "Conclusion",
    "conclusions": "Conclusion",
    "future work": "Future Work",
    "references": "References",
    "acknowledgements": "Acknowledgements",
    "acknowledgments": "Acknowledgements",
}
HEADING_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?|[IVX]+\.)?\s*(" + "|".join(sorted(map(re.escape, HEADING_ALIASES), key=len, reverse=True)) + r")\s*:?\s*$",
    re.IGNORECASE,
)

# Cue lexicons for aspect detection. Weights reflect how specific a cue is.
ASPECT_CUES: dict[str, dict[str, float]] = {
    "contributions": {
        "we propose": 3, "we introduce": 3, "we present": 2.5, "our contribution": 3, "contributions": 2.5,
        "this paper": 1.2, "novel": 1.5, "first to": 2, "we develop": 2, "we design": 1.5, "main contribution": 3,
        "we release": 2, "we show that": 1.5, "key idea": 1.5,
    },
    "limitations": {
        "limitation": 3, "limited": 2, "however": 1.2, "only": 1, "does not": 1.5, "do not": 1.2, "cannot": 1.5,
        "fails": 2, "failure": 1.5, "future work": 2, "small sample": 2.5, "restricted": 2, "bias": 1.5, "biased": 1.5,
        "not evaluated": 2.5, "remains unclear": 2, "drawback": 2.5, "weakness": 2.5, "constrained": 1.5,
        "single dataset": 2.5, "generaliz": 1.5, "caveat": 2.5, "unclear whether": 2, "not yet": 1.5, "lack": 1.5,
        "threat to validity": 3, "may not": 1.5,
    },
    "methods": {
        "we use": 1.5, "dataset": 1.5, "trained": 1.5, "architecture": 2, "we train": 2, "pipeline": 1.5,
        "algorithm": 1.5, "we collect": 2, "we apply": 1.5, "procedure": 1.5, "model": 0.8, "features": 1.2,
        "method": 1.5, "approach": 1,
    },
    "results": {
        "achieves": 2.5, "outperforms": 3, "accuracy": 2, "improvement": 2, "improves": 2, "results show": 3,
        "f1": 2, "%": 1, "baseline": 1.5, "significant": 1.5, "reduces": 1.5, "error rate": 2, "we observe": 1.5,
    },
    "future_work": {"future work": 3, "we plan": 2.5, "in future": 2.5, "extend": 1.2, "next step": 2},
}

ASPECT_QUERIES: dict[str, str] = {
    "contributions": "we propose novel contribution introduce present main contribution this paper",
    "limitations": "limitation limited however only does not cannot fails future work bias restricted drawback weakness",
    "methods": "method approach architecture dataset trained pipeline algorithm procedure",
    "results": "results achieves outperforms accuracy improvement baseline significant",
    "future_work": "future work plan extend next step",
    "summary": "abstract overview this paper we propose results conclusion",
}


def tokenize(text: str, keep_stop: bool = False) -> list[str]:
    toks = [t.lower() for t in TOKEN_RE.findall(text)]
    return toks if keep_stop else [t for t in toks if t not in STOPWORDS and len(t) > 1]


def count_tokens(text: str) -> int:
    """Local token count (word/number pieces). Not a provider tokenizer; labelled 'local_count'."""
    return len(TOKEN_RE.findall(text or ""))


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    parts = SENT_RE.split(text)
    return [p.strip() for p in parts if len(p.strip()) > 2]


def normalise_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"-\n(?=[a-z])", "", text)  # de-hyphenate line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def segment_sections(text: str) -> list[dict]:
    """Detect conventional paper headings; returns [{title, text}]. Untitled preamble -> 'Front matter'."""
    sections: list[dict] = []
    current_title, buf = "Front matter", []
    for line in text.split("\n"):
        m = HEADING_RE.match(line)
        if m and len(line.strip()) < 60:
            if buf and " ".join(buf).strip():
                sections.append({"title": current_title, "text": "\n".join(buf).strip()})
            current_title = HEADING_ALIASES[m.group(1).lower()]
            buf = []
        else:
            buf.append(line)
    if buf and " ".join(buf).strip():
        sections.append({"title": current_title, "text": "\n".join(buf).strip()})
    return sections


def chunk_text(text: str, section: str = "Body", max_words: int = 120, overlap_sentences: int = 1, start_id: int = 0) -> list[dict]:
    sents = split_sentences(text)
    chunks, cur, cur_words, idx = [], [], 0, start_id
    for s in sents:
        w = len(s.split())
        if cur and cur_words + w > max_words:
            chunks.append({"id": f"c{idx}", "section": section, "text": " ".join(cur)})
            idx += 1
            cur = cur[-overlap_sentences:] if overlap_sentences else []
            cur_words = sum(len(x.split()) for x in cur)
        cur.append(s)
        cur_words += w
    if cur:
        chunks.append({"id": f"c{idx}", "section": section, "text": " ".join(cur)})
    return chunks


# ---------------------------------------------------------------- TF-IDF
def build_tfidf(docs: list[str]) -> dict:
    """Returns a JSON-serialisable TF-IDF index: vocabulary, idf and L2-normalised sparse vectors."""
    tokenised = [tokenize(d) for d in docs]
    df: Counter = Counter()
    for toks in tokenised:
        df.update(set(toks))
    vocab = {t: i for i, t in enumerate(sorted(df))}
    n = len(docs)
    idf = [math.log((1 + n) / (1 + df[t])) + 1.0 for t in sorted(df)]
    vectors = []
    for toks in tokenised:
        tf = Counter(toks)
        vec = {vocab[t]: (c / max(1, len(toks))) * idf[vocab[t]] for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append([[k, round(v / norm, 6)] for k, v in sorted(vec.items())])
    return {"method": "tfidf", "vocabulary": vocab, "idf": [round(x, 6) for x in idf], "vectors": vectors}


def tfidf_query(index: dict, query: str) -> list[float]:
    vocab, idf = index["vocabulary"], index["idf"]
    toks = tokenize(query)
    tf = Counter(t for t in toks if t in vocab)
    if not tf:
        return [0.0] * len(index["vectors"])
    q = {vocab[t]: (c / len(toks)) * idf[vocab[t]] for t, c in tf.items()}
    qn = math.sqrt(sum(v * v for v in q.values())) or 1.0
    scores = []
    for vec in index["vectors"]:
        scores.append(sum(val * q.get(k, 0.0) for k, val in vec) / qn)
    return scores


# ---------------------------------------------------------------- BM25
def bm25_scores(docs: list[str], query: str, k1: float = 1.5, b: float = 0.75) -> list[float]:
    tokenised = [tokenize(d) for d in docs]
    n = len(docs)
    if n == 0:
        return []
    avgdl = sum(len(t) for t in tokenised) / n or 1.0
    df: Counter = Counter()
    for toks in tokenised:
        df.update(set(toks))
    q = tokenize(query)
    scores = []
    for toks in tokenised:
        tf = Counter(toks)
        s = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            s += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * len(toks) / avgdl))
        scores.append(s)
    return scores


# ---------------------------------------------------------------- TextRank
def textrank_sentences(sentences: list[str], top_n: int = 5, damping: float = 0.85, iters: int = 50) -> list[tuple[int, float]]:
    if not sentences:
        return []
    index = build_tfidf(sentences)
    n = len(sentences)
    mat = np.zeros((n, n))
    dense = []
    for vec in index["vectors"]:
        dense.append(dict(vec))
    for i in range(n):
        for j in range(i + 1, n):
            a, b = dense[i], dense[j]
            if len(a) > len(b):
                a, b = b, a
            sim = sum(v * b.get(k, 0.0) for k, v in a.items())
            mat[i, j] = mat[j, i] = sim
    row = mat.sum(axis=1)
    row[row == 0] = 1.0
    m = mat / row[:, None]
    scores = np.ones(n) / n
    for _ in range(iters):
        scores = (1 - damping) / n + damping * m.T.dot(scores)
    ranked = sorted(enumerate(scores.tolist()), key=lambda x: -x[1])[:top_n]
    return sorted(ranked, key=lambda x: x[0])


# ---------------------------------------------------------------- Cue scoring
def cue_score(sentence: str, aspect: str) -> tuple[float, list[str]]:
    low = sentence.lower()
    hits, score = [], 0.0
    for cue, w in ASPECT_CUES.get(aspect, {}).items():
        if cue in low:
            hits.append(cue)
            score += w
    return score, hits


def classify_sentence(sentence: str, aspects: Iterable[str] = ("contributions", "limitations", "methods", "results", "future_work")) -> tuple[str, float, list[str]]:
    best, best_score, best_hits = "other", 0.0, []
    for a in aspects:
        s, h = cue_score(sentence, a)
        if s > best_score:
            best, best_score, best_hits = a, s, h
    return best, best_score, best_hits


def token_overlap(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta:
        return 0.0
    return len(ta & tb) / len(ta)


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    return len(sa & sb) / len(sa | sb)


def key_terms(text: str, n: int = 8) -> list[str]:
    toks = tokenize(text)
    return [t for t, _ in Counter(toks).most_common(n)]
