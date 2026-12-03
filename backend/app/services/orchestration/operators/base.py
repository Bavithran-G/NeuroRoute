from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.services.capabilities.catalog import Component


class OperatorError(RuntimeError):
    """Raised by an operator when it cannot produce valid output."""


@dataclass
class OpContext:
    execution_id: int
    node_key: str
    operator: str
    config: dict[str, Any]
    inputs: dict[str, Any]
    upstream: dict[str, dict]
    request: dict[str, Any]
    component: Component
    original_component_id: str
    test_faults: dict[str, Any]
    attempt: int
    provenance: dict[str, dict] = field(default_factory=dict)


@dataclass
class OpResult:
    output: dict[str, Any]
    input_tokens: int | None = None
    output_tokens: int | None = None
    token_source: str | None = "local_count"
    validation: dict | None = None  # {type, passed, score, details, explanation, failure_kind}
    processing_mode: str = "deterministic"
    notes: list[str] = field(default_factory=list)


OPERATORS: dict[str, Callable[[OpContext], OpResult]] = {}

# Operator contracts: inputs that must be produced by some ancestor, and outputs produced.
CONTRACTS: dict[str, dict[str, list[str]]] = {}


def operator(name: str, inputs: list[str] | None = None, outputs: list[str] | None = None):
    def deco(fn):
        OPERATORS[name] = fn
        CONTRACTS[name] = {"inputs": inputs or [], "outputs": outputs or []}
        return fn
    return deco


def require(ctx: OpContext, key: str):
    if key not in ctx.inputs or ctx.inputs[key] is None:
        raise OperatorError(f"missing required input '{key}'")
    return ctx.inputs[key]
