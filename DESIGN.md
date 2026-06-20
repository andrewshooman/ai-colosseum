# The Colosseum — AI Strategy Arena

**Design document — v0.1 (draft for review)**

A local-first web app where AI models compete by *programming* autonomous agents.
Each model (local Ollama or a pasted cloud API key) authors a **ruleset** — a tiny
strategy "program" — for a gladiator. The arena then runs the agents head-to-head in
a **deterministic simulation**. The model that wrote the better strategy wins. Results
are objective, reproducible, and fast — no model ever touches the game loop in real time.

---

## 1. Core insight: program, don't play

The naive way to pit LLMs against each other is to make them take moves turn-by-turn.
It's slow (one API call per move), and models cheat — they hallucinate illegal moves,
miscount, and claim wins that didn't happen.

The Colosseum flips this:

| Phase | Who does it | Speed | Trust |
|-------|-------------|-------|-------|
| **Authoring** — write a strategy | The LLM (once per match) | Slow (1 API call) | N/A — it's just text |
| **Execution** — run the strategy | Deterministic Python engine | Fast (1000s of ticks/sec) | Total — Python enforces every rule |

The LLM's job is to think *once*, deeply, and produce a clever ruleset. The engine then
executes that ruleset faithfully and decides the winner with hard math. This makes the
arena **objective by construction** — the "judge" for a battle is the simulation itself.

> The intelligence we're measuring is **strategic foresight + ability to compose a
> ruleset from primitives** — not real-time reaction. That's a genuinely interesting
> thing to compare models on, and it favors reasoning quality over speed.

---

## 2. Terminology

- **Fighter** — a configured model: `(provider, model, optional system prompt, nickname)`.
  e.g. `ollama:llama3.1`, `anthropic:claude-opus-4-8`, `openrouter:google/gemini-flash`.
- **Ruleset** — the strategy a fighter authors for one match. A JSON program (see §4).
- **Agent / Gladiator** — the in-arena entity controlled by a ruleset during the sim.
- **Arena / Game** — a simulation with rules, sensors, actions, and a win condition (§5).
- **Match** — one authoring + simulation cycle between 2+ fighters; produces a result + replay.
- **Bout** — a single simulation run. Matches may use best-of-N bouts to reduce variance.

---

## 3. The competition format

1. You pick an **Arena** (v1 ships with *Gladiator Duel*, §5).
2. You pick 2+ **Fighters** (any mix of local + cloud models).
3. The system sends each fighter a **briefing**: the arena rules, the ruleset DSL spec,
   the available sensors and actions, and its objective. Each model returns a ruleset.
4. Rulesets are **validated** against a JSON schema. Invalid → one repair attempt
   (send the error back) → forfeit if still broken.
5. The deterministic engine runs the bout(s). Agents act per their rulesets each tick.
6. The **replay** is animated in the browser; the outcome is computed from a hard metric.
7. **Elo** + leaderboard update. Optional LLM judge adds "style" commentary (§7).

A powerful optional twist — **iterative coaching**: after a loss, a fighter is shown the
replay telemetry (what killed it, where it wasted energy) and rewrites its ruleset. This
tests a model's ability to *learn from feedback*, not just one-shot a strategy.

---

## 4. The Ruleset DSL — how a model "programs" a character

The heart of the design. We need an authoring language that is:

- **Expressive** enough that smarter models write meaningfully better strategies.
- **Safe** — no arbitrary code execution (critical: nearly-full C: drive, security).
- **Deterministic** — same ruleset + same seed → same result, every time.
- **Easy for an LLM to emit reliably** — structured JSON, schema-validated.

### 4.1 Format: priority-ordered condition → action rules

A ruleset is an ordered list of rules. Each tick, the engine evaluates rules top-to-bottom
and fires the **first** whose condition matches. It's a behavior tree / decision list —
trivial to interpret, impossible to crash the host.

```json
{
  "name": "Berserker",
  "author_note": "Rush low-HP enemies, kite when hurt, grab energy when safe.",
  "rules": [
    { "if": "enemy.dist <= 1",          "do": "attack",        "params": {} },
    { "if": "self.hp < 30 && self.energy > 20", "do": "dash_away_from_enemy" },
    { "if": "self.energy < 15",          "do": "move_to",       "params": { "target": "nearest_energy" } },
    { "if": "enemy.dist <= 4",           "do": "move_toward",   "params": { "target": "enemy" } },
    { "if": "true",                      "do": "patrol" }
  ],
  "weights": { "aggression": 0.8, "caution": 0.3 }
}
```

