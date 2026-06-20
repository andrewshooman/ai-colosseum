# Iterating on The Colosseum

How to extend the skeleton safely. The architecture is built so the three things
you'll most often add — **arenas**, **providers**, and **actions** — each touch one
file and nothing else.

## The golden rule

**Authoring (the LLM) and execution (the engine) are separate.** Models only ever
emit a JSON ruleset. The engine validates and runs it deterministically. Never let a
model's output reach `eval`, the filesystem, or the network. Keep the DSL a pure
whitelist. This is the property that makes results trustworthy — protect it.

## Per-change workflow

1. Make the change.
2. Run the offline smoke test — it needs no keys and proves determinism:
   ```bash
   python selftest.py
   ```
3. If you touched the engine/arena, eyeball a match in the UI:
   ```bash
   python -m uvicorn arena:app --port 8777   # House vs House works with no setup
   ```
4. Commit on a branch, open a PR, reference the ROADMAP checkpoint it advances.

## Recipe: add a new arena

1. Create `arenas/yourgame.py` implementing the `Arena` interface (`arenas/base.py`):
   `briefing()`, `sensors()`, `actions()`, `initial_state()`, `step()`, `is_over()`,
   `result()`, `render_frame()`. Copy `gladiator.py` as a template.
2. Register it in `arenas/__init__.py` `REGISTRY`.
3. Keep it **deterministic**: seed a single RNG, use integer math, document any
   simultaneous-resolution tie-break. Same seed + rulesets must replay identically.
4. The DSL, validation, prompts, API, and most of the UI work automatically because
   they read `sensors()` / `actions()` from your arena.

## Recipe: add a new provider

1. Create `providers/yourprovider.py` subclassing `Provider` (`providers/base.py`):
   set `name`, `label`, `env_var`, implement `list_models()` and `complete()`.
2. Register it in `providers/__init__.py` `_PROVIDERS`.
3. If it needs a key, set `env_var`; the UI auto-shows it locked until a key is present.
4. `complete()` returns raw text; `prompts.extract_ruleset()` handles JSON extraction.

## Recipe: add a new action

1. Add an `ActionSpec` in your arena's `actions()` (name, description, energy cost,
   any required params/targets).
2. Handle it in `step()`.
3. That's it — validation and the authoring briefing pick it up automatically.

## Conventions

- New tunables (costs, grid size, damage) go as module constants at the top of the
  arena file, not magic numbers in `step()`.
- Sensors and actions are the model's entire vocabulary — adding to them changes the
  strategic depth, so treat the lists as the game's "balance sheet."
- Don't break determinism for a feature. If you need randomness, route it through the
  arena's seeded RNG.
- Secrets never get committed; `.env` is gitignored. Don't log API keys.

## Good first issues (from ROADMAP.md)

- Turn `selftest.py` into a `pytest` suite + add CI (Checkpoint A).
- Add the Settings panel to paste keys in the UI (Checkpoint D).
- Add `GET /matches/{id}/replay` to re-watch saved fights (Checkpoint C).
- Add a second arena, e.g. Forager survival (Checkpoint I).
