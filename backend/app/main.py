from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.models.schemas import TaskRequest, StrategyResponse
from app.engine.strategy_engine import generate_strategies

app = FastAPI(
    title="NeuroRoute API",
    description="Adaptive Intelligence Orchestration Engine",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "healthy",
        "service": "NeuroRoute",
        "version": "0.1.0",
    }


@app.post("/api/strategies/generate", response_model=StrategyResponse)
def create_strategies(request: TaskRequest):
    return generate_strategies(request)