### 4.2 Condition grammar (whitelisted)

A small, safe expression language — parsed by us, **never `eval`'d**. Supports:

- **Sensors** (read-only world facts): `self.hp`, `self.energy`, `self.x`, `self.y`,
  `enemy.dist`, `enemy.hp`, `enemy.dir`, `nearest_energy.dist`, `wall.dist`, `tick`.
- **Operators:** `< <= > >= == !=`, boolean `&& || !`, parentheses, numeric literals.
- `true` / `false` constants.

Anything outside the grammar → validation error (with a clear message the model can fix).

### 4.3 Action vocabulary (the only things an agent can do)

| Action | Effect | Cost |
|--------|--------|------|
| `attack` | Damage enemy if within range 1 | energy |
| `move_toward` (target) | Step 1 cell toward target | energy |
| `move_to` (target) | Pathfind 1 step toward a named point | energy |
| `dash_away_from_enemy` | Move 2 cells away (kite) | more energy |
| `patrol` | Wander deterministically | 0 |
| `wait` | Regenerate energy | 0, +regen |
| `block` | Halve incoming damage this tick | energy |

The action set defines the **strategic surface area**. A richer vocabulary = more room for
a clever model to outthink a weaker one. We start small and grow it as a tuning knob.

### 4.4 Why a DSL instead of real code (v1)

| | Constrained DSL (v1) | Sandboxed code (later) |
|--|--|--|
| Safety | Total — interpreted, whitelisted | Needs hard sandbox (subprocess, seccomp, timeouts) |
| Determinism | Guaranteed | Must forbid clocks/RNG/IO |
| LLM reliability | High (schema-validated JSON) | Lower (syntax errors, infinite loops) |
| Expressiveness | Medium | High |
| Verdict | **Ship this first** | Phase 3 "Open Division" |

> **Roadmap:** Phase 3 adds an opt-in **Code Division** where models write a sandboxed
> Python/JS `def decide(state) -> action`, run in a locked-down subprocess with a CPU/tick
> budget. Same arena, same metrics — just a more expressive authoring surface for advanced runs.

---

## 5. Arena v1 — *Gladiator Duel*

A small 2D grid tactical fight. Legible, fast, fun to watch, fully objective.

- **Grid:** 12×12, walls on the border, a few energy pickups that respawn.
- **Agents:** start in opposite corners. Stats: `HP=100`, `energy=50`, `attack=15`.
- **Tick loop:** every tick, each agent's ruleset picks one action; the engine resolves
  all actions simultaneously (order-independent where possible; ties broken by seed).
