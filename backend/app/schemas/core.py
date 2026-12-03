"""Pydantic schemas used both for API I/O and for validating internal structured data
(e.g. interpretations and strategy graphs) before they are persisted or executed."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TaskCategory = Literal[
    "document_analysis", "research_report", "information_extraction", "data_analysis",
    "comparison", "summarization", "mathematical_computation", "general_generation",
]
PrivacyLevel = Literal["standard", "sensitive", "local_only"]
QualityLevel = Literal["fast", "balanced", "high"]


class Preferences(BaseModel):
    quality: QualityLevel = "balanced"
    privacy: PrivacyLevel = "standard"
    max_budget_usd: float | None = Field(default=None, ge=0)
    max_latency_s: float | None = Field(default=None, gt=0)
    output_format: Literal["markdown", "json", "table"] = "markdown"


class ProcessingStep(BaseModel):
    id: str
    name: str
    capability: str
    depends_on: list[str] = []
    rationale: str


class TaskInterpretation(BaseModel):
    primary_objective: str
    task_category: TaskCategory
    category_scores: dict[str, float]
    classifier_basis: str
    aspects: list[str]
    required_capabilities: list[str]
    unavailable_capabilities: list[dict] = []
    input_requirements: list[str]
    inputs_detected: list[dict]
    expected_output: str
    output_format: Literal["markdown", "json", "table"]
    steps: list[ProcessingStep]
    validation_requirements: list[str]
    complexity: Literal["low", "medium", "high"]
    complexity_basis: str
    constraints: dict[str, Any]
    blocking_issues: list[str] = []
    warnings: list[str] = []
    interpretation_method: str
    input_token_count: int = 0

    @field_validator("aspects")
    @classmethod
    def _aspects_unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class NodeSpec(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_#\-]+$")
    node_type: Literal[
        "input", "task_classification", "document_extraction", "embedding_generation", "retrieval",
        "model_inference", "tool_execution", "data_transformation", "conditional_decision",
        "parallel_processing", "validation", "merge", "retry", "replanning", "final_output",
    ]
    name: str
    operator: str
    component_id: str
    description: str
    rationale: str = ""
    config: dict[str, Any] = {}
    inputs: list[str] = []  # contract: required input keys
    outputs: list[str] = []  # contract: produced output keys


class EdgeSpec(BaseModel):
    source: str
    target: str
    dependency_type: Literal["data", "conditional"] = "data"
    condition: str | None = None


class StrategySpec(BaseModel):
    name: str
    strategy_type: str
    description: str
    objective: str
    nodes: list[NodeSpec]
    edges: list[EdgeSpec]
    policy: dict[str, Any] = {}

    @model_validator(mode="after")
    def _check_refs(self) -> "StrategySpec":
        keys = [n.key for n in self.nodes]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate node keys")
        ks = set(keys)
        for e in self.edges:
            if e.source not in ks or e.target not in ks:
                raise ValueError(f"edge references unknown node: {e.source}->{e.target}")
            if e.dependency_type == "conditional" and not e.condition:
                raise ValueError("conditional edge requires a condition")
        return self


# ------------------------------------------------------------ API bodies
class CompareBody(BaseModel):
    strategy_ids: list[int] = Field(min_length=1, max_length=5)


class ExecutionCreate(BaseModel):
    strategy_id: int
    test_faults: dict[str, Any] = Field(default_factory=dict, description="Explicit, labelled fault injection for testing recovery.")

    @field_validator("test_faults")
    @classmethod
    def _faults(cls, v: dict) -> dict:
        allowed = {"fail_primary_extraction", "fail_node_once", "degrade_retrieval"}
        bad = set(v) - allowed
        if bad:
            raise ValueError(f"unsupported test faults: {sorted(bad)}")
        return v
