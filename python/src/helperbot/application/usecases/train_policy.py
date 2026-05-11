from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import os
import queue as queue_module
import random
import signal
import subprocess
import time
from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np
import torch

from helperbot.application.ports.checkpoint_store import (
    Checkpoint,
    CheckpointId,
    ResumeIncompatibleError,
)
from helperbot.application.ports.metrics_sink import MetricEvent
from helperbot.application.ports.run_recorder import RunId, RunMetadata, RunSummary
from helperbot.domain.action import action_from_wire, action_to_wire
from helperbot.domain.encoding.encoder import encode
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._network import (
    NetworkConfig,
    PolicyValueNet,
)
from helperbot.infrastructure.training._network_distribution import (
    publish_network,
    read_current_network_path,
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
    EngineFactory = Callable[[], IGameEngine]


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
    workers: int = 0
    worker_device: str = "cpu"
    eval_interval_steps: int = 500
    replay_capacity: int = 50_000
    shutdown_timeout_seconds: float = 30.0
    max_wall_time_seconds: float = 0.0
    max_total_train_steps: int = 0
    simulations: int = 200
    c_puct: float = 1.5
    mcts_batch_size: int = 1
    worker_max_games: int = 0
    queue_max_size: int = 1024
    queue_get_timeout: float = 0.05
    queue_drain_per_iter: int = 64
    metric_channel_promoted: str = "network.promoted"
    metric_channel_worker_error: str = "worker.error"
    checkpoint_interval_steps: int = 0
    resume_from: CheckpointId | None = None
    self_play_opponent: str = "self"

    def __post_init__(self) -> None:  # noqa: PLR0912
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
        if self.workers < -1:
            raise ValueError(f"workers must be -1, 0, or positive, got {self.workers!r}")
        if self.eval_interval_steps < 1:
            raise ValueError(
                f"eval_interval_steps must be >= 1, got {self.eval_interval_steps!r}",
            )
        if self.replay_capacity < 1:
            raise ValueError(f"replay_capacity must be >= 1, got {self.replay_capacity!r}")
        if self.shutdown_timeout_seconds < 0:
            raise ValueError(
                f"shutdown_timeout_seconds must be >= 0, got {self.shutdown_timeout_seconds!r}",
            )
        if self.simulations < 1:
            raise ValueError(f"simulations must be >= 1, got {self.simulations!r}")
        if self.c_puct <= 0:
            raise ValueError(f"c_puct must be > 0, got {self.c_puct!r}")
        if self.mcts_batch_size < 1:
            raise ValueError(f"mcts_batch_size must be >= 1, got {self.mcts_batch_size!r}")
        if self.queue_max_size < 1:
            raise ValueError(f"queue_max_size must be >= 1, got {self.queue_max_size!r}")
        if self.worker_device not in {"cpu", "cuda", "auto"}:
            raise ValueError(
                f"worker_device must be 'cpu', 'cuda', or 'auto', got {self.worker_device!r}",
            )
        if self.checkpoint_interval_steps < 0:
            raise ValueError(
                f"checkpoint_interval_steps must be >= 0, got {self.checkpoint_interval_steps!r}",
            )
        if self.self_play_opponent not in {"self", "heuristic"}:
            raise ValueError(
                f"self_play_opponent must be 'self' or 'heuristic', "
                f"got {self.self_play_opponent!r}",
            )


@dataclass
class TrainingSample:
    zone_indices: torch.Tensor
    scalars: torch.Tensor
    action_features: torch.Tensor
    chosen_action_index: int
    reward: float
    mcts_visits: MctsVisits | None = None


_TrainingSample = TrainingSample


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
    engine_factory: EngineFactory | None = None
    opponent_policy_factory: Callable[[], Policy] | None = None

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
        if config.workers != 0:
            return self._execute_continuous(
                config=config,
                seed=seed,
                deck_pool=deck_pool,
                run_id=run_id,
                config_overrides=config_overrides,
            )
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
        samples: list[TrainingSample] = []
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

    def _execute_continuous(  # noqa: PLR0912, PLR0915
        self,
        *,
        config: TrainConfig,
        seed: int,
        deck_pool: Sequence[Sequence[str]],
        run_id: RunId | None,
        config_overrides: Mapping[str, object] | None,
    ) -> TrainResult:
        if self.engine_factory is None:
            raise ValueError(
                "TrainPolicy.engine_factory is required when TrainConfig.workers != 0",
            )
        seed_everything(seed)
        _configure_torch_mp_sharing()

        from helperbot.infrastructure.training._worker import (  # noqa: PLC0415
            WorkerLaunchArgs,
            worker_main,
        )

        config_payload = _config_to_payload(config, overrides=config_overrides)
        metadata = RunMetadata(
            config=config_payload,
            seed=seed,
            git_commit=_git_commit(),
        )
        actual_run_id = self.run_recorder.start_run(metadata, run_id=run_id)
        run_dir = self.run_recorder.path_for(actual_run_id)

        device = _resolve_device(config.device)
        net = PolicyValueNet(self.schema, config.network).to(device)
        net.train()
        optimizer = torch.optim.AdamW(net.parameters(), lr=config.learning_rate)

        resume_step = 0
        resumed_replay_path: str | None = None
        current_config_hash = _config_hash(config_payload)
        if config.resume_from is not None:
            resume_checkpoint = self.checkpoint_store.load(config.resume_from)
            if resume_checkpoint.config_hash != current_config_hash:
                raise ResumeIncompatibleError(
                    expected_hash=current_config_hash,
                    actual_hash=resume_checkpoint.config_hash,
                )
            net.load_state_dict(dict(resume_checkpoint.model_state_dict), strict=True)
            optimizer.load_state_dict(dict(resume_checkpoint.optimizer_state_dict))
            resume_step = resume_checkpoint.effective_train_step_count
            resumed_replay_path = resume_checkpoint.replay_buffer_path

        publish_network(
            run_dir,
            step=resume_step,
            state_dict={
                key: tensor.detach().cpu().clone() for key, tensor in net.state_dict().items()
            },
            run_id=str(actual_run_id),
        )

        n_workers = _resolve_worker_count(config.workers)
        deck_pool_tuple: tuple[tuple[str, ...], ...] = tuple(
            tuple(str(card) for card in deck) for deck in deck_pool
        )
        if config.self_play_opponent == "heuristic" and self.opponent_policy_factory is None:
            raise ValueError(
                "TrainConfig.self_play_opponent='heuristic' requires "
                "TrainPolicy.opponent_policy_factory to be set",
            )

        ctx = mp.get_context("spawn")
        mp_queue: Any = ctx.Queue(maxsize=config.queue_max_size)
        shutdown_event = ctx.Event()

        worker_processes: list[mp.process.BaseProcess] = []
        for worker_id in range(n_workers):
            launch_args = WorkerLaunchArgs(
                worker_id=worker_id,
                schema=self.schema,
                network_config=config.network,
                run_dir=run_dir,
                deck_pool=deck_pool_tuple,
                base_seed=seed,
                simulations=config.simulations,
                c_puct=config.c_puct,
                batch_size=config.mcts_batch_size,
                device=_resolve_worker_device_str(config.worker_device),
                max_games=config.worker_max_games,
                engine_factory=self.engine_factory,
                queue=mp_queue,
                shutdown_event=shutdown_event,
                opponent_policy_factory=(
                    self.opponent_policy_factory
                    if config.self_play_opponent == "heuristic"
                    else None
                ),
            )
            proc = ctx.Process(
                target=worker_main,
                args=(launch_args,),
                name=f"helperbot-worker-{worker_id}",
                daemon=False,
            )
            proc.start()
            worker_processes.append(proc)

        prev_sigint = signal.getsignal(signal.SIGINT)
        prev_sigterm = signal.getsignal(signal.SIGTERM)

        def _signal_shutdown(_signum: int, _frame: object) -> None:
            shutdown_event.set()

        signal.signal(signal.SIGINT, _signal_shutdown)
        signal.signal(signal.SIGTERM, _signal_shutdown)

        replay: deque[TrainingSample] = deque(maxlen=config.replay_capacity)
        if resumed_replay_path is not None:
            _restore_replay_deque(replay, resumed_replay_path, run_dir)
        rng = random.Random(seed + 99991)
        train_step_count = resume_step
        n_episodes_drained = 0
        n_promotions = 0
        n_worker_errors = 0
        eval_history: list[Mapping[str, object]] = []
        last_promoted_step = 0
        final_loss = 0.0
        started_at = time.monotonic()

        try:
            while not shutdown_event.is_set():
                if (
                    config.max_total_train_steps > 0
                    and train_step_count >= config.max_total_train_steps
                ):
                    break
                if (
                    config.max_wall_time_seconds > 0.0
                    and (time.monotonic() - started_at) >= config.max_wall_time_seconds
                ):
                    break

                drained_this_iter = self._drain_queue(
                    mp_queue=mp_queue,
                    replay=replay,
                    config=config,
                    n_episodes_drained_so_far=n_episodes_drained,
                )
                n_episodes_drained += drained_this_iter.episodes
                n_worker_errors += drained_this_iter.errors

                if not _alive_workers(worker_processes) and mp_queue.empty():
                    break

                if len(replay) < max(config.batch_size, 1):
                    time.sleep(0.01)
                    continue

                batch = _sample_batch(replay, config.batch_size, rng)
                components = _train_one_step(
                    net=net,
                    optimizer=optimizer,
                    batch=batch,
                    policy_loss_weight=config.policy_loss_weight,
                    value_loss_weight=config.value_loss_weight,
                    l2_loss_weight=config.l2_loss_weight,
                    device=device,
                )
                train_step_count += 1
                final_loss = components.total
                self.metrics_sink.emit(
                    MetricEvent(
                        channel=config.metric_channel_step,
                        step=train_step_count,
                        fields={
                            "loss": components.total,
                            "policy_loss": components.policy,
                            "value_loss": components.value,
                            "l2_loss": components.l2,
                            "replay_size": len(replay),
                        },
                    )
                )

                if (
                    config.checkpoint_interval_steps > 0
                    and train_step_count % config.checkpoint_interval_steps == 0
                ):
                    periodic_id = CheckpointId(
                        f"{actual_run_id}-step-{train_step_count}",
                    )
                    replay_path = _persist_replay_deque(
                        replay,
                        run_dir=run_dir,
                        checkpoint_id=str(periodic_id),
                    )
                    periodic_checkpoint = Checkpoint(
                        step=train_step_count,
                        model_state_dict={
                            key: tensor.detach().cpu().clone()
                            for key, tensor in net.state_dict().items()
                        },
                        optimizer_state_dict=optimizer.state_dict(),
                        config_hash=current_config_hash,
                        git_commit=metadata.git_commit,
                        seed=seed,
                        train_step_count=train_step_count,
                        replay_buffer_path=replay_path,
                    )
                    self.checkpoint_store.save(
                        periodic_checkpoint,
                        checkpoint_id=periodic_id,
                    )

                if (
                    config.eval_games > 0
                    and self.eval_player_factory is not None
                    and train_step_count % config.eval_interval_steps == 0
                ):
                    promotion_fields = self._run_continuous_eval_gate(
                        challenger_net=net,
                        run_dir=run_dir,
                        config=config,
                        seed=seed,
                        deck_pool=deck_pool,
                        train_step=train_step_count,
                        n_promotions=n_promotions,
                        from_step=last_promoted_step,
                    )
                    eval_history.append(promotion_fields)
                    if promotion_fields.get("promoted"):
                        publish_network(
                            run_dir,
                            step=train_step_count,
                            state_dict={
                                key: tensor.detach().cpu().clone()
                                for key, tensor in net.state_dict().items()
                            },
                            run_id=str(actual_run_id),
                        )
                        self.metrics_sink.emit(
                            MetricEvent(
                                channel=config.metric_channel_promoted,
                                step=train_step_count,
                                fields={
                                    "from_step": last_promoted_step,
                                    "to_step": train_step_count,
                                    "win_rate": promotion_fields.get("win_rate_a"),
                                    "games": promotion_fields.get("games"),
                                },
                            )
                        )
                        n_promotions += 1
                        last_promoted_step = train_step_count
        finally:
            shutdown_event.set()
            self._shutdown_workers(worker_processes, config.shutdown_timeout_seconds)
            tail = self._drain_queue(
                mp_queue=mp_queue,
                replay=replay,
                config=config,
                n_episodes_drained_so_far=n_episodes_drained,
                until_empty=True,
            )
            n_episodes_drained += tail.episodes
            n_worker_errors += tail.errors
            try:
                mp_queue.close()
                mp_queue.join_thread()
            except Exception:
                pass
            signal.signal(signal.SIGINT, prev_sigint)
            signal.signal(signal.SIGTERM, prev_sigterm)

        net.eval()
        final_replay_path: str | None = None
        if config.checkpoint_interval_steps > 0:
            final_replay_path = _persist_replay_deque(
                replay,
                run_dir=run_dir,
                checkpoint_id=f"{actual_run_id}-final",
            )
        checkpoint = Checkpoint(
            step=train_step_count,
            model_state_dict={
                key: tensor.detach().cpu().clone() for key, tensor in net.state_dict().items()
            },
            optimizer_state_dict=optimizer.state_dict(),
            config_hash=current_config_hash,
            git_commit=metadata.git_commit,
            seed=seed,
            train_step_count=train_step_count,
            replay_buffer_path=final_replay_path,
        )
        checkpoint_id = CheckpointId(f"{actual_run_id}-final")
        self.checkpoint_store.save(checkpoint, checkpoint_id=checkpoint_id)

        wall_time = time.monotonic() - started_at
        extra: dict[str, object] = {
            "mode": "continuous",
            "n_workers": n_workers,
            "n_episodes_drained": n_episodes_drained,
            "n_train_steps": train_step_count,
            "n_promotions": n_promotions,
            "n_worker_errors": n_worker_errors,
            "checkpoint_id": str(checkpoint_id),
            "eval_history": eval_history,
            "wall_time_seconds": wall_time,
            "replay_size": len(replay),
        }
        summary = RunSummary(
            total_steps=train_step_count,
            final_eval={"final_loss": final_loss, "n_promotions": float(n_promotions)},
            extra=extra,
        )
        self.run_recorder.finalize(actual_run_id, summary)
        self.metrics_sink.close()

        return TrainResult(
            run_id=actual_run_id,
            checkpoint_id=checkpoint_id,
            final_loss=final_loss,
            n_self_play_games=n_episodes_drained,
            n_train_steps=train_step_count,
            summary=summary,
        )

    def _drain_queue(
        self,
        *,
        mp_queue: Any,
        replay: deque[TrainingSample],
        config: TrainConfig,
        n_episodes_drained_so_far: int,
        until_empty: bool = False,
    ) -> _DrainStats:
        episodes = 0
        errors = 0
        cap = (1 << 30) if until_empty else config.queue_drain_per_iter
        timeout = 0.0 if until_empty else config.queue_get_timeout
        while episodes + errors < cap:
            try:
                item = mp_queue.get_nowait() if until_empty else mp_queue.get(timeout=timeout)
            except queue_module.Empty:
                break
            kind = item[0]
            if kind == "episode":
                _, worker_id, episode = item
                replay.extend(episode.samples)
                episodes += 1
                self.metrics_sink.emit(
                    MetricEvent(
                        channel=config.metric_channel_episode,
                        step=n_episodes_drained_so_far + episodes,
                        fields={
                            "worker_id": worker_id,
                            "winner_side": episode.winner_side or "draw",
                            "steps": episode.n_steps,
                            "samples_collected": len(episode.samples),
                        },
                    )
                )
            elif kind == "error":
                _, worker_id, message = item
                errors += 1
                self.metrics_sink.emit(
                    MetricEvent(
                        channel=config.metric_channel_worker_error,
                        step=n_episodes_drained_so_far + episodes + errors,
                        fields={"worker_id": worker_id, "error": message},
                    )
                )
        return _DrainStats(episodes=episodes, errors=errors)

    def _shutdown_workers(
        self,
        workers: Sequence[mp.process.BaseProcess],
        timeout_seconds: float,
    ) -> None:
        deadline = time.monotonic() + max(0.0, timeout_seconds)
        for proc in workers:
            remaining = max(0.0, deadline - time.monotonic())
            proc.join(timeout=remaining)
        for proc in workers:
            if proc.is_alive():
                proc.terminate()
                proc.join(timeout=5.0)
        for proc in workers:
            if proc.is_alive():
                proc.kill()
                proc.join(timeout=1.0)

    def _run_continuous_eval_gate(
        self,
        *,
        challenger_net: PolicyValueNet,
        run_dir: object,
        config: TrainConfig,
        seed: int,
        deck_pool: Sequence[Sequence[str]],
        train_step: int,
        n_promotions: int,
        from_step: int,
    ) -> Mapping[str, object]:
        from helperbot.application.usecases._promotion import should_promote  # noqa: PLC0415
        from helperbot.application.usecases.evaluate_bot import EvaluateBot  # noqa: PLC0415

        if self.eval_player_factory is None:
            return {"promoted": False, "reason": "no eval_player_factory"}

        challenger = self.eval_player_factory(challenger_net)

        champion_path = read_current_network_path(run_dir)  # type: ignore[arg-type]
        if champion_path is None:
            champion: object = self.eval_opponent
            if champion is None:
                return {"promoted": False, "reason": "no champion network published"}
        else:
            champion_net = PolicyValueNet(self.schema, config.network).to(
                next(challenger_net.parameters()).device,
            )
            state = torch.load(
                champion_path,
                map_location=next(challenger_net.parameters()).device,
                weights_only=True,
            )
            if isinstance(state, dict) and "model_state_dict" in state:
                champion_net.load_state_dict(state["model_state_dict"])
            elif isinstance(state, dict) and "state_dict" in state:
                champion_net.load_state_dict(state["state_dict"])
            elif isinstance(state, dict):
                champion_net.load_state_dict(state)
            champion_net.eval()
            champion = self.eval_player_factory(champion_net)

        evaluator = EvaluateBot(engine=self.engine)
        report = evaluator.execute(
            player_a=challenger,
            player_b=champion,  # type: ignore[arg-type]
            n_games=config.eval_games,
            deck_pool=deck_pool,
            seed=seed + config.eval_seed_offset + train_step,
        )
        decision = should_promote(
            report,
            threshold=config.eval_threshold,
            min_games=config.eval_min_games,
        )
        promoted = decision.promoted
        reason = decision.reason
        if (
            not promoted
            and n_promotions == 0
            and report.wins_a >= max(1, config.eval_min_games // 2)
        ):
            promoted = True
            reason = (
                f"first-promotion relaxed bar (wins_a={report.wins_a} "
                f">= eval_min_games/2={config.eval_min_games // 2}); ADR-011 §4"
            )
        fields: dict[str, object] = {
            "promoted": promoted,
            "win_rate_a": decision.win_rate,
            "games": decision.games,
            "threshold": decision.threshold,
            "wins_a": report.wins_a,
            "wins_b": report.wins_b,
            "draws": report.draws,
            "reason": reason,
            "from_step": from_step,
            "to_step": train_step,
        }
        self.metrics_sink.emit(
            MetricEvent(
                channel=config.metric_channel_eval,
                step=train_step,
                fields=fields,
            )
        )
        return fields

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
    ) -> tuple[list[TrainingSample], str | None, int]:
        collector = self._resolve_active_collector(data_collector)
        view = self.engine.start_game(deck_a, deck_b, seed, game_id=game_id)
        _bind_active_handle(collector, view.game_id)
        steps = 0
        last_state_hash = ""
        blacklisted: set[str] = set()
        pending: list[tuple[TrainingSample, str]] = []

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

                sample = TrainingSample(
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
        finalized: list[TrainingSample] = []
        for sample, side in pending:
            if winner_side is None:
                reward = 0.0
            elif side == winner_side:
                reward = 1.0
            else:
                reward = -1.0
            finalized.append(
                TrainingSample(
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


@dataclass(frozen=True)
class _DrainStats:
    episodes: int
    errors: int


def _configure_torch_mp_sharing() -> None:
    try:
        import torch.multiprocessing as torch_mp  # noqa: PLC0415

        if torch_mp.get_sharing_strategy() != "file_system":  # type: ignore[no-untyped-call]
            torch_mp.set_sharing_strategy("file_system")  # type: ignore[no-untyped-call]
    except (RuntimeError, ImportError):
        pass


def _resolve_worker_device_str(spec: str) -> str:
    if spec == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return spec


def _resolve_worker_count(workers: int) -> int:
    if workers > 0:
        return workers
    if workers == -1:
        cpu = os.cpu_count() or 2
        return max(1, cpu // 2 - 1)
    raise ValueError(f"workers must be > 0 or == -1 in continuous mode, got {workers!r}")


def _alive_workers(workers: Sequence[mp.process.BaseProcess]) -> bool:
    return any(proc.is_alive() for proc in workers)


def _sample_batch(
    replay: deque[TrainingSample],
    batch_size: int,
    rng: random.Random,
) -> list[TrainingSample]:
    snapshot = tuple(replay)
    return [snapshot[rng.randrange(len(snapshot))] for _ in range(batch_size)]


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
    batch: Sequence[TrainingSample],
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


def _soft_target(sample: TrainingSample, *, n_actions: int) -> torch.Tensor:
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
    batch: Sequence[TrainingSample],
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


_REPLAY_FILE_SUFFIX = ".replay.pt"


def _persist_replay_deque(
    replay: deque[TrainingSample],
    *,
    run_dir: Any,
    checkpoint_id: str,
) -> str:
    from pathlib import Path  # noqa: PLC0415

    replay_dir = Path(run_dir) / "replay"
    replay_dir.mkdir(parents=True, exist_ok=True)
    target = replay_dir / f"{checkpoint_id}{_REPLAY_FILE_SUFFIX}"
    payload = {
        "version": 1,
        "capacity": replay.maxlen,
        "samples": list(replay),
    }
    tmp_path = target.with_suffix(target.suffix + ".tmp")
    with tmp_path.open("wb") as handle:
        torch.save(payload, handle)
    os.replace(tmp_path, target)
    return str(target)


def _restore_replay_deque(
    replay: deque[TrainingSample],
    replay_buffer_path: str,
    run_dir: Any,
) -> None:
    from pathlib import Path  # noqa: PLC0415

    candidate = Path(replay_buffer_path)
    if not candidate.is_absolute():
        candidate = Path(run_dir) / candidate
    if not candidate.exists():
        return
    payload = torch.load(candidate, map_location="cpu", weights_only=False)
    if not isinstance(payload, dict):
        raise ValueError("replay buffer payload must be a dict")
    saved_capacity = payload.get("capacity")
    if saved_capacity is not None and replay.maxlen is not None and saved_capacity != replay.maxlen:
        raise ValueError(
            f"replay buffer capacity mismatch: saved {saved_capacity}, current {replay.maxlen}",
        )
    samples = payload.get("samples", [])
    if not isinstance(samples, list):
        raise ValueError("replay buffer payload 'samples' must be a list")
    for sample in samples:
        if not isinstance(sample, TrainingSample):
            raise ValueError("replay buffer entry is not a TrainingSample")
        replay.append(sample)


__all__ = [
    "TrainConfig",
    "TrainPolicy",
    "TrainResult",
    "TrainingSample",
    "seed_everything",
]
