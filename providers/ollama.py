"""Local Ollama provider (default, no API key needed). Talks to :11434."""
from __future__ import annotations

import os

import httpx

from .base import Provider

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")


class OllamaProvider(Provider):
    name = "ollama"
    label = "Ollama (local)"
    env_var = ""  # local, no key

    async def list_models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{OLLAMA_URL}/api/tags")
                r.raise_for_status()
                return [m["name"] for m in r.json().get("models", [])]
        except Exception:
            return []

    async def complete(self, system: str, prompt: str, model: str, *, json_mode: bool = True) -> str:
        payload = {
            "model": model,
            "system": system,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.7},
        }
        if json_mode:
            payload["format"] = "json"
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{OLLAMA_URL}/api/generate", json=payload)
            r.raise_for_status()
            return r.json().get("response", "")
