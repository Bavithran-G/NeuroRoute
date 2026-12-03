"""Graph validation: references, cycles, contracts and component availability."""
from __future__ import annotations

from collections import defaultdict, deque

from app.schemas.core import StrategySpec
from app.services.capabilities.catalog import component, usable
from app.services.orchestration.operators import OPERATORS


class GraphValidationError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def topological_order(keys: list[str], edges: list[tuple[str, str]]) -> list[str]:
    """Kahn's algorithm with insertion-order tie-breaking. Raises on cycles."""
    indeg = {k: 0 for k in keys}
    succ = defaultdict(list)
    for s, t in edges:
        succ[s].append(t)
        indeg[t] += 1
    pos = {k: i for i, k in enumerate(keys)}
    ready = deque(sorted((k for k, d in indeg.items() if d == 0), key=pos.get))
    order = []
    while ready:
        k = ready.popleft()
        order.append(k)
        for t in succ[k]:
            indeg[t] -= 1
            if indeg[t] == 0:
                ready.append(t)
        ready = deque(sorted(ready, key=pos.get))
    if len(order) != len(keys):
        cyc = [k for k, d in indeg.items() if d > 0]
        raise GraphValidationError([f"cycle detected involving: {', '.join(cyc)}"])
    return order


def ancestors(key: str, edges: list[tuple[str, str]]) -> set[str]:
    pred = defaultdict(set)
    for s, t in edges:
        pred[t].add(s)
    seen, stack = set(), [key]
    while stack:
        for p in pred[stack.pop()]:
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


def descendants(key: str, edges: list[tuple[str, str]]) -> set[str]:
    return ancestors(key, [(t, s) for s, t in edges])


def validate_spec(spec: StrategySpec, check_availability: bool = True) -> list[str]:
    """Returns warnings; raises GraphValidationError for blocking problems."""
    problems, warnings = [], []
    keys = [n.key for n in spec.nodes]
    edges = [(e.source, e.target) for e in spec.edges]
    topological_order(keys, edges)  # raises on cycle
    roots = [k for k in keys if not any(t == k for _, t in edges)]
    if len(roots) != 1:
        problems.append(f"graph must have exactly one entry node, found {roots}")
    sinks = [n for n in spec.nodes if not any(s == n.key for s, _ in edges)]
    if not any(n.node_type == "final_output" for n in sinks):
        problems.append("graph has no final_output sink")
    produced = {n.key: set(n.outputs) for n in spec.nodes}
    for n in spec.nodes:
        if n.operator not in OPERATORS:
            problems.append(f"{n.key}: unknown operator '{n.operator}'")
        comp = component(n.component_id)
        if comp is None:
            problems.append(f"{n.key}: unknown component '{n.component_id}'")
        elif n.operator not in comp.operators:
            problems.append(f"{n.key}: component {comp.id} does not implement '{n.operator}'")
        elif check_availability and not usable(comp):
            fallbacks = [f for f in n.config.get("fallbacks", []) if usable(component(f))]
            if fallbacks:
                warnings.append(f"{n.key}: {comp.id} unavailable; will fall back to {fallbacks[0]}")
            else:
                problems.append(f"{n.key}: component {comp.id} is unavailable and has no usable fallback")
        available = set().union(*(produced[a] for a in ancestors(n.key, edges))) if ancestors(n.key, edges) else set()
        missing = [i for i in n.inputs if i not in available]
        if missing:
            problems.append(f"{n.key}: input contract unsatisfied, no upstream node produces {missing}")
    if problems:
        raise GraphValidationError(problems)
    return warnings
