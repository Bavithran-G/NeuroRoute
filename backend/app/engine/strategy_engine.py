from app.models.schemas import (
    TaskRequest, Strategy, StrategyResponse, GraphNode, GraphEdge
)


def classify_task(task: str) -> str:
    text = task.lower()

    categories = {
        "coding": ["code", "program", "debug", "software", "function", "algorithm"],
        "research": ["research", "analyze", "investigate", "compare", "study"],
        "data": ["dataset", "data", "statistics", "visualization", "spreadsheet"],
        "writing": ["write", "summarize", "document", "report", "article"],
    }

    scores = {
        category: sum(word in text for word in keywords)
        for category, keywords in categories.items()
    }

    best = max(scores, key=scores.get)
    return best if scores[best] else "general"


def build_graph(steps: list[tuple[str, str, str]]) -> tuple[list[GraphNode], list[GraphEdge]]:
    nodes = [
        GraphNode(id=f"node_{i}", type=node_type, label=label, description=description)
        for i, (node_type, label, description) in enumerate(steps)
    ]

    edges = [
        GraphEdge(source=nodes[i].id, target=nodes[i + 1].id)
        for i in range(len(nodes) - 1)
    ]

    return nodes, edges


def generate_strategies(request: TaskRequest) -> StrategyResponse:
    category = classify_task(request.task)
    word_count = len(request.task.split())

    complexity = (
        "high" if word_count > 60
        else "medium" if word_count > 20
        else "low"
    )

    operations = {
        "coding": ("Code Generation", "Code Review"),
        "research": ("Information Retrieval", "Evidence Analysis"),
        "data": ("Data Processing", "Result Analysis"),
        "writing": ("Content Generation", "Quality Review"),
        "general": ("Task Processing", "Result Analysis"),
    }

    operation, validation = operations[category]

    variants = [
        {
            "id": "balanced",
            "name": "Balanced Strategy",
            "objective": "Balance quality, execution speed and resource usage.",
            "quality": 0.84,
            "reliability": 0.88,
            "latency": 1600,
            "cost": 5,
            "rationale": "Balances processing depth with execution efficiency.",
            "tradeoffs": ["Moderate execution cost", "Balanced processing depth"],
            "steps": [
                ("input", "Understand Request", "Interpret task and constraints"),
                ("planning", "Build Execution Plan", "Determine required operations"),
                ("execution", operation, "Perform the primary task"),
                ("validation", validation, "Check the generated result"),
                ("output", "Deliver Result", "Return the final output"),
            ],
        },
        {
            "id": "quality",
            "name": "Quality-First Strategy",
            "objective": "Prioritize accuracy, verification and output quality.",
            "quality": 0.96,
            "reliability": 0.94,
            "latency": 2800,
            "cost": 9,
            "rationale": "Uses deeper processing and additional verification.",
            "tradeoffs": ["Higher estimated resource usage", "Longer execution time"],
            "steps": [
                ("input", "Understand Request", "Interpret task and constraints"),
                ("planning", "Decompose Task", "Break the request into subtasks"),
                ("retrieval", "Gather Context", "Collect supporting information"),
                ("execution", operation, "Perform detailed processing"),
                ("validation", "Independent Verification", "Verify intermediate results"),
                ("refinement", "Refine Result", "Resolve detected issues"),
                ("output", "Deliver Verified Result", "Return the final output"),
            ],
        },
        {
            "id": "efficient",
            "name": "Cost-Efficient Strategy",
            "objective": "Minimize resource consumption and execution time.",
            "quality": 0.77,
            "reliability": 0.82,
            "latency": 850,
            "cost": 2,
            "rationale": "Uses a shorter processing path with essential validation.",
            "tradeoffs": ["Less processing depth", "Reduced verification"],
            "steps": [
                ("input", "Understand Request", "Identify the essential requirement"),
                ("planning", "Simplify Execution", "Select the minimum required operations"),
                ("execution", operation, "Perform streamlined processing"),
                ("validation", "Basic Validation", "Check essential output conditions"),
                ("output", "Deliver Result", "Return the final output"),
            ],
        },
    ]

    strategies = []

    for variant in variants:
        nodes, edges = build_graph(variant["steps"])

        strategies.append(
            Strategy(
                id=variant["id"],
                name=variant["name"],
                objective=variant["objective"],
                quality_score=variant["quality"],
                reliability_score=variant["reliability"],
                estimated_latency_ms=variant["latency"],
                estimated_cost_units=variant["cost"],
                rationale=variant["rationale"],
                tradeoffs=variant["tradeoffs"],
                nodes=nodes,
                edges=edges,
            )
        )

    recommended = "balanced"

    return StrategyResponse(
        request_summary=request.task,
        task_category=category,
        complexity=complexity,
        recommended_strategy_id=recommended,
        strategies=strategies,
    )
