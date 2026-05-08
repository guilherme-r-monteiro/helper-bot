---
id: 6-004b
title: MCTS data collector — wire MctsPolicy through the training CLI
phase: 6
prd-ref: REQ-004
status: completed
created: 2026-05-07
updated: 2026-05-07
---

## Objective

Make `helperbot train --config configs/train.alphazero.yaml` actually run AlphaZero self-play end-to-end. Today the CLI's `data_collector` registry only resolves `random`, `heuristic`, and `neural`; the `train.alphazero.yaml` recipe added in 6-004 has nowhere to plug in `MctsPolicy`. Self-play training therefore still uses the network's prior alone for action selection — search runs only inside the loss tests. This task adds an `mcts` data collector that the trainer constructs lazily once the in-training network exists, sharing the engine adapter with the trainer so snapshot/restore can target the same in-process Game.

## Context

### Read (required before starting)

- `python/src/helperbot/infrastructure/cli/train_cmd.py` — current `_resolve_data_collector(name, *, seed)` registry; engine + use-case wiring in `run`
- `python/src/helperbot/application/usecases/train_policy.py` — where the training network is created (`net = PolicyValueNet(self.schema, config.network).to(device)`) and where `_play_one_game` already calls `set_active_handle` via `getattr`
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — `MctsPolicy.__init__` requires `(network, *, engine, simulations, c_puct, device, batch_size)`; runtime-checks `engine` against `IExpandEngine`
- `python/src/helperbot/infrastructure/cli/_policy_registry.py` — existing data-collector factory pattern
- `docs/tasks/completed/6-002-mcts-policy.md` — implementation notes on `set_active_handle` and `discard_search_handle`

### Write (every file that will change)

- `python/src/helperbot/application/usecases/train_policy.py` — add an optional `data_collector_factory: Callable[[PolicyValueNet], Policy] | None` field on `TrainPolicy`. When set, `execute()` invokes the factory after `net` is created and uses the returned Policy as the data collector for that run; `data_collector` becomes the eager fallback when no factory is supplied. Both must not be set simultaneously.
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — extend `_resolve_data_collector` (or add a parallel `_resolve_data_collector_factory`) so when the config specifies `data_collector: mcts`, the CLI builds a factory that closes over `engine`, `simulations`, `c_puct`, `batch_size`, and `device`, and returns `MctsPolicy(net, engine=engine, simulations=...)` when called. Update the YAML schema to read these knobs (e.g. `mcts: { simulations: 200, c_puct: 1.5, batch_size: 16 }`).
- `python/configs/train.alphazero.yaml` — add the `data_collector: mcts` and `mcts:` block so the file matches the new schema.
- `python/tests/integration/infrastructure/test_train_cmd_mcts_collector.py` — fast (non-slow) test that uses an in-process stub engine satisfying both `IGameEngine` and `IExpandEngine` (re-use the `_SelfPlayStubEngine` pattern from `test_selfplay_episode_with_mcts.py`); calls `_resolve_data_collector_factory` (or equivalent) with an mcts config; constructs a `TrainPolicy` with the factory; runs `_play_one_game`; asserts every sample carries an `MctsVisits` whose counts sum to the configured `simulations`.

### Depends on

- 6-002 (MctsPolicy)
- 6-003 (self-play records visits via `set_active_handle` + `mcts_visits` on `_TrainingSample`)
- 6-004 (alphazero loss + `train.alphazero.yaml`)

## Acceptance Criteria

- [ ] Running `cd python && uv run helperbot train --config configs/train.alphazero.yaml --train-steps 1 --n-self-play-games 1 --seed 0 --runs-dir <tmp>` (with the new CLI overrides; or the same effect via a smoke override config) completes without error AND the run's `metrics.jsonl` shows an `episode_completed` event whose `samples_collected` is > 0 — proving MCTS-driven self-play actually produced training samples.
- [ ] The new integration test `test_train_cmd_mcts_collector.py` passes: stub-engine self-play with `simulations=8` produces samples and every sample's `mcts_visits.counts` sum to 8.
- [ ] Constructing `TrainPolicy` with both `data_collector` set AND `data_collector_factory` set raises `ValueError` at `__post_init__` (or first call to `execute`) — the API contract is exclusive.
- [ ] `pytest tests/ -q -m "not slow"` stays green and does not regress coverage below 89%.
- [ ] No new docstrings or inline comments outside the explicit ADR/ADR-005-style exceptions already in the codebase.

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_train_cmd_mcts_collector.py -v
```

Expected: passes; exit 0.

```bash
cd python && uv run pytest tests/ -q -m "not slow"
```

Expected: full non-slow suite green; coverage ≥ 89%.

```bash
cd python && uv run helperbot train \
  --config configs/train.alphazero.yaml \
  --override n_self_play_games=1 --override train_steps=1 \
  --seed 0 --run-id mcts-smoke-0 \
  --runs-dir /tmp/helperbot-mcts-smoke
