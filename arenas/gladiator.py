"""Gladiator Duel - the v1 arena.

Two (or more) agents on a 12x12 grid. Each tick, every agent's ruleset picks an
action from a sensor snapshot; the engine resolves all actions deterministically.
Energy gates everything, so spamming attack is not viable. Win by KO, or by having
more HP (then energy) at the tick cap.

Fully deterministic: a single seeded LCG drives pickup placement and tie-breaks,
all math is integer, and simultaneous moves resolve by a fixed, documented rule.
Replay = seed + both rulesets.
"""
from __future__ import annotations

from .base import Arena, ActionSpec, MatchResult
from engine.ruleset import decide

GRID = 12
START_HP = 100
START_ENERGY = 50
ATTACK_DAMAGE = 15
ATTACK_RANGE = 1
REGEN = 5
ENERGY_PICKUP_GAIN = 20
N_PICKUPS = 3

COSTS = {
    "attack": 8,
    "move_toward": 3,
    "move_to": 3,
    "dash_away_from_enemy": 6,
    "block": 4,
    "patrol": 1,
    "wait": 0,
}


class _RNG:
    """Tiny portable LCG so replays are identical on any machine."""

    def __init__(self, seed: int):
        self.s = seed & 0x7FFFFFFF

    def next(self) -> int:
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s

    def randint(self, a: int, b: int) -> int:
        return a + self.next() % (b - a + 1)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _manhattan(ax, ay, bx, by):
    return abs(ax - bx) + abs(ay - by)


