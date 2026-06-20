"""Offline smoke test - runs a full match with zero API keys and zero Ollama.

    python selftest.py

Exercises the DSL parser/validator, the Gladiator arena, and the deterministic
simulation using the built-in 'house' strategies. Also asserts determinism
(same seed -> identical result). Good first thing to run, and the seed of a
future CI test (see ROADMAP.md, Checkpoint A).
"""
from __future__ import annotations

import json

from arenas import get_arena
from engine.simulation import run_bout
from providers.house import STRATEGIES


def main() -> None:
    arena = get_arena("gladiator")
    a = STRATEGIES["house-tactician"]
    b = STRATEGIES["house-berserker"]

    out1 = run_bout(get_arena("gladiator"), [a, b], seed=42)
    out2 = run_bout(get_arena("gladiator"), [a, b], seed=42)

    assert not out1.errors, f"validation errors: {out1.errors}"
    assert len(out1.frames) == len(out2.frames), "non-deterministic frame count!"
    assert out1.result.winner == out2.result.winner, "non-deterministic winner!"

    r = out1.result
    print(f"Tactician vs Berserker  ->  winner={r.winner} ({r.reason})")
    print(f"  ticks={len(out1.frames)}  scores={json.dumps(r.scores)}")
    print("Determinism check: PASS")
    print("Self-test OK.")


if __name__ == "__main__":
    main()
