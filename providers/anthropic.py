"""Anthropic (Claude) provider. Unlocks when ANTHROPIC_API_KEY is set."""
from __future__ import annotations

import httpx

from .base import Provider

API_URL = "https://api.anthropic.com/v1/messages"
# A small, current default list; the UI lets you type any model id too.
KNOWN_MODELS = ["claude-opus-4-8", "claude-sonnet-4-6", "claude-haiku-4-5-20251001"]


class AnthropicProvider(Provider):
    name = "anthropic"
    label = "Anthropic (Claude)"
    env_var = "ANTHROPIC_API_KEY"

    async def list_models(self) -> list[str]:
        return KNOWN_MODELS

    async def complete(self, system: str, prompt: str, model: str, *, json_mode: bool = True) -> str:
        from . import get_key
        key = get_key(self.env_var)
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": model,
            "max_tokens": 1500,
            "system": system + ("\nReturn ONLY valid JSON." if json_mode else ""),
            "messages": [{"role": "user", "content": prompt}],
        }
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(API_URL, headers=headers, json=body)
            r.raise_for_status()
            data = r.json()
            return "".join(b.get("text", "") for b in data.get("content", []))
