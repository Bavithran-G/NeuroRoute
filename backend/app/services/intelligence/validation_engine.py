"""Validation engine: catalogue of validators and their guarantees.

The validators themselves are executable graph operators (see
orchestration/operators). This module documents what each validates and is
used by the explainability layer and the registry UI.
"""
from __future__ import annotations

VALIDATORS = {
    "validate_evidence": {
        "type": "evidence_support",
        "checks": ["each claim shares ≥60% of its content tokens with a cited passage", "each required aspect has ≥ min_findings supported claims"],
        "failure_kinds": ["insufficient_coverage", "unsupported_claims"],
        "recovery": "additional retrieval (doubled depth, hybrid ranking, query expansion) or alternative model",
    },
    "validate_structure": {
        "type": "structured_output",
        "checks": ["findings object well-formed", "each required aspect has ≥ min_findings findings", "required keys non-empty"],
        "failure_kinds": ["insufficient_coverage", "malformed_output"],
        "recovery": "additional retrieval or alternative model",
    },
    "validate_agreement": {
        "type": "independent_agreement",
        "checks": ["evidence-set Jaccard and claim overlap between primary and independent analyses"],
        "failure_kinds": ["low_agreement"],
        "recovery": "none — disagreement is reported for review rather than forced away",
    },
    "validate_statistics": {
        "type": "statistics_recompute",
        "checks": ["means re-derived from raw sums", "OLS slopes via numpy.polyfit", "Pearson r via numpy.corrcoef"],
        "failure_kinds": ["statistics_mismatch"],
        "recovery": "none — a mismatch indicates a defect and is reported",
    },
    "verify_math": {
        "type": "exact_recompute",
        "checks": ["exact rational re-evaluation (Fraction)"],
        "failure_kinds": ["numeric_mismatch", "not_verifiable"],
        "recovery": "none",
    },
}
