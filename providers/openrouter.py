"""OpenRouter provider - one key, many cloud models. Best for variety.

Unlocks when OPENROUTER_API_KEY is set. Model ids look like 'google/gemini-flash-1.5'.
"""
from __future__ import annotations

import httpx

from .base import Provider

API_URL = "https://openrouter.ai/api/v1/chat/completions"
KNOWN_MODELS = [
    "google/gemini-flash-1.5",
    "meta-llama/llama-3.1-8b-instruct",
    "mistralai/mistral-small",
    "anthropic/claude-3.5-sonnet",
]


class OpenRouterProvider(Provider):
    name = "openrouter"
    label = "OpenRouter (many)"
    env_var = "OPENROUTER_API_KEY"

    async def list_models(self) -> list[str]:
        return KNOWN_MODELS

    async def complete(self, system: str, prompt: str, model: str, *, json_mode: bool = True) -> str:
        from . import get_key
        key = get_key(self.env_var)
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY not set")
        headers = {"Authorization": f"Bearer {key}", "content-type": "application/json"}
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(API_URL, headers=headers, json=body)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