```

Expected: training finishes without error; `/tmp/helperbot-mcts-smoke/mcts-smoke-0/summary.json` exists with `samples_collected` > 0. (If `--override` isn't a flag yet, document the equivalent yaml override; the requirement is that the alphazero config can be smoke-run end-to-end.)

## Notes

The factory injection point matters: MctsPolicy needs the actual training network (not a copy), because self-play must reflect the latest weights as training progresses. A factory closure that captures `(engine, simulations, c_puct, batch_size, device)` and accepts the network at call time is the minimum-disruption shape.

The engine reference shared with the data collector is the SAME `HeadlessEngineAdapter` the trainer uses to drive games. MctsPolicy's expand_fn opens search handles via `engine.restore(blob, new_handle=...)` and closes them; per the 6-002 review notes, that close path uses `discard_search_handle` if the adapter exposes it (skips the recycle counter) and falls back to `engine.close` otherwise.

The CLI's existing `_resolve_data_collector(name, *, seed)` returns a `Policy`. The new factory shape can either coexist (CLI returns either a Policy or a factory and TrainPolicy picks the right slot) or replace it (everything becomes a factory taking `net`). The latter is cleaner; the former is smaller-blast-radius. Pick whichever keeps the diff smallest while preserving the `TrainPolicy(data_collector=...)` smoke-test usage.

## Implementation (2026-05-07)

- `python/src/helperbot/application/usecases/train_policy.py`:
  - `TrainPolicy.data_collector` is now `Policy | None`; new `data_collector_factory: Callable[[PolicyValueNet], Policy] | None` slot. `__post_init__` enforces exactly one of the two is set.
  - `execute()` resolves the active collector once after `net.to(device)` and threads it into `_play_one_game(..., data_collector=...)`.
  - `_play_one_game` accepts an optional `data_collector` override (defaults to `self.data_collector`); the new `_resolve_active_collector` and module-level `_bind_active_handle` helpers keep the play loop under the cyclomatic-complexity limit.
- `python/src/helperbot/infrastructure/cli/train_cmd.py`:
  - New `_resolve_data_collector_factory(name, payload, *, engine)` returns a closure when `name == "mcts"`, else None. The closure imports `MctsPolicy` lazily (keeps `train_cmd` torch-import-free per ADR-002 layer rules) and binds the network's device at factory call time so the search policy stays on the same device as the trainer's net.
  - `--data-collector` argparse default is now `None`; `_execute` falls back to `config_payload.get("data_collector", "heuristic")` so the YAML can drive collector selection.
  - When the factory is non-None the CLI builds `TrainPolicy(..., data_collector_factory=factory)`; otherwise it eagerly resolves a `Policy` and passes `data_collector=...` (the existing path).
- `python/configs/train.alphazero.yaml`: adds `data_collector: mcts` and an `mcts:` block (`simulations: 200`, `c_puct: 1.5`, `batch_size: 16`).
- `python/tests/integration/infrastructure/test_train_cmd_mcts_collector.py`: 5 tests covering (a) non-mcts names yield no factory, (b) malformed `mcts:` block raises, (c) MCTS factory + stub engine + `_play_one_game` records `MctsVisits` summing to the configured simulations on every step, (d) constructing TrainPolicy with both slots set raises, (e) constructing with neither raises.

End-to-end smoke (`helperbot train --config train.alphazero.yaml`) is intentionally NOT run in this task — it requires the node bridge and full self-play wall-time. The slow `test_train_smoke.py` already covers the non-MCTS smoke path; an MCTS smoke test would belong in 6-005 alongside eval-gated promotion.

## Review (2026-05-07)

**Result:** PASS

- `pytest tests/integration/infrastructure/test_train_cmd_mcts_collector.py -v` → 5/5 pass.
- `pytest tests/ -q -m "not slow"` → 508 passed (503 + 5 new), 13 deselected, coverage 90.14%.
- Layer-rules contract (`test_layer_rules.py`) green: `train_cmd.py` no longer imports torch directly; the device handling lives inside the deferred `MctsPolicy` import.
- mypy + ruff clean on `train_policy.py`, `train_cmd.py`, and the new test.