class GladiatorArena(Arena):
    id = "gladiator"
    name = "Gladiator Duel"
    description = "Two AI-authored gladiators fight on a 12x12 grid. Last one standing wins."
    max_ticks = 300

    def briefing(self) -> str:
        return (
            "GLADIATOR DUEL\n"
            f"- Grid is {GRID}x{GRID}. You start in a corner; the enemy starts opposite.\n"
            f"- You begin with HP={START_HP}, energy={START_ENERGY}.\n"
            f"- 'attack' hits for {ATTACK_DAMAGE} but only when the enemy is within range "
            f"{ATTACK_RANGE} (manhattan). 'block' halves damage you take this tick.\n"
            "- Every action costs energy (see the action table). If you lack the energy, "
            "the action downgrades to 'wait'.\n"
            f"- 'wait' regenerates {REGEN} energy. Energy pickups on the grid grant "
            f"{ENERGY_PICKUP_GAIN}.\n"
            f"- The match ends on KO, or at tick {self.max_ticks} (then higher HP wins, "
            "ties broken by energy).\n"
            "Author a ruleset that manages positioning, energy economy, and timing."
        )

    def sensors(self) -> list[str]:
        return [
            "self.hp",
            "self.energy",
            "self.x",
            "self.y",
            "enemy.dist",
            "enemy.hp",
            "enemy.energy",
            "nearest_energy.dist",
            "wall.dist",
            "tick",
        ]

    def actions(self) -> list[ActionSpec]:
        return [
            ActionSpec("attack", "Damage the enemy if within range 1.", COSTS["attack"]),
            ActionSpec("move_toward", "Step 1 cell toward a target.", COSTS["move_toward"],
                       required_params=("target",), targets=("enemy", "nearest_energy")),
            ActionSpec("move_to", "Pathfind 1 step toward a named point.", COSTS["move_to"],
                       required_params=("target",), targets=("enemy", "nearest_energy")),
            ActionSpec("dash_away_from_enemy", "Kite 2 cells away from the enemy.",
                       COSTS["dash_away_from_enemy"]),
            ActionSpec("block", "Halve incoming damage this tick.", COSTS["block"]),
            ActionSpec("patrol", "Wander deterministically.", COSTS["patrol"]),
            ActionSpec("wait", "Regenerate energy.", COSTS["wait"]),
        ]

    # --- lifecycle ---------------------------------------------------------

    def initial_state(self, seed: int, compiled_rulesets: list) -> dict:
        rng = _RNG(seed)
        corners = [(1, 1), (GRID - 2, GRID - 2), (1, GRID - 2), (GRID - 2, 1)]
        agents = []
        for i, compiled in enumerate(compiled_rulesets):
            x, y = corners[i % len(corners)]
            agents.append({
                "id": i, "x": x, "y": y, "hp": START_HP, "energy": START_ENERGY,
                "alive": True, "compiled": compiled,
                "action": "spawn", "blocking": False, "damage_dealt": 0,
            })
        pickups = []
        for _ in range(N_PICKUPS):
            pickups.append({"x": rng.randint(2, GRID - 3), "y": rng.randint(2, GRID - 3)})
        return {"tick": 0, "agents": agents, "pickups": pickups, "rng": rng, "seed": seed}

    def _sense(self, state, me, enemy) -> dict:
        pickups = state["pickups"]
        if pickups:
            nearest = min(_manhattan(me["x"], me["y"], p["x"], p["y"]) for p in pickups)
        else:
            nearest = GRID * 2
        wall = min(me["x"], me["y"], GRID - 1 - me["x"], GRID - 1 - me["y"])
        return {
            "self.hp": me["hp"], "self.energy": me["energy"],
            "self.x": me["x"], "self.y": me["y"],
            "enemy.dist": _manhattan(me["x"], me["y"], enemy["x"], enemy["y"]),
            "enemy.hp": enemy["hp"], "enemy.energy": enemy["energy"],
            "nearest_energy.dist": nearest, "wall.dist": wall, "tick": state["tick"],
        }

    def _target_cell(self, state, me, enemy, target):
        if target == "enemy":
            return enemy["x"], enemy["y"]
        # nearest_energy
        if state["pickups"]:
            p = min(state["pickups"],
                    key=lambda p: _manhattan(me["x"], me["y"], p["x"], p["y"]))
            return p["x"], p["y"]
        return me["x"], me["y"]

    @staticmethod
    def _step_toward(me, tx, ty, steps=1):
        x, y = me["x"], me["y"]
        for _ in range(steps):
            if abs(tx - x) >= abs(ty - y):
                x += (1 if tx > x else -1 if tx < x else 0)
            else:
                y += (1 if ty > y else -1 if ty < y else 0)
        return _clamp(x, 1, GRID - 2), _clamp(y, 1, GRID - 2)

    def step(self, state: dict) -> dict:
        agents = [a for a in state["agents"] if a["alive"]]
        living = list(agents)
        rng = state["rng"]

        # 1. decide actions from a consistent pre-move snapshot
        decisions = {}
        for me in living:
            enemy = self._pick_enemy(me, living)
            sensors = self._sense(state, me, enemy)
            action, params = decide(me["compiled"], sensors)
            if me["energy"] < COSTS.get(action, 0):
                action, params = "wait", {}
            decisions[me["id"]] = (action, params, enemy)
            me["blocking"] = (action == "block")

        # 2. resolve movement first (so attacks use post-move positions)
        intents = {}
        for me in living:
            action, params, enemy = decisions[me["id"]]
            nx, ny = me["x"], me["y"]
            if action in ("move_toward", "move_to"):
                tx, ty = self._target_cell(state, me, enemy, params.get("target", "enemy"))
                nx, ny = self._step_toward(me, tx, ty, 1)
            elif action == "dash_away_from_enemy":
                ax = me["x"] + (1 if me["x"] >= enemy["x"] else -1) * 2
                ay = me["y"] + (1 if me["y"] >= enemy["y"] else -1) * 2
                nx, ny = _clamp(ax, 1, GRID - 2), _clamp(ay, 1, GRID - 2)
            elif action == "patrol":
                d = rng.randint(0, 3)
                dx, dy = [(1, 0), (-1, 0), (0, 1), (0, -1)][d]
                nx, ny = _clamp(me["x"] + dx, 1, GRID - 2), _clamp(me["y"] + dy, 1, GRID - 2)
            intents[me["id"]] = (nx, ny)

        # collision rule: agents cannot share a cell; lower id keeps priority
        occupied = {}
        for me in sorted(living, key=lambda a: a["id"]):
            nx, ny = intents[me["id"]]
            if (nx, ny) in occupied:
                nx, ny = me["x"], me["y"]
            occupied[(nx, ny)] = me["id"]
            me["x"], me["y"] = nx, ny

        # 3. resolve attacks, energy, pickups
        for me in living:
            action, params, enemy = decisions[me["id"]]
            me["action"] = action
            me["energy"] = _clamp(me["energy"] - COSTS.get(action, 0), 0, 999)
            if action == "wait":
                me["energy"] = _clamp(me["energy"] + REGEN, 0, 999)
            elif action == "attack":
                if enemy["alive"] and _manhattan(me["x"], me["y"], enemy["x"], enemy["y"]) <= ATTACK_RANGE:
                    dmg = ATTACK_DAMAGE // 2 if enemy["blocking"] else ATTACK_DAMAGE
                    enemy["hp"] = max(0, enemy["hp"] - dmg)
                    me["damage_dealt"] += dmg

        # pickups (post-move)
        for me in living:
            for p in state["pickups"]:
                if p["x"] == me["x"] and p["y"] == me["y"]:
                    me["energy"] = _clamp(me["energy"] + ENERGY_PICKUP_GAIN, 0, 999)
                    p["x"], p["y"] = rng.randint(2, GRID - 3), rng.randint(2, GRID - 3)

        # 4. deaths
        for a in state["agents"]:
            if a["alive"] and a["hp"] <= 0:
                a["alive"] = False

        state["tick"] += 1
        return state

    def _pick_enemy(self, me, living):
        others = [a for a in living if a["id"] != me["id"]]
        if not others:
            return me  # no enemy left; sensors degenerate harmlessly
        return min(others, key=lambda o: _manhattan(me["x"], me["y"], o["x"], o["y"]))

    def is_over(self, state: dict) -> bool:
        alive = [a for a in state["agents"] if a["alive"]]
        return len(alive) <= 1 or state["tick"] >= self.max_ticks

    def result(self, state: dict) -> MatchResult:
        agents = state["agents"]
        alive = [a for a in agents if a["alive"]]
        scores = {a["id"]: {"hp": a["hp"], "energy": a["energy"],
                            "damage_dealt": a["damage_dealt"], "alive": a["alive"]}
                  for a in agents}
        if len(alive) == 1:
            return MatchResult(alive[0]["id"], "ko", scores)
        if len(alive) == 0:
            return MatchResult(None, "draw", scores)
        # timeout: higher HP, then higher energy
        best = max(alive, key=lambda a: (a["hp"], a["energy"]))
        tied = [a for a in alive if a["hp"] == best["hp"] and a["energy"] == best["energy"]]
        if len(tied) > 1:
            return MatchResult(None, "draw", scores)
        reason = "timeout_hp" if any(a["hp"] != best["hp"] for a in alive) else "timeout_energy"
        return MatchResult(best["id"], reason, scores)

    def render_frame(self, state: dict) -> dict:
        return {
            "tick": state["tick"],
            "agents": [
                {"id": a["id"], "x": a["x"], "y": a["y"], "hp": a["hp"],
                 "energy": a["energy"], "alive": a["alive"],
                 "action": a["action"], "blocking": a["blocking"]}
                for a in state["agents"]
            ],
            "pickups": [{"x": p["x"], "y": p["y"]} for p in state["pickups"]],
        }
