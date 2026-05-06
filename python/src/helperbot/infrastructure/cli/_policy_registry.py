from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy
from helperbot.infrastructure.policies.random_policy import RandomPolicy

if TYPE_CHECKING:
    from collections.abc import Callable

    from helperbot.domain.policy import Policy


_CHECKPOINT_URI_PREFIX = "checkpoint:"


def _make_random(seed: int) -> Policy:
    return RandomPolicy.from_seed(seed)


def _make_heuristic(seed: int) -> Policy:
    del seed
    return HeuristicPolicy()


_BUILTIN_FACTORIES: dict[str, Callable[[int], Policy]] = {
    "random": _make_random,
    "heuristic": _make_heuristic,
}


def available_policy_ids() -> tuple[str, ...]:
    return (*sorted(_BUILTIN_FACTORIES), f"{_CHECKPOINT_URI_PREFIX}<path>")


def build_policy(policy_id: str, *, seed: int) -> Policy:
    if policy_id.startswith(_CHECKPOINT_URI_PREFIX):
        return _make_neural_from_checkpoint(policy_id[len(_CHECKPOINT_URI_PREFIX) :], seed=seed)
    factory = _BUILTIN_FACTORIES.get(policy_id)
    if factory is None:
        raise ValueError(
            f"unknown policy id: {policy_id!r} "
            f"(available: random, heuristic, checkpoint:<path-or-dir>)"
        )
    return factory(seed)


def _make_neural_from_checkpoint(target: str, *, seed: int) -> Policy:
    del seed
    from helperbot.application.ports.checkpoint_store import CheckpointId  # noqa: PLC0415
    from helperbot.infrastructure.adapters.disk_checkpoint_store import (  # noqa: PLC0415
        DiskCheckpointStore,
        load_into,
    )
    from helperbot.infrastructure.cli.train_cmd import (  # noqa: PLC0415
        _build_train_config,
        _load_config,
        _resolve_deck_pool,
        _resolve_schema,
    )
    from helperbot.infrastructure.policies._network import PolicyValueNet  # noqa: PLC0415
    from helperbot.infrastructure.policies.neural_policy import NeuralPolicy  # noqa: PLC0415

    if not target:
        raise ValueError(
            "checkpoint URI must include a path: checkpoint:<file.pt> or checkpoint:<dir>"
        )
    checkpoint_path = _resolve_checkpoint_path(Path(target))
    config_path = _find_config_for_checkpoint(checkpoint_path)
    config_payload = _load_config(config_path)

    train_config = _build_train_config(config_payload)
    try:
        deck_pool = _resolve_deck_pool(config_payload, config_dir=config_path.parent)
    except (FileNotFoundError, ValueError):
        deck_pool = ()
    schema = _resolve_schema(config_payload, deck_pool=deck_pool)

    network = PolicyValueNet(schema, train_config.network)
    store = DiskCheckpointStore(checkpoint_path.parent)
    checkpoint_id = CheckpointId(checkpoint_path.stem)
    checkpoint = store.load(checkpoint_id)
    load_into(checkpoint, model=network)
    return NeuralPolicy(network, device="cpu")


def _resolve_checkpoint_path(target: Path) -> Path:
    if target.is_dir():
        candidates = sorted(target.glob("*.pt"))
        if not candidates:
            raise FileNotFoundError(f"no .pt files in checkpoint directory: {target}")
        return candidates[-1].resolve()
    if not target.exists():
        with_ext = target.with_suffix(".pt")
        if with_ext.exists():
            return with_ext.resolve()
        raise FileNotFoundError(f"checkpoint not found: {target}")
    return target.resolve()


def _find_config_for_checkpoint(checkpoint: Path) -> Path:
    candidates = (
        checkpoint.parent / "config.json",
        checkpoint.parent.parent / "config.json",
        checkpoint.parent / "config.yaml",
        checkpoint.parent.parent / "config.yaml",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    searched = ", ".join(str(c) for c in candidates)
    raise FileNotFoundError(
        f"could not locate config.json/config.yaml for checkpoint {checkpoint} "
        f"(searched: {searched})"
    )
