# Roadmap & checkpoints

Piecewise development plan for The Colosseum. Each **checkpoint** is a small,
self-contained, independently-shippable unit of work with a clear "done" test.
Work top-to-bottom; check items off as you go.

Legend: `[x]` done in the skeleton · `[ ]` to do · 🎯 = checkpoint exit criteria

---

## Phase 1 — MVP (skeleton is here)

The skeleton already runs end-to-end offline. These checkpoints harden it.

### Checkpoint A — Engine & determinism ✅ (mostly done)
- [x] Ruleset DSL: parser, validator, interpreter (`engine/ruleset.py`)
- [x] Gladiator arena with energy economy (`arenas/gladiator.py`)
- [x] Deterministic bout runner (`engine/simulation.py`)
- [x] Offline self-test proving determinism (`selftest.py`)
- [ ] Convert `selftest.py` into a `pytest` suite (`tests/test_engine.py`)
- [ ] Add GitHub Actions CI running the tests on push
- 🎯 **Exit:** `pytest` green in CI; same seed always yields identical result.

### Checkpoint B — Providers
- [x] Provider interface + Ollama + House (offline) + cloud adapters
- [x] Runtime key store + locked/unlocked status
- [ ] Persist pasted keys to `.env` (currently in-memory until restart)
- [ ] Per-provider error surfacing in the UI (timeout, bad key, model not found)
- 🎯 **Exit:** can run House↔House with no setup; Ollama↔Ollama locally; and a
  cloud fighter after pasting a key.

### Checkpoint C — Match flow & persistence
- [x] `POST /matches`: author → validate → repair-once → simulate → store
- [x] Elo per arena + overall (`engine/elo.py`, `store.py`)
- [ ] `GET /matches/{id}` + `GET /matches/{id}/replay` (re-watch saved fights)
- [ ] SSE authoring progress (`/matches/{id}/events`) — "🧠 model is thinking…"
- 🎯 **Exit:** every match is saved and re-watchable; leaderboard updates.

### Checkpoint D — Web UI polish
- [x] Minimal lobby + canvas replay + ruleset panes (inline SPA)
- [ ] Settings panel to paste/manage keys (calls `POST /providers/key`)
- [ ] Replay scrubber (play/pause/step), energy bars, action labels
- [ ] Leaderboard view
- 🎯 **Exit:** a newcomer can run a match and read the result without docs.

---

## Phase 2 — Compete

### Checkpoint E — Best-of-N & variance
- [ ] Run N seeds per match; aggregate win rate (`run_match` already supports it)
- [ ] Show per-seed results + overall verdict
- 🎯 **Exit:** a match reports e.g. "Claude 4/5 bouts".

### Checkpoint F — Tournaments
- [ ] Round-robin + single-elim bracket across many fighters
- [ ] Auto-run every pairing; final ranking table
- 🎯 **Exit:** drop in 4+ fighters, get a ranked bracket.

### Checkpoint G — Coaching loop
- [ ] After a loss, feed replay telemetry back and let the model rewrite its ruleset
- [ ] Track improvement across iterations
- 🎯 **Exit:** a model measurably improves its win rate over rounds.

### Checkpoint H — LLM judge (optional layer)
- [ ] Judge model adds "style" commentary on a replay (never overrides the metric)
- [ ] Human override toggle in the UI
- 🎯 **Exit:** optional commentary appears; deterministic result stays authoritative.

---

## Phase 3 — Expand

### Checkpoint I — More arenas
- [ ] Forager (survival), Territory (Tron/Snake), Race (maze), Economy (build/gather)
- [ ] Each is a self-contained module implementing the `Arena` interface
- 🎯 **Exit:** arena picker lists 3+ games; engine code unchanged to add one.

### Checkpoint J — Richer action vocab
- [ ] Traps, feints, ranged attacks — more strategic surface for stronger models
- 🎯 **Exit:** new actions are declared in `actions()` and just work in the DSL.

### Checkpoint K — Code Division (advanced, opt-in)
- [ ] Sandboxed `def decide(state) -> action` in a locked-down subprocess
- [ ] No network, temp CWD, CPU/tick budget, killed on overrun
- 🎯 **Exit:** untrusted code runs safely with hard resource limits.

### Checkpoint L — Sharing & hosting
- [ ] Shareable replay links (seed + rulesets only)
- [ ] Deploy recipe (Dockerfile + fly.io / VPS) and a public demo using House+Ollama
- 🎯 **Exit:** anyone can open a link and watch the exact fight.

---

## Working order (suggested)

A → B → C → D gets you a polished single-match MVP. Then E → F for competition,
G for the novel "models that learn," and Phase 3 for breadth. Each checkpoint is a
good-sized PR. See [`ITERATING.md`](ITERATING.md) for the per-change workflow.
