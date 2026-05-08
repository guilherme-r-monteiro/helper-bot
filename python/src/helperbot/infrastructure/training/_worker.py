from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import torch

from helperbot.application.ports.game_engine import IGameEngine
from helperbot.domain.action import Action, action_from_wire, action_to_wire
from helperbot.domain.episode import EpisodeStep
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts._expand import IExpandEngine
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy
from helperbot.infrastructure.training._network_distribution import (
    read_current_network_path,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from helperbot.domain.encoding.schema import EncodingSchema


_PLAYER1 = "player1"
_PLAYER2 = "player2"
_DEFAULT_MAX_STEPS = 5_000


@dataclass(frozen=True)
class WorkerEpisode:
    steps: tuple[EpisodeStep, ...]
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
) -> WorkerEpisode:
    if not isinstance(engine, IGameEngine):
        raise TypeError("engine must implement IGameEngine")
    if not isinstance(engine, IExpandEngine):
        raise TypeError("engine must implement IExpandEngine (snapshot/restore/apply/close)")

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

    view = engine.start_game(deck_a, deck_b, seed, game_id=game_id)
    policy.set_active_handle(view.game_id)

    try:
        steps, n_steps, terminal = _play_episode(
            engine=engine,
            policy=policy,
            view=view,
            max_steps=max_steps,
        )
    finally:
        engine.close(view.game_id)

    return WorkerEpisode(
        steps=steps,
        winner_side=_winner_side(terminal),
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
    view: Any,
    max_steps: int,
) -> tuple[tuple[EpisodeStep, ...], int, Any]:
    pending: list[EpisodeStep] = []
    last_state_hash = ""
    blacklisted: set[str] = set()
    n_steps = 0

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

        chosen, visits = policy.select_action(state_obj, legal_actions)
        step = EpisodeStep(
            state=state_obj,
            mcts_visits=_visits_to_wire(visits, legal_actions),
            action=chosen,
        )
        pending.append(step)

        wire = action_to_wire(chosen)
        view = engine.apply_action(view.game_id, wire)
        n_steps += 1
        new_hash = state_obj.content_hash
        if new_hash == last_state_hash:
            blacklisted.add(_action_key(wire))
        else:
            blacklisted.clear()
        last_state_hash = new_hash

    return tuple(pending), n_steps, view.terminal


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
