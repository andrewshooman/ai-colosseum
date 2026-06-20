"""Run a bout: compile rulesets, step the arena to completion, record frames.

Pure + deterministic: same (arena, rulesets, seed) -> identical result + replay.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .ruleset import compile_ruleset, validate


@dataclass
class BoutOutcome:
    result: object              # arenas.base.MatchResult
    frames: list[dict] = field(default_factory=list)
    seed: int = 0
    errors: dict[int, list[str]] = field(default_factory=dict)  # agent_idx -> validation errors


def run_bout(arena, rulesets: list[dict], seed: int, record: bool = True) -> BoutOutcome:
    """rulesets[i] is the raw JSON ruleset authored by fighter i."""
    errors = {}
    compiled = []
    for i, rs in enumerate(rulesets):
        errs = validate(rs, arena)
        if errs:
            errors[i] = errs
        # A failed ruleset still gets a no-op so the sim can run; it will lose.
        compiled.append([] if errs else compile_ruleset(rs))

    state = arena.initial_state(seed, compiled)
    frames = [arena.render_frame(state)] if record else []

    while not arena.is_over(state):
        state = arena.step(state)
        if record:
            frames.append(arena.render_frame(state))

    return BoutOutcome(result=arena.result(state), frames=frames, seed=seed, errors=errors)


def run_match(arena_factory, rulesets: list[dict], seeds: list[int]) -> list[BoutOutcome]:
    """Best-of-N: one fresh arena instance + bout per seed."""
    return [run_bout(arena_factory(), rulesets, s) for s in seeds]
