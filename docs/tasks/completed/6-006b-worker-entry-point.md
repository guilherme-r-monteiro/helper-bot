---
id: 6-006b
title: Worker entry point — single-game self-play function
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-08
updated: 2026-05-08
---

## Objective

Provide `run_one_episode(...)` — the function that ADR-011's worker processes call once per game. Reads `current_network` via 6-006a, builds an `MctsPolicy`, plays one self-play game with the engine, returns a `WorkerEpisode` (steps + winner_side + n_steps). Carved out of 6-006 so the multiprocess orchestration can stay focused on lifecycle and so this function is unit-testable in isolation without `multiprocessing`.

## Context

### Read

- `docs/decisions/011-continuous-loop-orchestration.md` — worker contract
- `python/src/helperbot/infrastructure/training/_network_distribution.py` (6-006a) — symlink reader
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — `MctsPolicy(net, engine=..., simulations=...)`
- `python/src/helperbot/application/usecases/train_policy.py::TrainPolicy._play_one_game` — reference shape (worker mirrors this but produces `EpisodeStep` instead of internal `_TrainingSample`)

### Write

- `python/src/helperbot/infrastructure/training/_worker.py` — `run_one_episode(...)` + `WorkerEpisode` dataclass + private helpers `_load_network`, `_play_episode`, `_visits_to_wire`, `_action_key`, `_winner_side`.
- `python/tests/integration/infrastructure/test_worker.py` — 4 tests covering happy-path, network reload, missing-symlink, engine-protocol validation.
- `python/pyproject.toml` — layer-rules contract: whitelist `_worker -> torch` under the ADR-002 training-loop exception.

### Depends on

- 6-006a (network distribution helper)
- ADR-011

## Acceptance Criteria

- [x] `run_one_episode` is a pure function — no globals, no multiprocessing dependencies, idempotent given same `(seed, game_id, run_dir)` and a deterministic engine.
- [x] Reads `current_network` symlink at the start of every call (so each call sees the latest published network).
- [x] Returns `WorkerEpisode(steps, winner_side, n_steps)` where every `EpisodeStep.mcts_visits` carries the search visits keyed by `_action_key(wire)` strings (canonical, sorted-key form).
- [x] Validates the engine satisfies BOTH `IGameEngine` and `IExpandEngine` (snapshot/restore/apply/close); raises `TypeError` otherwise.
- [x] Raises `RuntimeError` if `read_current_network_path` returns None (trainer must publish before worker starts).
- [x] mypy + ruff clean; layer-rules contract green.

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_worker.py -v
```

Expected: 4/4 pass.

## Implementation (2026-05-08)

- `run_one_episode` orchestrates: validate engine → `_load_network` → build `MctsPolicy` (engine cast to `IExpandEngine` after isinstance check) → `engine.start_game` + `policy.set_active_handle` → `_play_episode` (the loop, extracted to keep the cyclomatic-complexity gate green) → `engine.close`.
- `_load_network` handles checkpoint payload variants (raw state_dict, `{"model_state_dict": ...}`, `{"state_dict": ...}`); rejects unexpected types.
- `_play_episode` mirrors `TrainPolicy._play_one_game` exactly — same blacklisting on repeated state hashes, same MAX_STEPS guard, same active-player enforcement — but produces `EpisodeStep` instances directly instead of internal training samples.
- `_visits_to_wire` converts `MctsVisits.counts` (int → count) into `Mapping[str, int]` keyed by `_action_key(action_to_wire(legal_actions[index]))`. The `_action_key` is the sorted-key `repr` form, stable and reversible.
- 4 tests cover (a) happy path with visits at every step, (b) network reload picks up a freshly published checkpoint, (c) missing-symlink raises with the right message, (d) engine without `IExpandEngine` is rejected at the start of the call.

## Review (2026-05-08)

**Result:** PASS

- `pytest tests/integration/infrastructure/test_worker.py -v` → 4/4 pass.
- `pytest tests/ -q -m "not slow"` → 532 passed (528 + 4 new), 13 deselected, coverage 89.45%.
- mypy + ruff + import-linter all green.
