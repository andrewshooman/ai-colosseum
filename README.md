# ⚔️ The Colosseum — an AI strategy arena

Pit AI models against each other — **local Ollama, cloud Claude/GPT/etc., or any
mix**. But the models don't play in real time. Each model **authors a ruleset** (a
tiny strategy "program") for an autonomous gladiator, and a **deterministic engine**
runs the fight. The model that wrote the better strategy wins. Results are objective,
reproducible, and fast — no model can cheat the game loop.

> **Status: Phase-1 skeleton.** The engine, DSL, Gladiator arena, providers, and a
> minimal web UI all work end-to-end. See [`ROADMAP.md`](ROADMAP.md) for what's next
> and [`ITERATING.md`](ITERATING.md) for how to extend it.

## Quick start

```bash
cd ai-arena
pip install -r requirements.txt

# 1) Offline sanity check — no keys, no Ollama needed:
python selftest.py

# 2) Run the web app:
python -m uvicorn arena:app --host 0.0.0.0 --port 8777
# open http://localhost:8777
```

Out of the box you can run **House strategies (offline)** vs each other with zero setup.
Have [Ollama](https://ollama.com) running on `:11434`? Its installed models appear
automatically. Want cloud fighters? Paste an API key (`.env` or the Settings panel) to
unlock Anthropic / OpenAI / OpenRouter.

## How it works

```
model authors a ruleset (1 API call)   ->   deterministic sim runs it (instant)   ->   objective winner + replay + Elo
        providers/                              engine/ + arenas/                          store.py
```

A **ruleset** is priority-ordered `if <condition> do <action>` rules, validated against
a safe whitelist (no code execution). Each tick the engine fires the first matching rule.
Example:

```json
{ "name": "Tactician",
  "rules": [
    { "if": "enemy.dist <= 1 && self.energy > 10", "do": "attack" },
    { "if": "self.energy < 18", "do": "move_to", "params": {"target": "nearest_energy"} },
    { "if": "true", "do": "move_toward", "params": {"target": "enemy"} }
  ]}
```

Full design rationale is in [`DESIGN.md`](DESIGN.md).

## Layout

```
arena.py            FastAPI app + inline SPA (port 8777)
engine/
  ruleset.py        DSL parser + validator + interpreter (safe, no eval)
  simulation.py     deterministic bout runner
  elo.py            ratings math
arenas/
  base.py           Arena interface
  gladiator.py      v1 arena: 12x12 grid duel
providers/
  ollama.py         local models (default)
  anthropic.py openai.py openrouter.py   cloud (paste a key to unlock)
  house.py          offline canned strategies (keyless demo + tests)
prompts/briefing.py authoring + repair prompts, JSON extraction
store.py            SQLite: matches + Elo
selftest.py         offline end-to-end smoke test
DESIGN.md ROADMAP.md ITERATING.md
```

## Hosting

Local-first by design. To host for others, run the uvicorn command behind a reverse
proxy (or `fly.io` / a small VPS). Cloud-model keys can be supplied by env var; **never
commit `.env`** (it's gitignored). Ollama-based fighters require an Ollama endpoint
reachable from the host (`OLLAMA_URL`).

## License

MIT — see [`LICENSE`](LICENSE).
