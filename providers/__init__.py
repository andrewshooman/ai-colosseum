"""Provider registry + runtime API-key store.

Keys are read from the environment / .env at startup and can be set at runtime
via set_key() (which the Settings panel calls). Keys are never logged and never
leave this machine except to the provider's own API.
"""
from __future__ import annotations

import os

from .ollama import OllamaProvider
from .house import HouseProvider
from .anthropic import AnthropicProvider
from .openai import OpenAIProvider
from .openrouter import OpenRouterProvider

# in-memory overrides set via the Settings panel (fall back to env)
_KEY_OVERRIDES: dict[str, str] = {}

_PROVIDERS = {
    "house": HouseProvider(),
    "ollama": OllamaProvider(),
    "anthropic": AnthropicProvider(),
    "openai": OpenAIProvider(),
    "openrouter": OpenRouterProvider(),
}


def get_provider(name: str):
    if name not in _PROVIDERS:
        raise KeyError(f"unknown provider: {name!r}")
    return _PROVIDERS[name]


def get_key(env_var: str) -> str | None:
    return _KEY_OVERRIDES.get(env_var) or os.environ.get(env_var)


def set_key(provider_name: str, key: str) -> None:
    p = get_provider(provider_name)
    if not p.env_var:
        raise ValueError(f"{provider_name} does not take an API key")
    _KEY_OVERRIDES[p.env_var] = key.strip()


def provider_status() -> list[dict]:
    """Used by GET /providers to render the fighter picker (locked vs unlocked)."""
    out = []
    for name, p in _PROVIDERS.items():
        out.append({
            "name": name,
            "label": p.label,
            "needs_key": bool(p.env_var),
            "unlocked": (not p.env_var) or bool(get_key(p.env_var)),
            "env_var": p.env_var,
        })
    return out
