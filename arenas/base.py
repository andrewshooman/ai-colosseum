"""Arena interface. Implement this to add a new game to The Colosseum.

The contract is deliberately tiny so the engine never has to know game rules:
the engine just calls step() until is_over(), then result(). Everything a model
is allowed to sense or do is declared by sensors() and actions(), which also
drives DSL validation and the authoring briefing.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ActionSpec:
    name: str
    description: str
    energy_cost: int = 0
    required_params: tuple[str, ...] = ()
    targets: tuple[str, ...] = ()  # valid values when a 'target' param is required


@dataclass
class MatchResult:
    winner: int | None            # index into the agents list, or None for a draw
    reason: str                   # "ko" | "timeout_hp" | "timeout_energy" | "draw" | "forfeit"
    scores: dict[int, dict]       # per-agent final telemetry


class Arena(ABC):
    id: str
    name: str
    description: str
    max_ticks: int = 300

    @abstractmethod
    def briefing(self) -> str:
        """Human/LLM-readable rules used to build the authoring prompt."""

    @abstractmethod
    def sensors(self) -> list[str]:
        """Whitelisted condition variables a ruleset may reference."""

    @abstractmethod
    def actions(self) -> list[ActionSpec]:
        """Whitelisted actions a ruleset may emit."""

    @abstractmethod
    def initial_state(self, seed: int, compiled_rulesets: list) -> dict:
        """Build the starting state. compiled_rulesets[i] is the output of
        engine.ruleset.compile_ruleset for agent i."""

    @abstractmethod
    def step(self, state: dict) -> dict:
        """Advance one deterministic tick and return the new state."""

    @abstractmethod
    def is_over(self, state: dict) -> bool:
        ...

    @abstractmethod
    def result(self, state: dict) -> MatchResult:
        ...

    @abstractmethod
    def render_frame(self, state: dict) -> dict:
        """A compact JSON snapshot the SPA can animate."""
