"""OpenAI provider. Unlocks when OPENAI_API_KEY is set."""
from __future__ import annotations

import httpx

from .base import Provider

API_URL = "https://api.openai.com/v1/chat/completions"
KNOWN_MODELS = ["gpt-4o", "gpt-4o-mini", "o4-mini"]


class OpenAIProvider(Provider):
    name = "openai"
    label = "OpenAI (GPT)"
    env_var = "OPENAI_API_KEY"

    async def list_models(self) -> list[str]:
        return KNOWN_MODELS

    async def complete(self, system: str, prompt: str, model: str, *, json_mode: bool = True) -> str:
        from . import get_key
        key = get_key(self.env_var)
        if not key:
            raise RuntimeError("OPENAI_API_KEY not set")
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
