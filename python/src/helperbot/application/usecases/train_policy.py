from __future__ import annotations

import hashlib
import json
import random
import subprocess
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
import torch

from helperbot.application.ports.checkpoint_store import Checkpoint, CheckpointId
from helperbot.application.ports.metrics_sink import MetricEvent
from helperbot.application.ports.run_recorder import RunId, RunMetadata, RunSummary
from helperbot.domain.action import action_from_wire, action_to_wire
from helperbot.domain.encoding.encoder import encode
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._network import (
    NetworkConfig,
    PolicyValueNet,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from helperbot.application.ports.checkpoint_store import ICheckpointStore
    from helperbot.application.ports.game_engine import GameHandle, IGameEngine
    from helperbot.application.ports.metrics_sink import IMetricsSink
    from helperbot.application.ports.run_recorder import IRunRecorder
    from helperbot.domain.encoding.schema import EncodingSchema
    from helperbot.domain.policy import MctsVisits, Policy

    DataCollectorFactory = Callable[[PolicyValueNet], Policy]


_MAX_STEPS_PER_GAME = 5_000
_PLAYER1 = "player1"
_PLAYER2 = "player2"


@dataclass(frozen=True)
class TrainConfig:
    n_self_play_games: int = 100
    train_steps: int = 200
    batch_size: int = 64
    learning_rate: float = 1e-3
    policy_loss_weight: float = 1.0
    value_loss_weight: float = 1.0
    l2_loss_weight: float = 1e-4
    network: NetworkConfig = field(default_factory=NetworkConfig)
    device: str = "auto"
    metric_channel_step: str = "trainer.step"
    metric_channel_episode: str = "worker.episode_completed"
    metric_channel_eval: str = "eval.report"
    eval_games: int = 0
    eval_threshold: float = 0.55
    eval_min_games: int = 20
    eval_seed_offset: int = 7919

    def __post_init__(self) -> None:
        for name, value in (
            ("n_self_play_games", self.n_self_play_games),
            ("train_steps", self.train_steps),
            ("batch_size", self.batch_size),
        ):
            if not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive int, got {value!r}")
        if self.learning_rate <= 0:
            raise ValueError("learning_rate must be > 0")
        for name, weight in (
            ("policy_loss_weight", self.policy_loss_weight),
            ("value_loss_weight", self.value_loss_weight),
            ("l2_loss_weight", self.l2_loss_weight),
        ):
            if weight < 0:
                raise ValueError(f"{name} must be >= 0, got {weight!r}")
        if self.eval_games < 0:
            raise ValueError(f"eval_games must be >= 0, got {self.eval_games!r}")
        if not 0.0 < self.eval_threshold <= 1.0:
            raise ValueError(
                f"eval_threshold must be in (0, 1], got {self.eval_threshold!r}",
            )
        if self.eval_min_games < 1:
            raise ValueError(f"eval_min_games must be >= 1, got {self.eval_min_games!r}")
        if self.device not in {"auto", "cpu", "cuda"}:
            raise ValueError(f"device must be one of 'auto'/'cpu'/'cuda', got {self.device!r}")


@dataclass
class _TrainingSample:
    zone_indices: torch.Tensor
    scalars: torch.Tensor
    action_features: torch.Tensor
    chosen_action_index: int
    reward: float
    mcts_visits: MctsVisits | None = None


@dataclass(frozen=True)
class TrainResult:
    run_id: RunId
    checkpoint_id: CheckpointId
    final_loss: float
    n_self_play_games: int
    n_train_steps: int
    summary: RunSummary


@dataclass
class TrainPolicy:
    engine: IGameEngine
    schema: EncodingSchema
    checkpoint_store: ICheckpointStore
    run_recorder: IRunRecorder
    metrics_sink: IMetricsSink
    data_collector: Policy | None = None
    data_collector_factory: DataCollectorFactory | None = None
    eval_player_factory: DataCollectorFactory | None = None
    eval_opponent: Policy | None = None

    def __post_init__(self) -> None:
        if (self.data_collector is None) == (self.data_collector_factory is None):
            raise ValueError(
                "TrainPolicy requires exactly one of data_collector or "
                "data_collector_factory to be set",
            )
        if (self.eval_player_factory is None) != (self.eval_opponent is None):
            raise ValueError(
                "TrainPolicy.eval_player_factory and eval_opponent must be set "
                "together (or neither)",
            )

    def execute(
        self,
        *,
        config: TrainConfig,
        seed: int,
        deck_pool: Sequence[Sequence[str]],
        run_id: RunId | None = None,
        config_overrides: Mapping[str, object] | None = None,
    ) -> TrainResult:
        if not deck_pool:
            raise ValueError("deck_pool must contain at least one deck")
        seed_everything(seed)

        config_payload = _config_to_payload(config, overrides=config_overrides)
        metadata = RunMetadata(
            config=config_payload,
            seed=seed,
            git_commit=_git_commit(),
        )
        actual_run_id = self.run_recorder.start_run(metadata, run_id=run_id)

        device = _resolve_device(config.device)
        net = PolicyValueNet(self.schema, config.network).to(device)
        net.train()
        optimizer = torch.optim.AdamW(net.parameters(), lr=config.learning_rate)

        active_collector: Policy = (
            self.data_collector_factory(net)
            if self.data_collector_factory is not None
            else self.data_collector  # type: ignore[assignment]
        )

        rng = random.Random(seed)
        samples: list[_TrainingSample] = []
        for game_index in range(config.n_self_play_games):
            game_seed = rng.randrange(1 << 31)
            deck_a, deck_b = _select_deck_pair(deck_pool, rng)
            episode_samples, winner_side, steps = self._play_one_game(
                net=net,
                deck_a=deck_a,
                deck_b=deck_b,
                seed=game_seed,
                game_id=f"train-{actual_run_id}-{game_index}",
                data_collector=active_collector,
            )
            for sample in episode_samples:
                samples.append(sample)
            self.metrics_sink.emit(
                MetricEvent(
                    channel=config.metric_channel_episode,
                    step=game_index,
                    fields={
                        "winner_side": winner_side or "draw",
                        "steps": steps,
                        "samples_collected": len(episode_samples),
                    },
                )
            )

        if not samples:
            raise RuntimeError("training produced no samples; cannot fit network")

        final_loss = 0.0
        for train_step in range(config.train_steps):
            batch_indices = [rng.randrange(len(samples)) for _ in range(config.batch_size)]
            batch = [samples[i] for i in batch_indices]
            components = _train_one_step(
                net=net,
                optimizer=optimizer,
                batch=batch,
                policy_loss_weight=config.policy_loss_weight,
                value_loss_weight=config.value_loss_weight,
                l2_loss_weight=config.l2_loss_weight,
                device=device,
            )
            final_loss = components.total
            self.metrics_sink.emit(
                MetricEvent(
                    channel=config.metric_channel_step,
                    step=train_step,
                    fields={
                        "loss": components.total,
                        "policy_loss": components.policy,
                        "value_loss": components.value,
                        "l2_loss": components.l2,
                    },
                )
            )

        net.eval()
        promotion_summary = self._run_eval_gate(
            net=net,
            config=config,
            seed=seed,
            deck_pool=deck_pool,
        )
        checkpoint = Checkpoint(
            step=config.train_steps,
            model_state_dict={
                key: tensor.detach().cpu().clone() for key, tensor in net.state_dict().items()
            },
            optimizer_state_dict=optimizer.state_dict(),
            config_hash=_config_hash(config_payload),
            git_commit=metadata.git_commit,
            seed=seed,
        )
        checkpoint_id = CheckpointId(f"{actual_run_id}-final")
        self.checkpoint_store.save(checkpoint, checkpoint_id=checkpoint_id)

        extra: dict[str, object] = {
            "n_self_play_games": config.n_self_play_games,
            "samples_collected": len(samples),
            "checkpoint_id": str(checkpoint_id),
        }
        if promotion_summary is not None:
            extra["eval"] = promotion_summary
        summary = RunSummary(
            total_steps=config.train_steps,
            final_eval={"final_loss": final_loss},
            extra=extra,
        )
        self.run_recorder.finalize(actual_run_id, summary)
        self.metrics_sink.close()

        return TrainResult(
            run_id=actual_run_id,
            checkpoint_id=checkpoint_id,
            final_loss=final_loss,
            n_self_play_games=config.n_self_play_games,
            n_train_steps=config.train_steps,
            summary=summary,
        )

    def _resolve_active_collector(self, override: Policy | None) -> Policy:
        if override is not None:
            return override
        if self.data_collector is None:
            raise RuntimeError(
                "no data collector available; "
                "TrainPolicy was constructed with a factory but _play_one_game "
                "was called without a resolved collector",
            )
        return self.data_collector

    def _run_eval_gate(
        self,
        *,
        net: PolicyValueNet,
        config: TrainConfig,
        seed: int,
        deck_pool: Sequence[Sequence[str]],
    ) -> Mapping[str, object] | None:
        if config.eval_games <= 0 or self.eval_player_factory is None or self.eval_opponent is None:
            return None
        from helperbot.application.usecases._promotion import should_promote  # noqa: PLC0415
        from helperbot.application.usecases.evaluate_bot import EvaluateBot  # noqa: PLC0415

        challenger = self.eval_player_factory(net)
        evaluator = EvaluateBot(engine=self.engine)
        report = evaluator.execute(
            player_a=challenger,
            player_b=self.eval_opponent,
            n_games=config.eval_games,
            deck_pool=deck_pool,
            seed=seed + config.eval_seed_offset,
        )
        decision = should_promote(
            report,
            threshold=config.eval_threshold,
            min_games=config.eval_min_games,
        )
        fields: dict[str, object] = {
            "promoted": decision.promoted,
            "win_rate_a": decision.win_rate,
            "games": decision.games,
            "threshold": decision.threshold,
            "wins_a": report.wins_a,
            "wins_b": report.wins_b,
            "draws": report.draws,
            "reason": decision.reason,
        }
        self.metrics_sink.emit(
            MetricEvent(
                channel=config.metric_channel_eval,
                step=config.train_steps,
                fields=fields,
            )
        )
        return fields

    def _play_one_game(
        self,
        *,
        net: PolicyValueNet,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        game_id: str,
        data_collector: Policy | None = None,
    ) -> tuple[list[_TrainingSample], str | None, int]:
        collector = self._resolve_active_collector(data_collector)
        view = self.engine.start_game(deck_a, deck_b, seed, game_id=game_id)
        _bind_active_handle(collector, view.game_id)
        steps = 0
        last_state_hash = ""
        blacklisted: set[str] = set()
        pending: list[tuple[_TrainingSample, str]] = []

        try:
            while view.terminal is None and steps < _MAX_STEPS_PER_GAME:
                if not view.legal_actions:
                    break
                active_name = view.state.get("activePlayer")
                if not isinstance(active_name, str) or active_name not in (_PLAYER1, _PLAYER2):
                    break
                state = GameState(engine_view=view.state)
                candidates = tuple(
                    (raw, action_from_wire(raw))
                    for raw in view.legal_actions
                    if _action_key(raw) not in blacklisted
                )
                if not candidates:
                    break
                legal_actions = tuple(action for _, action in candidates)
                chosen, visits = collector.select_action(state, legal_actions)
                chosen_index = legal_actions.index(chosen)

                encoded_observation = encode(state, self.schema)
                zones, scalars = net.encode_observation(encoded_observation)
                action_features = net.encode_actions(legal_actions)

                sample = _TrainingSample(
                    zone_indices=zones[0].detach().clone(),
                    scalars=scalars[0].detach().clone(),
                    action_features=action_features[0].detach().clone(),
                    chosen_action_index=chosen_index,
                    reward=0.0,
                    mcts_visits=visits,
                )
                pending.append((sample, active_name))

                wire = action_to_wire(chosen)
                view = self.engine.apply_action(view.game_id, wire)
                steps += 1
                new_hash = state.content_hash
                if new_hash == last_state_hash:
                    blacklisted.add(_action_key(wire))
                else:
                    blacklisted.clear()
                last_state_hash = new_hash
        finally:
            self.engine.close(view.game_id)

        winner_side = _winner_side(view.terminal)
        finalized: list[_TrainingSample] = []
        for sample, side in pending:
            if winner_side is None:
                reward = 0.0
            elif side == winner_side:
                reward = 1.0
            else:
                reward = -1.0
            finalized.append(
                _TrainingSample(
                    zone_indices=sample.zone_indices,
                    scalars=sample.scalars,
                    action_features=sample.action_features,
                    chosen_action_index=sample.chosen_action_index,
                    reward=reward,
                    mcts_visits=sample.mcts_visits,
                )
            )
        return finalized, winner_side, steps


def _bind_active_handle(collector: Policy, game_id: GameHandle) -> None:
    set_active_handle = getattr(collector, "set_active_handle", None)
    if callable(set_active_handle):
        set_active_handle(game_id)


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


@dataclass(frozen=True)
class LossComponents:
    total: float
    policy: float
    value: float
    l2: float


def alphazero_loss(
    *,
    net: PolicyValueNet,
    batch: Sequence[_TrainingSample],
    policy_loss_weight: float,
    value_loss_weight: float,
    l2_loss_weight: float,
    device: torch.device,
) -> tuple[torch.Tensor, LossComponents]:
    """AlphaZero training loss = policy + value + l2.

    L = w_pi * policy + w_v * value + w_l2 * l2

    policy = - sum_i pi_i * log p_theta(a_i | s)
        where pi is the MCTS visit distribution (visit_i / total_visits).
        When mcts_visits is absent (Random/Heuristic samples), pi is a one-hot
        at chosen_action_index; the term then reduces to the usual NLL on the
        chosen action and is mathematically equivalent to a standard supervised
        cross-entropy.

    value  = (v_theta(s) - z)^2
        where z is the terminal reward in {-1, 0, +1} broadcast back to every
        position in the episode (ADR-005: pure terminal reward, no shaping).

    l2     = sum_theta theta^2 over trainable parameters.
        Logged as a separate component so the metric is observable; AdamW's
        built-in weight_decay would also work but hides the term from logs.
    """
    max_actions = max(sample.action_features.shape[0] for sample in batch)
    batch_size = len(batch)
    zones = torch.stack([sample.zone_indices for sample in batch]).to(device)
    scalars = torch.stack([sample.scalars for sample in batch]).to(device)
    action_features = torch.zeros(
        (batch_size, max_actions, batch[0].action_features.shape[1]),
        dtype=batch[0].action_features.dtype,
    )
    action_mask = torch.zeros((batch_size, max_actions), dtype=torch.bool)
    soft_targets = torch.zeros((batch_size, max_actions), dtype=torch.float32)
    rewards = torch.zeros((batch_size,), dtype=torch.float32)
    for row, sample in enumerate(batch):
        n = sample.action_features.shape[0]
        action_features[row, :n] = sample.action_features
        action_mask[row, :n] = True
        soft_targets[row, :n] = _soft_target(sample, n_actions=n)
        rewards[row] = sample.reward
    action_features = action_features.to(device)
    action_mask = action_mask.to(device)
    soft_targets = soft_targets.to(device)
    rewards = rewards.to(device)

    logits, value = net(zones, scalars, action_features, action_mask=action_mask)
    log_probs = torch.log_softmax(logits, dim=-1)
    safe_log_probs = log_probs.masked_fill(~action_mask, 0.0)
    policy_loss = -(soft_targets * safe_log_probs).sum(dim=-1).mean()
    value_loss = ((value - rewards) ** 2).mean()
    l2_loss = torch.zeros((), device=device)
    for param in net.parameters():
        if param.requires_grad:
            l2_loss = l2_loss + (param * param).sum()
    total: torch.Tensor = (
        policy_loss_weight * policy_loss + value_loss_weight * value_loss + l2_loss_weight * l2_loss
    )
    components = LossComponents(
        total=float(total.detach().item()),
        policy=float(policy_loss.detach().item()),
        value=float(value_loss.detach().item()),
        l2=float(l2_loss.detach().item()),
    )
    return total, components


def _soft_target(sample: _TrainingSample, *, n_actions: int) -> torch.Tensor:
    target = torch.zeros((n_actions,), dtype=torch.float32)
    visits = sample.mcts_visits
    if visits is not None and visits.counts:
        total = sum(visits.counts.values())
        if total > 0:
            for index, count in visits.counts.items():
                if 0 <= index < n_actions:
                    target[index] = count / total
            return target
    target[sample.chosen_action_index] = 1.0
    return target


def _train_one_step(
    *,
    net: PolicyValueNet,
    optimizer: torch.optim.Optimizer,
    batch: Sequence[_TrainingSample],
    policy_loss_weight: float,
    value_loss_weight: float,
    l2_loss_weight: float,
    device: torch.device,
) -> LossComponents:
    optimizer.zero_grad()
    total, components = alphazero_loss(
        net=net,
        batch=batch,
        policy_loss_weight=policy_loss_weight,
        value_loss_weight=value_loss_weight,
        l2_loss_weight=l2_loss_weight,
        device=device,
    )
    total.backward()  # type: ignore[no-untyped-call]
    optimizer.step()
    return components


def _resolve_device(spec: str) -> torch.device:
    if spec == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(spec)


def _config_to_payload(
    config: TrainConfig, *, overrides: Mapping[str, object] | None
) -> Mapping[str, object]:
    payload: dict[str, object] = {
        "n_self_play_games": config.n_self_play_games,
        "train_steps": config.train_steps,
        "batch_size": config.batch_size,
        "learning_rate": config.learning_rate,
        "policy_loss_weight": config.policy_loss_weight,
        "value_loss_weight": config.value_loss_weight,
        "l2_loss_weight": config.l2_loss_weight,
        "device": config.device,
        "network": {
            "card_dim": config.network.card_dim,
            "hidden_dim": config.network.hidden_dim,
            "trunk_hidden": config.network.trunk_hidden,
            "trunk_layers": config.network.trunk_layers,
            "max_zone_size": config.network.max_zone_size,
            "action_encoder_hidden": config.network.action_encoder_hidden,
        },
    }
    if overrides:
        for key, value in overrides.items():
            payload[str(key)] = value
    return payload


def _config_hash(payload: Mapping[str, object]) -> str:
    serialised = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=repr)
    return hashlib.sha256(serialised.encode("utf-8")).hexdigest()[:16]


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        commit = result.stdout.strip()
        if commit:
            return commit
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    return f"unknown-{int(time.time())}"


def _select_deck_pair(
    deck_pool: Sequence[Sequence[str]],
    rng: random.Random,
) -> tuple[Sequence[str], Sequence[str]]:
    if len(deck_pool) == 1:
        return deck_pool[0], deck_pool[0]
    first_idx = rng.randrange(len(deck_pool))
    second_idx = rng.randrange(len(deck_pool) - 1)
    if second_idx >= first_idx:
        second_idx += 1
    return deck_pool[first_idx], deck_pool[second_idx]


def _action_key(wire: Mapping[str, object]) -> str:
    parts = (
        str(wire.get("kind", "")),
        str(wire.get("player", "")),
        str(wire.get("cardId") or wire.get("uuid") or ""),
        str(wire.get("text", "")),
        str(wire.get("arg", "")),
    )
    return "|".join(parts)


def _winner_side(terminal: object) -> str | None:
    winner = getattr(terminal, "winner", None) if terminal is not None else None
    if winner is None:
        return None
    if winner == _PLAYER1:
        return _PLAYER1
    if winner == _PLAYER2:
        return _PLAYER2
    return None


__all__ = [
    "TrainConfig",
    "TrainPolicy",
    "TrainResult",
    "seed_everything",
]
