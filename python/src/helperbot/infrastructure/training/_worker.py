from __future__ import annotations

import contextlib
import queue as queue_module
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import torch

from helperbot.application.ports.game_engine import IGameEngine
from helperbot.application.usecases.train_policy import TrainingSample
from helperbot.domain.action import Action, action_from_wire, action_to_wire
from helperbot.domain.encoding.encoder import encode
from helperbot.domain.episode import EpisodeStep
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts._expand import IExpandEngine
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy
from helperbot.infrastructure.training._network_distribution import (
    read_current_network_path,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from multiprocessing.synchronize import Event as MpEvent
    from pathlib import Path

    from helperbot.domain.encoding.schema import EncodingSchema


@dataclass(frozen=True)
class WorkerLaunchArgs:
    worker_id: int
    schema: EncodingSchema
    network_config: NetworkConfig
    run_dir: Path
    deck_pool: tuple[tuple[str, ...], ...]
    base_seed: int
    simulations: int
    c_puct: float
    batch_size: int
    device: str
    max_games: int
    engine_factory: Callable[[], IGameEngine]
    queue: Any
    shutdown_event: MpEvent
    queue_put_timeout: float = 1.0
    opponent_policy_factory: Callable[[], Any] | None = None


def worker_main(args: WorkerLaunchArgs) -> None:
    if not args.deck_pool:
        return
    try:
        import torch.multiprocessing as torch_mp  # noqa: PLC0415

        if torch_mp.get_sharing_strategy() != "file_system":  # type: ignore[no-untyped-call]
            torch_mp.set_sharing_strategy("file_system")  # type: ignore[no-untyped-call]
    except (RuntimeError, ImportError):
        pass
    engine = args.engine_factory()
    rng = random.Random(args.base_seed * 1_000_003 + args.worker_id * 17 + 1)
    games_played = 0
    try:
        while not args.shutdown_event.is_set():
            if args.max_games > 0 and games_played >= args.max_games:
                break
            game_seed = rng.randrange(1 << 31)
            deck_a, deck_b = _select_deck_pair(args.deck_pool, rng)
            training_side = (
                (_PLAYER1 if games_played % 2 == 0 else _PLAYER2)
                if args.opponent_policy_factory is not None
                else None
            )
            try:
                episode = run_one_episode(
                    engine=engine,
                    schema=args.schema,
                    network_config=args.network_config,
                    run_dir=args.run_dir,
                    seed=game_seed,
                    game_id=f"worker{args.worker_id}-game{games_played}",
                    deck_a=deck_a,
                    deck_b=deck_b,
                    simulations=args.simulations,
                    c_puct=args.c_puct,
                    batch_size=args.batch_size,
                    device=args.device,
                    opponent_policy_factory=args.opponent_policy_factory,
                    training_side=training_side,
                )
            except Exception as exc:
                _put_with_shutdown(
                    args.queue,
                    ("error", args.worker_id, repr(exc)),
                    args.shutdown_event,
                    args.queue_put_timeout,
                )
                continue
            _put_with_shutdown(
                args.queue,
                ("episode", args.worker_id, episode),
                args.shutdown_event,
                args.queue_put_timeout,
            )
            games_played += 1
    finally:
        close_all = getattr(engine, "close_all", None)
        if callable(close_all):
            with contextlib.suppress(Exception):
                close_all()


def _put_with_shutdown(
    q: Any,
    item: Any,
    shutdown_event: MpEvent,
    timeout: float,
) -> None:
    while not shutdown_event.is_set():
        try:
            q.put(item, timeout=timeout)
            return
        except queue_module.Full:
            continue


def _select_deck_pair(
    deck_pool: tuple[tuple[str, ...], ...],
    rng: random.Random,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if len(deck_pool) == 1:
        return deck_pool[0], deck_pool[0]
    first_idx = rng.randrange(len(deck_pool))
    second_idx = rng.randrange(len(deck_pool) - 1)
    if second_idx >= first_idx:
        second_idx += 1
    return deck_pool[first_idx], deck_pool[second_idx]


_PLAYER1 = "player1"
_PLAYER2 = "player2"
_DEFAULT_MAX_STEPS = 5_000


@dataclass(frozen=True)
class WorkerEpisode:
    steps: tuple[EpisodeStep, ...]
    samples: tuple[TrainingSample, ...]
    winner_side: str | None
    n_steps: int


def run_one_episode(
    *,
    engine: IGameEngine,
    schema: EncodingSchema,
    network_config: NetworkConfig,
    run_dir: Path,
    seed: int,
    game_id: str,
    deck_a: Sequence[str],
    deck_b: Sequence[str],
    simulations: int,
    c_puct: float = 1.0,
    batch_size: int = 1,
    device: torch.device | str = "cpu",
    max_steps: int = _DEFAULT_MAX_STEPS,
    opponent_policy_factory: Callable[[], Any] | None = None,
    training_side: str | None = None,
) -> WorkerEpisode:
    if not isinstance(engine, IGameEngine):
        raise TypeError("engine must implement IGameEngine")
    if not isinstance(engine, IExpandEngine):
        raise TypeError("engine must implement IExpandEngine (snapshot/restore/apply/close)")
    if (opponent_policy_factory is None) != (training_side is None):
        raise ValueError(
            "opponent_policy_factory and training_side must be set together (or neither)",
        )
    if training_side is not None and training_side not in (_PLAYER1, _PLAYER2):
        raise ValueError(
            f"training_side must be {_PLAYER1!r} or {_PLAYER2!r}, got {training_side!r}",
        )

    net = _load_network(
        schema=schema,
        network_config=network_config,
        run_dir=run_dir,
        device=device,
    )
    policy = MctsPolicy(
        net,
        engine=cast("IExpandEngine", engine),
        simulations=simulations,
        c_puct=c_puct,
        batch_size=batch_size,
        device=net.parameters().__next__().device,
    )

    opponent = opponent_policy_factory() if opponent_policy_factory is not None else None

    view = engine.start_game(deck_a, deck_b, seed, game_id=game_id)
    policy.set_active_handle(view.game_id)

    try:
        steps, samples, n_steps, terminal = _play_episode(
            engine=engine,
            policy=policy,
            net=net,
            schema=schema,
            view=view,
            max_steps=max_steps,
            opponent_policy=opponent,
            training_side=training_side,
        )
    finally:
        engine.close(view.game_id)

    winner_side = _winner_side(terminal)
    finalized_samples = _apply_terminal_reward(samples, winner_side)
    return WorkerEpisode(
        steps=steps,
        samples=finalized_samples,
        winner_side=winner_side,
        n_steps=n_steps,
    )


def _load_network(
    *,
    schema: EncodingSchema,
    network_config: NetworkConfig,
    run_dir: Path,
    device: torch.device | str,
) -> PolicyValueNet:
    weights_path = read_current_network_path(run_dir)
    if weights_path is None:
        raise RuntimeError(
            f"no current_network symlink found in {run_dir}; trainer must publish "
            "an initial network before workers start",
        )
    target_device = torch.device(device)
    net = PolicyValueNet(schema, network_config).to(target_device)
    state = torch.load(weights_path, map_location=target_device, weights_only=True)
    if isinstance(state, dict) and "model_state_dict" in state:
        net.load_state_dict(state["model_state_dict"])
    elif isinstance(state, dict) and "state_dict" in state:
        net.load_state_dict(state["state_dict"])
    elif isinstance(state, dict):
        net.load_state_dict(state)
    else:
        raise RuntimeError(f"unexpected checkpoint payload type: {type(state).__name__}")
    net.eval()
    return net


def _play_episode(
    *,
    engine: IGameEngine,
    policy: MctsPolicy,
    net: PolicyValueNet,
    schema: EncodingSchema,
    view: Any,
    max_steps: int,
    opponent_policy: Any | None = None,
    training_side: str | None = None,
) -> tuple[tuple[EpisodeStep, ...], tuple[_PendingSample, ...], int, Any]:
    pending_steps: list[EpisodeStep] = []
    pending_samples: list[_PendingSample] = []
    last_state_hash = ""
    blacklisted: set[str] = set()
    n_steps = 0
    mixed_mode = opponent_policy is not None and training_side is not None

    while view.terminal is None and n_steps < max_steps:
        if not view.legal_actions:
            break
        active_name = view.state.get("activePlayer")
        if not isinstance(active_name, str) or active_name not in (_PLAYER1, _PLAYER2):
            break
        state_obj = GameState(engine_view=view.state)
        candidates = tuple(
            (raw, action_from_wire(raw))
            for raw in view.legal_actions
            if _action_key(raw) not in blacklisted
        )
        if not candidates:
            break
        legal_actions = tuple(action for _, action in candidates)

        is_training_move = (not mixed_mode) or (active_name == training_side)
        if is_training_move:
            chosen, visits = policy.select_action(state_obj, legal_actions)
        else:
            assert opponent_policy is not None  # established by mixed_mode
            chosen, visits = opponent_policy.select_action(state_obj, legal_actions)
        chosen_index = legal_actions.index(chosen)

        step = EpisodeStep(
            state=state_obj,
            mcts_visits=_visits_to_wire(visits, legal_actions),
            action=chosen,
        )
        pending_steps.append(step)

        if is_training_move:
            encoded_observation = encode(state_obj, schema)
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
            pending_samples.append(_PendingSample(sample=sample, active_side=active_name))

        wire = action_to_wire(chosen)
        view = engine.apply_action(view.game_id, wire)
        n_steps += 1
        new_hash = state_obj.content_hash
        if new_hash == last_state_hash:
            blacklisted.add(_action_key(wire))
        else:
            blacklisted.clear()
        last_state_hash = new_hash

    return tuple(pending_steps), tuple(pending_samples), n_steps, view.terminal


@dataclass(frozen=True)
class _PendingSample:
    sample: TrainingSample
    active_side: str


def _apply_terminal_reward(
    pending: tuple[_PendingSample, ...],
    winner_side: str | None,
) -> tuple[TrainingSample, ...]:
    finalized: list[TrainingSample] = []
    for entry in pending:
        if winner_side is None:
            reward = 0.0
        elif entry.active_side == winner_side:
            reward = 1.0
        else:
            reward = -1.0
        finalized.append(
            TrainingSample(
                zone_indices=entry.sample.zone_indices,
                scalars=entry.sample.scalars,
                action_features=entry.sample.action_features,
                chosen_action_index=entry.sample.chosen_action_index,
                reward=reward,
                mcts_visits=entry.sample.mcts_visits,
            )
        )
    return tuple(finalized)


def _visits_to_wire(visits: object | None, legal_actions: Sequence[Action]) -> dict[str, int]:
    wire_visits: dict[str, int] = {}
    if visits is None:
        return wire_visits
    counts = getattr(visits, "counts", None)
    if not counts:
        return wire_visits
    for index, count in counts.items():
        if 0 <= index < len(legal_actions):
            wire_visits[_action_key(action_to_wire(legal_actions[index]))] = count
    return wire_visits


def _action_key(wire: dict[str, Any] | object) -> str:
    if not isinstance(wire, dict):
        return repr(wire)
    parts = [f"{k}={wire[k]!r}" for k in sorted(wire)]
    return ";".join(parts)


def _winner_side(terminal: object) -> str | None:
    if terminal is None:
        return None
    winner = getattr(terminal, "winner", None)
    if isinstance(winner, str):
        return winner
    return None
