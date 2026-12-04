"""Runtime configuration. All credentials are read from environment variables on the backend only."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


def _load_dotenv() -> None:
    """Minimal .env loader (no extra dependency). Existing env vars win."""
    for candidate in (PROJECT_DIR / ".env", BACKEND_DIR / ".env"):
        if not candidate.exists():
            continue
        for line in candidate.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _float_or_none(name: str) -> float | None:
    raw = os.environ.get(name, "").strip()
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


@dataclass
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "NEURO_DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'data' / 'neuroroute.db'}"
        )
    )
    upload_dir: Path = field(default_factory=lambda: Path(os.environ.get("NEURO_UPLOAD_DIR", BACKEND_DIR / "data" / "uploads")))
    sample_dir: Path = BACKEND_DIR / "data" / "samples"
    frontend_dist: Path = PROJECT_DIR / "frontend" / "dist"
    max_upload_mb: float = float(os.environ.get("NEURO_MAX_UPLOAD_MB", "15"))
    allowed_extensions: tuple[str, ...] = (".pdf", ".txt", ".md", ".csv")
    node_timeout_s: float = float(os.environ.get("NEURO_NODE_TIMEOUT_S", "60"))
    max_parallel_nodes: int = int(os.environ.get("NEURO_MAX_PARALLEL", "4"))

    # Provider credentials (never sent to the frontend)
    gemini_api_key: str | None = field(default_factory=lambda: os.environ.get("NEURO_GEMINI_API_KEY") or None)
    gemini_base_url: str = field(default_factory=lambda: os.environ.get("NEURO_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"))
    gemini_models: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.environ.get("NEURO_GEMINI_MODELS", "gemini-2.5-flash,gemini-2.0-flash").split(",") if m.strip()]
    )
    groq_api_key: str | None = field(default_factory=lambda: os.environ.get("NEURO_GROQ_API_KEY") or None)
    groq_base_url: str = field(default_factory=lambda: os.environ.get("NEURO_GROQ_BASE_URL", "https://api.groq.com/openai/v1"))
    groq_models: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.environ.get("NEURO_GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b").split(",") if m.strip()]
    )
    cloudflare_account_id: str | None = field(default_factory=lambda: os.environ.get("NEURO_CLOUDFLARE_ACCOUNT_ID") or None)
    cloudflare_api_token: str | None = field(default_factory=lambda: os.environ.get("NEURO_CLOUDFLARE_API_TOKEN") or None)
    cloudflare_base_url: str = field(default_factory=lambda: os.environ.get("NEURO_CLOUDFLARE_BASE_URL", "https://api.cloudflare.com/client/v4"))
    cloudflare_models: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.environ.get("NEURO_CLOUDFLARE_MODELS", "@cf/meta/llama-3.1-8b-instruct,@cf/meta/llama-3.3-70b-instruct-fp8-fast").split(",") if m.strip()]
    )
    anthropic_api_key: str | None = field(default_factory=lambda: os.environ.get("NEURO_ANTHROPIC_API_KEY") or None)
    anthropic_base_url: str = field(default_factory=lambda: os.environ.get("NEURO_ANTHROPIC_BASE_URL", "https://api.anthropic.com"))
    anthropic_models: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.environ.get("NEURO_ANTHROPIC_MODELS", "claude-sonnet-5-5,claude-haiku-5-5").split(",") if m.strip()]
    )
    openai_api_key: str | None = field(default_factory=lambda: os.environ.get("NEURO_OPENAI_API_KEY") or None)
    openai_base_url: str = field(default_factory=lambda: os.environ.get("NEURO_OPENAI_BASE_URL", "https://api.openai.com/v1"))
    openai_models: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.environ.get("NEURO_OPENAI_MODELS", "").split(",") if m.strip()]
    )
    ollama_host: str | None = field(default_factory=lambda: os.environ.get("NEURO_OLLAMA_HOST") or None)
    ollama_models: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.environ.get("NEURO_OLLAMA_MODELS", "").split(",") if m.strip()]
    )
    # Pricing is never guessed: set USD per million tokens explicitly to enable cost accounting.
    price_overrides: dict[str, tuple[float | None, float | None]] = field(default_factory=dict)

    def price_for(self, model: str) -> tuple[float | None, float | None]:
        key = model.upper().replace("-", "_").replace(".", "_").replace(":", "_")
        return (_float_or_none(f"NEURO_PRICE_{key}_INPUT"), _float_or_none(f"NEURO_PRICE_{key}_OUTPUT"))


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
(BACKEND_DIR / "data").mkdir(parents=True, exist_ok=True)
