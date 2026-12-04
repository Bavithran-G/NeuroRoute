"""Provider-agnostic LLM calls with schema-validated structured output."""
from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.services.capabilities.catalog import Component, components, usable
from app.services.providers.llm_adapters import COMPLETE_FN, LLMResult, ProviderError, extract_json

T = TypeVar("T", bound=BaseModel)


def usable_llms(privacy: str = "standard") -> list[Component]:
    out = [c for c in components() if c.model_type == "llm" and usable(c)]
    if privacy in ("local_only", "sensitive"):
        out = [c for c in out if c.privacy == "local"]
    return sorted(out, key=lambda c: -c.quality_tier)


def complete(comp: Component, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 60) -> LLMResult:
    fn = COMPLETE_FN.get(comp.provider)
    if not fn:
        raise ProviderError(f"No adapter for provider {comp.provider}")
    return fn(comp.model_name, system, prompt, max_tokens=max_tokens, timeout=timeout)


def complete_with_fallback(
    preferred: Component,
    system: str,
    prompt: str,
    privacy: str = "standard",
    max_tokens: int = 1500,
    timeout: float = 60,
) -> LLMResult:
    """Try `preferred` first, then fall back to other usable LLMs on rate-limit/provider error."""
    candidates = [preferred] + [c for c in usable_llms(privacy) if c.id != preferred.id]
    last_err: Exception | None = None
    for comp in candidates:
        try:
            return complete(comp, system, prompt, max_tokens=max_tokens, timeout=timeout)
        except ProviderError as e:
            last_err = e
            continue
    raise last_err or ProviderError("No LLM provider succeeded")


def structured_call(comp: Component, system: str, prompt: str, schema: type[T], attempts: int = 2, timeout: float = 60) -> tuple[T, list[LLMResult]]:
    """Request JSON and validate it against `schema`. Never trusts unvalidated model JSON."""
    results: list[LLMResult] = []
    last_err: Exception | None = None
    for _ in range(attempts):
        res = complete(comp, system + "\nRespond with a single JSON object only.", prompt, timeout=timeout)
        results.append(res)
        try:
            return schema.model_validate(extract_json(res.text)), results
        except (ProviderError, ValidationError) as e:
            last_err = e
            prompt = f"{prompt}\n\nYour previous reply failed schema validation: {str(e)[:300]}. Return valid JSON."
    raise ProviderError(f"Structured output failed validation after {attempts} attempts: {last_err}")
