from unittest.mock import patch

import pytest

from app.core.config import settings
from app.services.capabilities.catalog import Component, provider_status
from app.services.providers import llm_adapters, llm_service


def test_provider_status_never_claims_unconfigured_models_available(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "groq_api_key", None)
    monkeypatch.setattr(settings, "cloudflare_account_id", None)
    monkeypatch.setattr(settings, "cloudflare_api_token", None)
    statuses = {p["provider"]: p for p in provider_status()}
    assert "cerebras" not in statuses
    assert "openrouter" not in statuses
    for prov in ("gemini", "groq", "cloudflare", "anthropic", "openai", "ollama"):
        assert statuses[prov]["status"] == "not_configured"
        assert statuses[prov]["models"] == 0


def test_gemini_groq_and_cloudflare_adapters_parse_real_shapes(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "fake-gem-key")
    monkeypatch.setattr(settings, "groq_api_key", "fake-groq-key")
    monkeypatch.setattr(settings, "cloudflare_account_id", "fake-cf-acc")
    monkeypatch.setattr(settings, "cloudflare_api_token", "fake-cf-tok")

    def fake_post_gemini(url, payload, headers, timeout):
        assert "gemini-2.5-flash:generateContent" in url
        return {
            "candidates": [{"content": {"parts": [{"text": "Gemini output"}]}}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 8},
        }

    with patch.object(llm_adapters, "_post", side_effect=fake_post_gemini):
        res = llm_adapters.gemini_complete("gemini-2.5-flash", "sys", "hi")
        assert res.provider == "gemini"
        assert res.text == "Gemini output"
        assert res.input_tokens == 12 and res.output_tokens == 8

    def fake_post_groq(url, payload, headers, timeout):
        assert url.endswith("/chat/completions")
        return {
            "choices": [{"message": {"content": "Groq output"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    with patch.object(llm_adapters, "_post", side_effect=fake_post_groq):
        r = llm_adapters.groq_complete("llama-3.3-70b-versatile", "sys", "hi")
        assert r.provider == "groq" and r.text == "Groq output"
        assert r.input_tokens == 10 and r.output_tokens == 5

    def fake_post_cf(url, payload, headers, timeout):
        assert "/accounts/fake-cf-acc/ai/run/@cf/meta/llama-3.1-8b-instruct" in url
        assert headers["authorization"] == "Bearer fake-cf-tok"
        return {
            "success": True,
            "result": {"response": "Cloudflare output", "usage": {"prompt_tokens": 9, "completion_tokens": 6}},
            "errors": [],
        }

    with patch.object(llm_adapters, "_post", side_effect=fake_post_cf):
        rcf = llm_adapters.cloudflare_complete("@cf/meta/llama-3.1-8b-instruct", "sys", "hi")
        assert rcf.provider == "cloudflare"
        assert rcf.text == "Cloudflare output"
        assert rcf.input_tokens == 9 and rcf.output_tokens == 6


def test_provider_errors_auth_and_unavailable_models(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "groq_api_key", None)
    monkeypatch.setattr(settings, "cloudflare_account_id", None)
    monkeypatch.setattr(settings, "cloudflare_api_token", None)

    with pytest.raises(llm_adapters.ProviderError):
        llm_adapters.gemini_complete("gemini-2.5-flash", "sys", "hi")
    with pytest.raises(llm_adapters.ProviderError):
        llm_adapters.groq_complete("llama-3.3-70b-versatile", "sys", "hi")
    with pytest.raises(llm_adapters.ProviderError):
        llm_adapters.cloudflare_complete("@cf/meta/llama-3.1-8b-instruct", "sys", "hi")

    # Connection test reports unavailable on HTTP 401/404/network error
    monkeypatch.setattr(settings, "cloudflare_account_id", "acc")
    monkeypatch.setattr(settings, "cloudflare_api_token", "bad-tok")
    with patch.object(llm_adapters, "_request_json", side_effect=llm_adapters.ProviderError("HTTP 401: Invalid token")):
        chk = llm_adapters.test_provider_connection("cloudflare")
        assert chk["ok"] is False and chk["status"] == "unavailable"
        assert "401" in chk["detail"]


def test_complete_with_fallback_switches_provider_on_rate_limit(monkeypatch):
    c1 = Component("groq/llama-3.3-70b-versatile", "groq", "llama-3.3-70b-versatile", "llm", [], [], "groq", privacy="cloud", quality_tier=3, availability="available")
    c2 = Component("cloudflare/@cf/meta/llama-3.1-8b-instruct", "cloudflare", "@cf/meta/llama-3.1-8b-instruct", "llm", [], [], "cf", privacy="cloud", quality_tier=2, availability="available")
    c3 = Component("gemini/gemini-2.5-flash", "gemini", "gemini-2.5-flash", "llm", [], [], "gemini", privacy="cloud", quality_tier=3, availability="available")
    monkeypatch.setattr(llm_service, "usable_llms", lambda privacy="standard": [c1, c2, c3])

    def fake_complete(comp, system, prompt, max_tokens=1500, timeout=60):
        if comp.provider == "groq":
            raise llm_adapters.RateLimitError("HTTP 429 rate limited")
        if comp.provider == "cloudflare":
            return llm_adapters.LLMResult("Recovered via Cloudflare", 14, 6, comp.model_name, comp.provider, 95.0)
        raise AssertionError("Should not reach Gemini when Cloudflare succeeds")

    with patch.object(llm_service, "complete", side_effect=fake_complete):
        out = llm_service.complete_with_fallback(c1, "sys", "prompt")
        assert out.provider == "cloudflare"
        assert out.text == "Recovered via Cloudflare"

    with patch.object(llm_service, "complete", side_effect=llm_adapters.ProviderError("down")):
        with pytest.raises(llm_adapters.ProviderError):
            llm_service.complete_with_fallback(c1, "sys", "prompt")
