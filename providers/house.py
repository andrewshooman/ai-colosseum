"""House provider - hand-written sample strategies, no model required.

Lets you run a full match with zero API keys and zero Ollama, so the app is
demoable out of the box and the engine is testable in CI. 'Models' here are just
named canned rulesets with distinct strategies.
"""
from __future__ import annotations

import json

from .base import Provider

STRATEGIES = {
    "house-berserker": {
        "name": "Berserker",
        "author_note": "Close distance and attack relentlessly; only retreat near death.",
        "rules": [
            {"if": "enemy.dist <= 1", "do": "attack"},
            {"if": "self.hp < 20 && self.energy > 6", "do": "dash_away_from_enemy"},
            {"if": "self.energy < 8", "do": "wait"},
            {"if": "true", "do": "move_toward", "params": {"target": "enemy"}},
        ],
    },
    "house-tactician": {
        "name": "Tactician",
        "author_note": "Manage energy, grab pickups, strike only with a reserve.",
        "rules": [
            {"if": "enemy.dist <= 1 && self.energy > 10", "do": "attack"},
            {"if": "enemy.dist <= 1 && self.energy <= 10", "do": "block"},
            {"if": "self.energy < 18", "do": "move_to", "params": {"target": "nearest_energy"}},
            {"if": "enemy.dist <= 3 && self.hp < enemy.hp", "do": "dash_away_from_enemy"},
            {"if": "true", "do": "move_toward", "params": {"target": "enemy"}},
        ],
    },
    "house-turtle": {
        "name": "Turtle",
        "author_note": "Defensive: block when threatened, counter when full of energy.",
        "rules": [
            {"if": "enemy.dist <= 1 && self.energy > 30", "do": "attack"},
            {"if": "enemy.dist <= 1", "do": "block"},
            {"if": "self.energy < 25", "do": "wait"},
            {"if": "true", "do": "move_toward", "params": {"target": "enemy"}},
        ],
    },
}


class HouseProvider(Provider):
    name = "house"
    label = "House strategies (offline)"
    env_var = ""

    async def list_models(self) -> list[str]:
        return list(STRATEGIES)

    async def complete(self, system: str, prompt: str, model: str, *, json_mode: bool = True) -> str:
        ruleset = STRATEGIES.get(model, STRATEGIES["house-tactician"])
        return json.dumps(ruleset)
