"""Language-model provider adapters (Anthropic, OpenAI-compatible, Ollama).

Uses only the Python standard library. Credentials come from backend
environment variables and are never returned by any API.

NOTE: these adapters are implemented against the public HTTP APIs but were
not exercised against live endpoints in the build environment (no keys were
available). Availability is only reported when a key/host is configured, and
any provider error triggers the engine's fallback path.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.core.config import settings


class ProviderError(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    model: str
    provider: str
    latency_ms: float


def _post(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"content-type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed provider URLs
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:  # pragma: no cover - network
        raise ProviderError(f"HTTP {e.code}: {e.read().decode(errors='ignore')[:300]}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:  # pragma: no cover - network
        raise ProviderError(f"Provider unreachable: {e}") from e


def anthropic_complete(model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 60) -> LLMResult:
    if not settings.anthropic_api_key:
        raise ProviderError("Anthropic API key not configured")
    t0 = time.perf_counter()
    data = _post(
        f"{settings.anthropic_base_url.rstrip('/')}/v1/messages",
        {"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": prompt}]},
        {"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
        timeout,
    )
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    usage = data.get("usage", {})
    return LLMResult(text, usage.get("input_tokens"), usage.get("output_tokens"), model, "anthropic", (time.perf_counter() - t0) * 1000)


def openai_complete(model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 60) -> LLMResult:
    if not settings.openai_api_key:
        raise ProviderError("OpenAI API key not configured")
    t0 = time.perf_counter()
    data = _post(
        f"{settings.openai_base_url.rstrip('/')}/chat/completions",
        {"model": model, "max_tokens": max_tokens, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
        {"authorization": f"Bearer {settings.openai_api_key}"},
        timeout,
    )
    text = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    return LLMResult(text, usage.get("prompt_tokens"), usage.get("completion_tokens"), model, "openai", (time.perf_counter() - t0) * 1000)


def ollama_complete(model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 120) -> LLMResult:
    if not settings.ollama_host:
        raise ProviderError("Ollama host not configured")
    t0 = time.perf_counter()
    data = _post(
        f"{settings.ollama_host.rstrip('/')}/api/chat",
        {"model": model, "stream": False, "options": {"num_predict": max_tokens},
         "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
        {},
        timeout,
    )
    return LLMResult(data.get("message", {}).get("content", ""), data.get("prompt_eval_count"), data.get("eval_count"), model, "ollama", (time.perf_counter() - t0) * 1000)


def ollama_reachable(timeout: float = 1.5) -> tuple[bool, str]:
    if not settings.ollama_host:
        return False, "NEURO_OLLAMA_HOST not set"
    try:
        with urllib.request.urlopen(f"{settings.ollama_host.rstrip('/')}/api/tags", timeout=timeout) as r:  # noqa: S310
            json.loads(r.read().decode())
        return True, "reachable"
    except Exception as e:  # pragma: no cover - network
        return False, f"unreachable: {e}"


COMPLETE_FN = {"anthropic": anthropic_complete, "openai": openai_complete, "ollama": ollama_complete}


def extract_json(text: str) -> dict:
    """Extract the first JSON object in a model response. Caller validates against a schema."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ProviderError("Model response contained no JSON object")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise ProviderError(f"Model returned invalid JSON: {e}") from e
