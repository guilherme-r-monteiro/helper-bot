from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from helperbot.application.usecases.evaluate_bot import EvaluateBot
from helperbot.infrastructure.adapters.disk_checkpoint_store import (
    DiskCheckpointStore,
    load_into,
)
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.cli.train_cmd import (
    _build_train_config,
    _load_config,
    _resolve_deck_pool,
    _resolve_schema,
)
from helperbot.infrastructure.cli.train_cmd import run as run_train
from helperbot.infrastructure.policies.neural_policy import NeuralPolicy
from helperbot.infrastructure.policies.random_policy import RandomPolicy

if TYPE_CHECKING:
    from helperbot.application.ports.checkpoint_store import CheckpointId


_REPO_ROOT = Path(__file__).resolve().parents[3]
_SMOKE_CONFIG = _REPO_ROOT / "python" / "configs" / "train.smoke.yaml"
_BRIDGE_SCRIPT = _REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
_SEED = 42
_EVAL_GAMES = 200
_TOLERANCE_PP = 0.02


def _node_available() -> bool:
    return shutil.which("node") is not None


def _train_one(tmp_path: Path, run_label: str) -> tuple[str, Path]:
    runs_dir = tmp_path / run_label
    checkpoint_dir = runs_dir / "checkpoints"
    metrics_path = runs_dir / "metrics.jsonl"
    exit_code = run_train(
        [
            "--config",
            str(_SMOKE_CONFIG),
            "--seed",
            str(_SEED),
            "--run-id",
            run_label,
            "--runs-dir",
            str(runs_dir),
            "--checkpoint-dir",
            str(checkpoint_dir),
            "--metrics-path",
            str(metrics_path),
        ]
    )
    if exit_code != 0:
        raise AssertionError(f"helperbot train exited {exit_code} for {run_label}")
    checkpoints = list(checkpoint_dir.glob("*.pt"))
    if len(checkpoints) != 1:
        raise AssertionError(
            f"expected exactly one checkpoint in {checkpoint_dir}, found {checkpoints}"
        )
    return run_label, checkpoints[0]


def _winrate_vs_random(
    checkpoint_path: Path,
    *,
    config_payload: dict[str, object],
    seed: int,
) -> float:
    deck_pool_for_schema = _resolve_deck_pool(config_payload, config_dir=_SMOKE_CONFIG.parent)
    schema = _resolve_schema(config_payload, deck_pool=deck_pool_for_schema)
    train_config = _build_train_config(config_payload)
    from helperbot.infrastructure.policies._network import PolicyValueNet  # noqa: PLC0415

    network = PolicyValueNet(schema, train_config.network)
    store = DiskCheckpointStore(checkpoint_path.parent)
    checkpoint_id: CheckpointId = checkpoint_path.stem  # type: ignore[assignment]
    checkpoint = store.load(checkpoint_id)
    load_into(checkpoint, model=network)

    neural = NeuralPolicy(network, device="cpu")
    random_policy = RandomPolicy.from_seed(seed)

    engine = HeadlessEngineAdapter(
        node_executable_path="node",
        bridge_script_path=str(_BRIDGE_SCRIPT),
    )
    use_case = EvaluateBot(engine=engine)
    decks = config_payload.get("decks")
    if not isinstance(decks, list) or not decks:
        raise AssertionError("smoke config must specify decks")
    deck_pool = tuple((str(deck),) for deck in decks)

    report = use_case.execute(
        player_a=neural,
        player_b=random_policy,
        n_games=_EVAL_GAMES,
        deck_pool=deck_pool,
        seed=seed,
    )
    return report.wins_a / max(1, report.n_games)


@pytest.mark.slow
@pytest.mark.skipif(
    not _node_available(),
    reason="node binary not available; skipping reproducibility e2e",
)
def test_same_seed_runs_produce_equivalent_eval(tmp_path: Path) -> None:
    config_payload = dict(_load_config(_SMOKE_CONFIG))
    run_a_label, ckpt_a = _train_one(tmp_path, "repro-a")
    run_b_label, ckpt_b = _train_one(tmp_path, "repro-b")

    win_a = _winrate_vs_random(ckpt_a, config_payload=config_payload, seed=_SEED)
    win_b = _winrate_vs_random(ckpt_b, config_payload=config_payload, seed=_SEED)
    delta = abs(win_a - win_b)
    assert delta <= _TOLERANCE_PP, (
        f"reproducibility tolerance exceeded: "
        f"run_a={run_a_label} ckpt={ckpt_a} winrate={win_a:.4f}; "
        f"run_b={run_b_label} ckpt={ckpt_b} winrate={win_b:.4f}; "
        f"delta={delta:.4f} > tolerance={_TOLERANCE_PP:.4f} (ADR-008)"
    )
