"""In-memory runtime graph used by the execution engine (persisted via ExecutionNode/ExecutionEdge)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

TERMINAL = {"completed", "failed", "skipped", "blocked"}


@dataclass
class RNode:
    key: str
    node_type: str
    name: str
    operator: str
    component_id: str
    original_component_id: str
    config: dict[str, Any]
    inputs_decl: list[str]
    outputs_decl: list[str]
    order: int
    status: str = "pending"
    attempts: int = 0
    db_id: int | None = None
    strategy_node_id: int | None = None
    added_by_replan: bool = False
    superseded_by: str | None = None
    tried: list[str] = field(default_factory=list)
    validation_failed: bool = False


@dataclass
class REdge:
    source: str
    target: str
    dependency_type: str = "data"
    condition: str | None = None
    active: bool = True
    removed: bool = False
    added_by_replan: bool = False
    db_id: int | None = None


@dataclass
class RuntimeGraph:
    nodes: dict[str, RNode]
    edges: list[REdge]

    def live_edges(self) -> list[REdge]:
        return [e for e in self.edges if not e.removed]

    def pairs(self, active_only: bool = False) -> list[tuple[str, str]]:
        return [(e.source, e.target) for e in self.live_edges() if (e.active or not active_only)]

    def in_edges(self, key: str) -> list[REdge]:
        return [e for e in self.live_edges() if e.target == key]

    def out_edges(self, key: str) -> list[REdge]:
        return [e for e in self.live_edges() if e.source == key]

    def ordered_keys(self) -> list[str]:
        return [n.key for n in sorted(self.nodes.values(), key=lambda n: n.order)]

    def next_order(self) -> int:
        return max(n.order for n in self.nodes.values()) + 1
