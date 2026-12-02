from pydantic import BaseModel, Field


class TaskRequest(BaseModel):
    task: str = Field(min_length=5, max_length=10000)
    constraints: list[str] = Field(default_factory=list)


class GraphNode(BaseModel):
    id: str
    type: str
    label: str
    description: str


class GraphEdge(BaseModel):
    source: str
    target: str


class Strategy(BaseModel):
    id: str
    name: str
    objective: str
    quality_score: float
    reliability_score: float
    estimated_latency_ms: int
    estimated_cost_units: int
    rationale: str
    tradeoffs: list[str]
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class StrategyResponse(BaseModel):
    request_summary: str
    task_category: str
    complexity: str
    recommended_strategy_id: str
    strategies: list[Strategy]
