"""Unified provider interface. A provider turns (system, prompt) into text."""
from __future__ import annotations

from abc import ABC, abstractmethod


class Provider(ABC):
    name: str = ""
    label: str = ""
    env_var: str = ""   # name of the API-key env var; "" means no key needed

    @abstractmethod
    async def list_models(self) -> list[str]:
        """Return selectable model ids (may be empty if unknown)."""

    @abstractmethod
    async def complete(self, system: str, prompt: str, model: str, *, json_mode: bool = True) -> str:
        """Return the model's raw text completion. Should raise on hard failure."""
