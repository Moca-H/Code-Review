"""LLM provider abstraction via langchain-litellm.

All LLM calls go through `get_llm()`. Do NOT import litellm directly elsewhere.
"""

from __future__ import annotations

from typing import Any

from langchain_litellm import ChatLiteLLM


def get_llm(
    model: str,
    api_key: str | None = None,
    api_base: str | None = None,
    temperature: float = 0.0,
    max_tokens: int | None = None,
    **kwargs: Any,
) -> ChatLiteLLM:
    """Build a ChatLiteLLM client for the given model id.

    Args:
        model: litellm model id, e.g. ``"anthropic/claude-sonnet-4-6"``,
            ``"openai/gpt-4o"``, ``"deepseek/deepseek-chat"``,
            ``"gemini/gemini-2.5-pro"``, ``"ollama/qwen2.5-coder"``.
            For OpenAI-compatible custom endpoints, use ``"openai/<model>"``
            together with ``api_base``.
        api_key: Provider API key. If ``None``, litellm falls back to the
            relevant env var (``ANTHROPIC_API_KEY`` / ``OPENAI_API_KEY`` /
            ``DEEPSEEK_API_KEY`` / ...).
        api_base: Custom OpenAI-compatible endpoint
            (e.g. ``"https://api.deepseek.com"``, ``"https://openrouter.ai/api/v1"``,
            ``"http://localhost:11434"`` for Ollama).
        temperature: 0 keeps reviews reproducible.
        max_tokens: Optional output cap.
        **kwargs: Forwarded to ``ChatLiteLLM``.
    """
    params: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
    }
    if api_key is not None:
        params["api_key"] = api_key
        provider = model.split("/", 1)[0]
        provider_key_fields = {
            "anthropic": "anthropic_api_key",
            "openai": "openai_api_key",
            "azure": "azure_api_key",
            "openrouter": "openrouter_api_key",
            "cohere": "cohere_api_key",
        }
        litellm_key_fields = {
            "deepseek": "api_key",
            "dashscope": "api_key",
            "moonshot": "api_key",
            "volcengine": "api_key",
            "minimax": "api_key",
            "gemini": "api_key",
        }
        if key_field := provider_key_fields.get(provider):
            params[key_field] = api_key
        if key_field := litellm_key_fields.get(provider):
            kwargs.setdefault(key_field, api_key)
    if api_base:
        params["api_base"] = api_base
    if max_tokens is not None:
        params["max_tokens"] = max_tokens
    params.update(kwargs)
    return ChatLiteLLM(**params)