"""Language-model provider adapters (Google Gemini, Groq, Cloudflare Workers AI, Anthropic, OpenAI, Ollama).

Uses only the Python standard library. Credentials come from backend
environment variables or encrypted per-user credentials and are never returned
by any API.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

from app.core.config import settings


class ProviderError(RuntimeError):
    pass


class RateLimitError(ProviderError):
    pass


class QuotaExhaustedError(ProviderError):
    pass


@dataclass
class LLMResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    model: str
    provider: str
    latency_ms: float


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _request_json(
    url: str,
    payload: dict | None,
    headers: dict[str, str],
    timeout: float,
    method: str = "POST",
    retries: int = 2,
) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    req_headers = {"accept": "application/json", "user-agent": "NeuroRoute/1.0", **headers}
    if body is not None:
        req_headers.setdefault("content-type", "application/json")

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed provider URLs
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:  # pragma: no cover - network
            err_body = e.read().decode(errors="ignore")[:400]
            if e.code == 429:
                low = err_body.lower()
                if "quota" in low or "billing" in low or "exceeded your current quota" in low:
                    raise QuotaExhaustedError(f"HTTP 429 quota exhausted: {err_body}") from e
                last_err = RateLimitError(f"HTTP 429 rate limited: {err_body}")
                if attempt < retries:
                    retry_after = e.headers.get("Retry-After")
                    wait_s = min(float(retry_after), 4.0) if retry_after and retry_after.isdigit() else (0.75 * (2 ** attempt))
                    time.sleep(wait_s)
                    continue
                raise last_err from e
            if e.code in (500, 502, 503, 504) and attempt < retries:
                last_err = ProviderError(f"HTTP {e.code}: {err_body}")
                time.sleep(0.5 * (2 ** attempt))
                continue
            raise ProviderError(f"HTTP {e.code}: {err_body}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:  # pragma: no cover - network
            last_err = ProviderError(f"Provider unreachable: {e}")
            if attempt < retries:
                time.sleep(0.4 * (2 ** attempt))
                continue
            raise last_err from e
    raise last_err or ProviderError("Provider request failed")


def _post(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    return _request_json(url, payload, headers, timeout, method="POST", retries=2)


def gemini_complete(
    model: str,
    system: str,
    prompt: str,
    max_tokens: int = 1500,
    timeout: float = 60,
    api_key: str | None = None,
) -> LLMResult:
    key = api_key or settings.gemini_api_key
    if not key:
        raise ProviderError("Google Gemini API key not configured")
    t0 = time.perf_counter()
    url = f"{settings.gemini_base_url.rstrip('/')}/models/{model}:generateContent?key={key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    data = _post(url, payload, {}, timeout)
    candidates = data.get("candidates") or []
    if not candidates:
        raise ProviderError(f"Gemini returned no candidates: {str(data)[:250]}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if "text" in p)
    usage = data.get("usageMetadata") or {}
    return LLMResult(
        text=text,
        input_tokens=usage.get("promptTokenCount"),
        output_tokens=usage.get("candidatesTokenCount"),
        model=model,
        provider="gemini",
        latency_ms=(time.perf_counter() - t0) * 1000,
    )


def _openai_compat_complete(
    provider: str,
    base_url: str,
    key: str | None,
    model: str,
    system: str,
    prompt: str,
    max_tokens: int = 1500,
    timeout: float = 60,
    extra_headers: dict[str, str] | None = None,
) -> LLMResult:
    if not key:
        raise ProviderError(f"{provider} API key not configured")
    t0 = time.perf_counter()
    headers = {"authorization": f"Bearer {key}", **(extra_headers or {})}
    data = _post(
        f"{base_url.rstrip('/')}/chat/completions",
        {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        },
        headers,
        timeout,
    )
    choices = data.get("choices") or []
    if not choices:
        raise ProviderError(f"{provider} returned no choices: {str(data)[:250]}")
    text = (choices[0].get("message") or {}).get("content") or ""
    usage = data.get("usage") or {}
    return LLMResult(
        text=text,
        input_tokens=usage.get("prompt_tokens"),
        output_tokens=usage.get("completion_tokens"),
        model=model,
        provider=provider,
        latency_ms=(time.perf_counter() - t0) * 1000,
    )


def openai_complete(
    model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 60, api_key: str | None = None
) -> LLMResult:
    return _openai_compat_complete(
        "openai", settings.openai_base_url, api_key or settings.openai_api_key, model, system, prompt, max_tokens, timeout
    )


def groq_complete(
    model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 60, api_key: str | None = None
) -> LLMResult:
    return _openai_compat_complete(
        "groq", settings.groq_base_url, api_key or settings.groq_api_key, model, system, prompt, max_tokens, timeout
    )


def cloudflare_complete(
    model: str,
    system: str,
    prompt: str,
    max_tokens: int = 1500,
    timeout: float = 60,
    api_key: str | None = None,
    account_id: str | None = None,
) -> LLMResult:
    acc = account_id or settings.cloudflare_account_id
    tok = api_key or settings.cloudflare_api_token
    if not acc or not tok:
        raise ProviderError("Cloudflare Workers AI Account ID and API token not configured")
    t0 = time.perf_counter()
    url = f"{settings.cloudflare_base_url.rstrip('/')}/accounts/{acc}/ai/run/{model}"
    data = _post(
        url,
        {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        },
        {"authorization": f"Bearer {tok}"},
        timeout,
    )
    if data.get("success") is False:
        errs = data.get("errors") or []
        raise ProviderError(f"Cloudflare API error: {errs[:2]}")
    result = data.get("result") or {}
    text = result.get("response") or ""
    if not text and isinstance(result.get("choices"), list) and result["choices"]:
        text = (result["choices"][0].get("message") or {}).get("content") or ""
    usage = result.get("usage") or {}
    return LLMResult(
        text=text,
        input_tokens=usage.get("prompt_tokens"),
        output_tokens=usage.get("completion_tokens"),
        model=model,
        provider="cloudflare",
        latency_ms=(time.perf_counter() - t0) * 1000,
    )


def anthropic_complete(
    model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 60, api_key: str | None = None
) -> LLMResult:
    key = api_key or settings.anthropic_api_key
    if not key:
        raise ProviderError("Anthropic API key not configured")
    t0 = time.perf_counter()
    data = _post(
        f"{settings.anthropic_base_url.rstrip('/')}/v1/messages",
        {"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": prompt}]},
        {"x-api-key": key, "anthropic-version": "2023-06-01"},
        timeout,
    )
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    usage = data.get("usage", {})
    return LLMResult(text, usage.get("input_tokens"), usage.get("output_tokens"), model, "anthropic", (time.perf_counter() - t0) * 1000)


def ollama_complete(
    model: str, system: str, prompt: str, max_tokens: int = 1500, timeout: float = 120, api_key: str | None = None
) -> LLMResult:
    host = api_key or settings.ollama_host
    if not host:
        raise ProviderError("Ollama host not configured")
    t0 = time.perf_counter()
    data = _post(
        f"{host.rstrip('/')}/api/chat",
        {
            "model": model,
            "stream": False,
            "options": {"num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        },
        {},
        timeout,
    )
    return LLMResult(
        data.get("message", {}).get("content", ""),
        data.get("prompt_eval_count"),
        data.get("eval_count"),
        model,
        "ollama",
        (time.perf_counter() - t0) * 1000,
    )


def ollama_reachable(timeout: float = 1.5) -> tuple[bool, str]:
    if not settings.ollama_host:
        return False, "NEURO_OLLAMA_HOST not set"
    try:
        with urllib.request.urlopen(f"{settings.ollama_host.rstrip('/')}/api/tags", timeout=timeout) as r:  # noqa: S310
            json.loads(r.read().decode())
        return True, "reachable"
    except Exception as e:  # pragma: no cover - network
        return False, f"unreachable: {e}"


def test_provider_connection(provider: str, api_key: str | None = None, timeout: float = 8.0) -> dict:
    """Perform a real, non-token-spending connectivity and auth check against a provider."""
    checked_at = _now_iso()
    t0 = time.perf_counter()
    try:
        if provider == "gemini":
            key = api_key or settings.gemini_api_key
            if not key:
                return {"provider": provider, "ok": False, "status": "not_configured", "detail": "NEURO_GEMINI_API_KEY not set", "latency_ms": None, "discovered_models": [], "checked_at": checked_at}
            data = _request_json(f"{settings.gemini_base_url.rstrip('/')}/models?key={key}", None, {}, timeout, method="GET", retries=0)
            models = [m.get("name", "").replace("models/", "") for m in (data.get("models") or [])[:12]]
            return {"provider": provider, "ok": True, "status": "available", "detail": f"Connected ({len(data.get('models') or [])} models listed)", "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "discovered_models": models, "checked_at": checked_at}

        if provider in ("groq", "openai"):
            cfg = {
                "groq": (settings.groq_api_key, settings.groq_base_url, "NEURO_GROQ_API_KEY"),
                "openai": (settings.openai_api_key, settings.openai_base_url, "NEURO_OPENAI_API_KEY"),
            }[provider]
            key = api_key or cfg[0]
            if not key:
                return {"provider": provider, "ok": False, "status": "not_configured", "detail": f"{cfg[2]} not set", "latency_ms": None, "discovered_models": [], "checked_at": checked_at}
            data = _request_json(f"{cfg[1].rstrip('/')}/models", None, {"authorization": f"Bearer {key}"}, timeout, method="GET", retries=0)
            models = [m.get("id", "") for m in (data.get("data") or [])[:12]]
            return {"provider": provider, "ok": True, "status": "available", "detail": f"Connected ({len(data.get('data') or [])} models listed)", "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "discovered_models": models, "checked_at": checked_at}

        if provider == "cloudflare":
            acc = settings.cloudflare_account_id
            tok = api_key or settings.cloudflare_api_token
            if not acc or not tok:
                return {"provider": provider, "ok": False, "status": "not_configured", "detail": "NEURO_CLOUDFLARE_ACCOUNT_ID and NEURO_CLOUDFLARE_API_TOKEN not set", "latency_ms": None, "discovered_models": [], "checked_at": checked_at}
            data = _request_json(
                f"{settings.cloudflare_base_url.rstrip('/')}/accounts/{acc}/ai/models/search?per_page=10",
                None,
                {"authorization": f"Bearer {tok}"},
                timeout,
                method="GET",
                retries=0,
            )
            models = [m.get("name", "") for m in (data.get("result") or [])[:12]]
            return {"provider": provider, "ok": True, "status": "available", "detail": f"Connected ({len(data.get('result') or [])} models listed)", "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "discovered_models": models, "checked_at": checked_at}

        if provider == "anthropic":
            key = api_key or settings.anthropic_api_key
            if not key:
                return {"provider": provider, "ok": False, "status": "not_configured", "detail": "NEURO_ANTHROPIC_API_KEY not set", "latency_ms": None, "discovered_models": [], "checked_at": checked_at}
            data = _request_json(f"{settings.anthropic_base_url.rstrip('/')}/v1/models", None, {"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout, method="GET", retries=0)
            models = [m.get("id", "") for m in (data.get("data") or [])[:12]]
            return {"provider": provider, "ok": True, "status": "available", "detail": "Connected to Anthropic API", "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "discovered_models": models, "checked_at": checked_at}

        if provider == "ollama":
            ok, detail = ollama_reachable(timeout=min(timeout, 3.0))
            return {"provider": provider, "ok": ok, "status": "available" if ok else ("not_configured" if not settings.ollama_host else "unavailable"), "detail": detail, "latency_ms": round((time.perf_counter() - t0) * 1000, 1) if ok else None, "discovered_models": [], "checked_at": checked_at}

        return {"provider": provider, "ok": False, "status": "unavailable", "detail": f"Unknown provider '{provider}'", "latency_ms": None, "discovered_models": [], "checked_at": checked_at}
    except ProviderError as e:
        return {"provider": provider, "ok": False, "status": "unavailable", "detail": str(e), "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "discovered_models": [], "checked_at": checked_at}


COMPLETE_FN = {
    "gemini": gemini_complete,
    "groq": groq_complete,
    "cloudflare": cloudflare_complete,
    "anthropic": anthropic_complete,
    "openai": openai_complete,
    "ollama": ollama_complete,
}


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
