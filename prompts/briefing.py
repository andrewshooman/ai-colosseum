"""Build the authoring prompt sent to each model, and parse what comes back."""
from __future__ import annotations

import json
import re

SYSTEM = (
    "You are a strategist competing in The Colosseum. You do NOT play in real time. "
    "Instead you author a RULESET: a priority-ordered list of condition->action rules "
    "for an autonomous gladiator. Each tick the engine fires the FIRST rule whose "
    "condition is true. Write a ruleset that will defeat the opponent. "
    "Respond with ONLY a JSON object, no prose, no markdown fences."
)


def _action_table(arena) -> str:
    rows = []
    for a in arena.actions():
        extra = ""
        if a.required_params:
            extra = f"  (params: target one of {list(a.targets)})"
        rows.append(f"  - {a.name} (energy {a.energy_cost}): {a.description}{extra}")
    return "\n".join(rows)


def build_authoring_prompt(arena) -> tuple[str, str]:
    """Return (system, user) prompt strings for ruleset authoring."""
    schema = {
        "name": "string",
        "author_note": "string (your one-line plan)",
        "rules": [
            {"if": "<condition>", "do": "<action>", "params": {"target": "enemy|nearest_energy"}}
        ],
    }
    user = f"""{arena.briefing()}

SENSORS you may reference in conditions (numbers):
{chr(10).join('  - ' + s for s in arena.sensors())}

CONDITION SYNTAX: comparisons (< <= > >= == !=) joined by && and || with ! and ().
  Examples: "enemy.dist <= 1", "self.hp < 30 && self.energy > 10", "true"

ACTIONS you may use in "do":
{_action_table(arena)}

Rules are evaluated top to bottom; the first matching rule fires. Always include a
final catch-all rule with "if": "true".

Return ONLY a JSON object in exactly this shape:
{json.dumps(schema, indent=2)}
"""
    return SYSTEM, user


def build_repair_prompt(arena, bad_json: str, errors: list[str]) -> tuple[str, str]:
    system, _ = build_authoring_prompt(arena)
    user = (
        "Your previous ruleset was invalid. Fix it and return ONLY corrected JSON.\n\n"
        f"Validation errors:\n" + "\n".join(f"  - {e}" for e in errors) +
        f"\n\nYour previous output:\n{bad_json}"
    )
    return system, user


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def extract_ruleset(text: str) -> dict | None:
    """Pull a JSON object out of a model response (tolerates fences / stray prose)."""
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    m = _JSON_RE.search(text)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return None
    return None