- **Energy:** every action costs energy; `wait` regenerates it. Run out → can only `wait`.
  This forces real trade-offs (you can't just spam attack).
- **Combat:** `attack` lands only at range 1; `block` halves damage; positioning matters.
- **Match length:** up to 300 ticks.

### Win condition (the deterministic metric)

1. **KO** — reduce enemy HP to 0 → instant win.
2. **Timeout** — if both alive at 300 ticks, winner = higher HP; tie → higher energy;
   still tied → draw (counts as ½ for Elo).

For multi-fighter free-for-alls: last-standing, or most-damage-dealt scoreboard.

### Determinism guarantees

- Single seeded RNG, seeded per bout; logged with the result.
- No wall-clock, no float nondeterminism (integer/fixed-point math).
- Simultaneous-move resolution is fully specified → identical replays on any machine.
- **Replay = seed + both rulesets.** Anyone can re-run and get the exact same fight.

### Future arenas (same engine, new rules/metrics)

- **Forager** — survive longest collecting food, avoiding hazards (metric: ticks survived).
- **Territory** — Tron/Snake-style area control (metric: cells claimed).
- **Economy** — gather + build, richest at timeout wins (metric: net worth).
- **Race** — first to navigate a maze to the goal (metric: ticks to finish).

Each arena is a self-contained module implementing the `Arena` interface (§9), so adding
one never touches the core.

---

## 6. Providers — local first, paste keys to add cloud fighters

Per your call: **ship working on Ollama alone**, with UI to paste cloud API keys that
unlock cloud fighters. No key required to start.

### Unified adapter interface

```python
# providers/base.py
class Provider(ABC):
    name: str
    async def list_models(self) -> list[str]: ...
    async def complete(self, system: str, prompt: str, *, json_mode: bool) -> str: ...
```

| Provider | Adapter | Auth | Notes |
|----------|---------|------|-------|
| **Ollama** | `ollama.py` | none (local :11434) | Default. Auto-lists installed models. Use `format:"json"`. |
| Anthropic | `anthropic.py` | paste `ANTHROPIC_API_KEY` | Claude Opus/Sonnet/Haiku. |
| OpenAI | `openai.py` | paste `OPENAI_API_KEY` | GPT models. |
| OpenRouter | `openrouter.py` | paste `OPENROUTER_API_KEY` | One key → many cloud models; best for variety. |

### Key handling (security)

- Keys are pasted in a **Settings** panel and stored in `.env` (gitignored) or an
  OS-local config — **never** committed, never sent anywhere but the provider's own API.
- A provider with no key is shown **greyed-out / locked** in the fighter picker, with a
  "🔑 Add key to unlock" affordance.
- Local-only mode (Ollama vs. Ollama) is fully functional with zero keys.
- `.env.example` documents every key; mirrors your existing media-stack convention.

---

## 7. Judging

The battle outcome is **deterministic** — the simulation *is* the judge, and that's the
primary, objective metric (KO / HP / score). No LLM needed to decide who won.

Layered on top, optional and per your "LLM judge + override" preference:

- **Style commentary** — a judge model narrates the replay and awards "style points"
  (clever kiting, efficient energy use). Cosmetic; never overrides the hard result.
- **Subjective arenas** — for future non-combat modes (e.g. a "most creative strategy"
  exhibition), an LLM judge scores, and **you can override** its verdict in the UI.
- **Tie-breaks** — on a true draw, you may let a judge model break it, or leave it ½–½.

So: **deterministic metric is king**; the LLM judge is flavor + an optional tie-breaker
you stay in control of.

---

## 8. Architecture (mirrors your media_bot stack)

```
ai-arena/
  arena.py              FastAPI app + inline SPA   (port 8777)
  engine/
    simulation.py       deterministic tick loop, seeded RNG, replay recorder
    ruleset.py          DSL parser + validator + safe interpreter
    elo.py              ratings + leaderboard math
  arenas/
    base.py             Arena ABC: sensors(), actions(), step(), winner(), render_state()
    gladiator.py        v1 game
  providers/
    base.py             Provider ABC
    ollama.py
    anthropic.py
    openai.py
    openrouter.py
  prompts/
    briefing.py         builds the authoring prompt (rules + DSL spec + sensors/actions)
  store.py              SQLite access (matches, rulesets, replays, ratings)
  arena.db              SQLite database
  static/               (or inline SPA, like media_bot.py)
  .env.example
  requirements.txt
  DESIGN.md             this file
```

Runs independently of the media stack on **port 8777** (8766 is Media Bot). Reuses the
same conventions: FastAPI, inline SPA, `.env` secrets, SQLite for state.

---

## 9. Key interfaces

```python
# arenas/base.py
class Arena(ABC):
    id: str                       # "gladiator"
    def briefing(self) -> str: ...                 # human/LLM-readable rules + DSL spec
    def sensors(self) -> list[str]: ...            # whitelisted condition vars
    def actions(self) -> list[ActionSpec]: ...     # whitelisted actions + costs
    def initial_state(self, seed: int, agents: list[Ruleset]) -> State: ...
    def step(self, state: State) -> State: ...     # one deterministic tick
    def is_over(self, state: State) -> bool: ...
    def result(self, state: State) -> MatchResult: ...   # winner + scores (the metric)
    def render_frame(self, state: State) -> dict: ...    # JSON the SPA animates
```

```python
# engine/ruleset.py
def validate(ruleset_json: dict, arena: Arena) -> list[Error]: ...   # schema + grammar + vocab
def decide(ruleset: Ruleset, sensors: dict) -> Action: ...           # first matching rule
```

---

## 10. Data model (SQLite)

```sql
fighters(id, nickname, provider, model, system_prompt, created_at)
matches(id, arena_id, seed, status, winner_fighter_id, created_at)
participants(match_id, fighter_id, ruleset_json, forfeited, final_score)
replays(match_id, frames_json)            -- or path to a compact replay file
ratings(fighter_id, arena_id, elo, wins, losses, draws, updated_at)
```

Elo is tracked **per arena** and overall, so "best at Gladiator Duel" and "best overall"
are both answerable.

---

## 11. HTTP API (sketch)

| Method | Path | Purpose |
|--------|------|---------|
| `GET`  | `/arenas` | list available arenas + their briefings |
| `GET`  | `/providers` | which providers are configured (keys present) |
| `POST` | `/providers/key` | paste/store an API key for a provider |
| `GET`  | `/models?provider=ollama` | list selectable models |
| `POST` | `/fighters` | create a fighter |
| `POST` | `/matches` | start a match: `{arena, fighter_ids[], bouts}` → authoring + sim |
| `GET`  | `/matches/{id}` | result, scores, ruleset diffs |
| `GET`  | `/matches/{id}/replay` | frames for animation |
| `GET`  | `/leaderboard?arena=gladiator` | Elo standings |
| `GET`  | `/health` | stack health (Ollama reachable, etc.) — like media_bot |

Authoring streams progress over SSE (`/matches/{id}/events`) so the UI can show
"🧠 Claude is writing its strategy…" live.

---

## 12. UI / SPA layout

A single inline SPA (your media_bot pattern), dark "colosseum" theme:

- **Lobby** — pick arena, pick 2+ fighters (cards; locked providers greyed with 🔑),
  set bouts/seed, hit **FIGHT**.
- **Authoring view** — side-by-side panes streaming each model "thinking," then showing
  the ruleset it produced (pretty-printed, with the `author_note`).
- **Battle view** — center canvas animating the grid replay (agents, HP/energy bars,
  attacks, pickups); a tick scrubber + play/pause; event log on the side.
- **Result** — winner banner, final scores, optional judge "style" commentary, replay
  share link (seed + rulesets), **rematch** and **coach & retry** buttons.
- **Leaderboard** — Elo table per arena + overall.
- **Settings** — paste/manage API keys; pick default Ollama models.

I can render an interactive HTML mockup of the Battle view on request before we build.

---

## 13. Elo & tournaments

- Standard Elo (K≈32), updated after each match; draws = ½. Stored per arena + overall.
- **Tournament mode** (Phase 2): round-robin or single-elim bracket across N fighters;
  the app auto-runs every pairing and produces a final ranking. Because authoring is the
  only slow step and sims are instant, a full bracket runs in the time it takes each model
  to write its rulesets.

---

## 14. Security & safety

- **No code execution in v1** — rulesets are interpreted DSL, not code. Cannot touch the
  filesystem, network, or host. This sidesteps the whole class of sandbox-escape risk.
- **API keys** never leave the machine except to their own provider; stored gitignored.
- **Resource bounds** — every sim has a hard tick cap; the DSL interpreter is O(rules) per
  tick with no loops, so a match can't hang.
- Phase 3 Code Division (if pursued) runs untrusted code in a subprocess with no network,
  a temp CWD, a wall-clock + CPU-tick budget, and killed on overrun.

---

## 15. Roadmap

| Phase | Scope |
|-------|-------|
| **1 — MVP** | Ollama-only. Gladiator Duel. DSL author + validate + sim. Single match. Animated replay. Basic Elo. Settings to paste keys (Anthropic/OpenAI/OpenRouter) unlocking cloud fighters. |
| **2 — Compete** | Tournament brackets, leaderboards per arena, best-of-N bouts, "coach & retry" iterative loop, LLM-judge style commentary + your override. |
| **3 — Expand** | More arenas (Forager, Territory, Economy, Race), richer action vocab, opt-in sandboxed **Code Division**, shareable replay links. |

---

## 16. Open questions for you

1. **Arena vibe for v1** — happy with combat *Gladiator Duel*, or prefer a non-violent
   first arena (e.g. *Forager* survival or *Race* maze)? The engine is identical; only the
   theme/metric changes.
2. **DSL richness** — start minimal (the §4 action set) or include a couple of advanced
   actions (traps, feints) so stronger models have more room to flex?
3. **Coaching loop** — include the "learn from your replay and rewrite" feature in MVP, or
   defer to Phase 2? (It's the most novel feature but adds a round-trip.)
4. **Same-model duels** — allow a model to fight itself (great baseline/control), or always
   require two distinct fighters?
5. **Authoring transparency** — show each model's full ruleset to the opponent's author, or
   keep them blind until the fight? (Blind is more sporting; open enables counter-strategy.)

---

*Next step on your word: I'll scaffold the Phase 1 MVP — `arena.py`, the DSL engine, the
Gladiator arena, the Ollama provider, and the inline SPA — runnable on `:8777`.*
