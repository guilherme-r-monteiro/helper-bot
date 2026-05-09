from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from helperbot.domain.errors import GameAbortedError, IllegalActionError
from helperbot.domain.policy import MctsVisits
from helperbot.domain.state import GameState

from ._determinization import (
    make_seeded_rng,
    sample_determinization,
)
from ._determinization_bridge import determinization_to_wire
from ._network import PolicyValueNet
from ._observation_constraints import constraints_from_blob_dict
from .mcts._expand import IExpandEngine
from .mcts_policy import MctsPolicy

if TYPE_CHECKING:
    from collections.abc import Sequence

    import torch

    from helperbot.application.ports.game_engine import GameHandle
    from helperbot.domain.action import Action


_DEFAULT_SIMULATIONS = 100
_DEFAULT_C_PUCT = 1.0
_DEFAULT_ENSEMBLE_SIZE = 4
_DEFAULT_SAMPLER_SEED = 0
_ENSEMBLE_SEED_STRIDE = 0x9E3779B1


@runtime_checkable
class IScrubEngine(IExpandEngine, Protocol):
    def scrub_snapshot(
        self,
        blob: bytes,
        determinization: dict[str, Any],
    ) -> bytes: ...


class PlayTimeMctsPolicy:
    def __init__(
        self,
        network: PolicyValueNet,
        *,
        engine: IScrubEngine,
        simulations: int = _DEFAULT_SIMULATIONS,
        c_puct: float = _DEFAULT_C_PUCT,
        ensemble_size: int = _DEFAULT_ENSEMBLE_SIZE,
        sampler_seed: int = _DEFAULT_SAMPLER_SEED,
        device: torch.device | str | None = None,
        batch_size: int = 1,
    ) -> None:
        if not isinstance(network, PolicyValueNet):
            raise TypeError("network must be a PolicyValueNet")
        if not callable(getattr(engine, "scrub_snapshot", None)):
            raise TypeError("engine must implement scrub_snapshot(blob, determinization)")
        if simulations < 0:
            raise ValueError("simulations must be non-negative")
        if ensemble_size < 1:
            raise ValueError("ensemble_size must be at least 1")
        if not isinstance(sampler_seed, int):
            raise TypeError("sampler_seed must be an int")

        self._engine = engine
        self._inner = MctsPolicy(
            network,
            engine=engine,
            simulations=simulations,
            c_puct=c_puct,
            device=device,
            batch_size=batch_size,
        )
        self._default_simulations = simulations
        self._ensemble_size = ensemble_size
        self._sampler_seed = sampler_seed
        self._active_handle: GameHandle | None = None
        self._perspective_index: int | None = None

    @property
    def network(self) -> PolicyValueNet:
        return self._inner.network

    @property
    def device(self) -> torch.device:
        return self._inner.device

    @property
    def ensemble_size(self) -> int:
        return self._ensemble_size

    @property
    def sampler_seed(self) -> int:
        return self._sampler_seed

    def set_active_handle(
        self,
        handle: GameHandle,
        *,
        perspective_player_index: int,
    ) -> None:
        if perspective_player_index < 0:
            raise ValueError("perspective_player_index must be non-negative")
        self._active_handle = handle
        self._perspective_index = perspective_player_index

    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        del observation
        if not legal_actions:
            raise IllegalActionError("PlayTimeMctsPolicy received an empty legal_actions sequence")
        if self._active_handle is None or self._perspective_index is None:
            raise RuntimeError(
                "PlayTimeMctsPolicy.set_active_handle must be called before select_action",
            )

        n_sims = simulations if simulations is not None else self._default_simulations
        root_blob = self._engine.snapshot(self._active_handle)
        try:
            blob_dict = json.loads(root_blob.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"snapshot blob is not valid JSON UTF-8: {exc}") from exc

        constraints = constraints_from_blob_dict(
            blob_dict,
            perspective_player_index=self._perspective_index,
        )

        aggregate: dict[int, int] = {}
        ensembles_succeeded = 0
        last_error: GameAbortedError | None = None
        for ensemble_index in range(self._ensemble_size):
            seed = self._sampler_seed + ensemble_index * _ENSEMBLE_SEED_STRIDE
            rng = make_seeded_rng(seed)
            determinization = sample_determinization(constraints, rng)
            det_wire = determinization_to_wire(determinization)
            scrubbed_blob = self._engine.scrub_snapshot(root_blob, det_wire)

            search_handle = f"playtime-mcts-{self._active_handle}-{ensemble_index}"
            view = self._engine.restore(scrubbed_blob, new_handle=search_handle)
            try:
                self._inner.set_active_handle(search_handle)
                ensemble_obs = GameState(engine_view=dict(view.state))
                _, visits = self._inner.select_action(
                    ensemble_obs,
                    legal_actions,
                    simulations=n_sims,
                )
            except GameAbortedError as exc:
                last_error = exc
                visits = None
            finally:
                self._engine.close(search_handle)

            if visits is not None:
                ensembles_succeeded += 1
                for action_index, count in visits.counts.items():
                    aggregate[action_index] = aggregate.get(action_index, 0) + count

        if ensembles_succeeded == 0 and last_error is not None:
            raise last_error
        if not aggregate:
            return legal_actions[0], MctsVisits(counts={})
        chosen_index = max(aggregate, key=lambda key: aggregate[key])
        return legal_actions[chosen_index], MctsVisits(counts=aggregate)


__all__ = ["IScrubEngine", "PlayTimeMctsPolicy"]
