from __future__ import annotations

import contextlib
import itertools
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

import torch

from helperbot.domain.action import action_from_wire, action_to_wire
from helperbot.domain.encoding.encoder import encode
from helperbot.domain.errors import IllegalActionError
from helperbot.domain.policy import MctsVisits
from helperbot.domain.state import GameState

from ._network import PolicyValueNet
from .mcts import (
    Node,
    materialize_root,
    run_simulations,
    run_simulations_batched,
)
from .mcts._expand import IExpandEngine

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from helperbot.application.ports.game_engine import GameHandle, StateView, Terminal
    from helperbot.domain.action import Action

    from .mcts import ExpandFn

type PriorFnLike = Callable[[Node], Sequence[float]]
type ValueFnLike = Callable[[Node], float]


_DEFAULT_SIMULATIONS = 100
_DEFAULT_C_PUCT = 1.0
_DEFAULT_BATCH_SIZE = 1


class MctsPolicy:
    def __init__(
        self,
        network: PolicyValueNet,
        *,
        engine: IExpandEngine,
        simulations: int = _DEFAULT_SIMULATIONS,
        c_puct: float = _DEFAULT_C_PUCT,
        device: torch.device | str | None = None,
        batch_size: int = _DEFAULT_BATCH_SIZE,
    ) -> None:
        if not isinstance(network, PolicyValueNet):
            raise TypeError("network must be a PolicyValueNet")
        if not isinstance(engine, IExpandEngine):
            raise TypeError("engine must implement IExpandEngine (snapshot/restore/apply/close)")
        if simulations < 0:
            raise ValueError("simulations must be non-negative")
        if batch_size < 1:
            raise ValueError("batch_size must be at least 1")

        target_device = torch.device(device) if device is not None else _resolve_default_device()
        self._network = network.to(target_device)
        self._network.eval()
        self._device = target_device
        self._engine = engine
        self._default_simulations = simulations
        self._c_puct = c_puct
        self._batch_size = batch_size
        self._active_handle: GameHandle | None = None

    @property
    def device(self) -> torch.device:
        return self._device

    @property
    def network(self) -> PolicyValueNet:
        return self._network

    def set_active_handle(self, handle: GameHandle) -> None:
        self._active_handle = handle

    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        if not legal_actions:
            raise IllegalActionError("MctsPolicy received an empty legal_actions sequence")
        if self._active_handle is None:
            raise RuntimeError(
                "MctsPolicy.set_active_handle must be called before select_action",
            )

        n_sims = simulations if simulations is not None else self._default_simulations

        wire_actions = tuple(action_to_wire(a) for a in legal_actions)
        root_blob = self._engine.snapshot(self._active_handle)

        root = Node()
        materialize_root(
            root,
            legal_actions=wire_actions,
            snapshot_blob=root_blob,
        )

        state_cache: dict[int, Mapping[str, Any]] = {id(root): observation.engine_view}
        eval_cache: dict[int, tuple[Sequence[float], float]] = {}

        expand_fn = self._make_expand_fn(state_cache)

        try:
            if self._batch_size <= 1:
                prior_fn = self._make_prior_fn(state_cache, eval_cache)
                value_fn = self._make_value_fn(state_cache, eval_cache)
                visits = run_simulations(
                    root,
                    n=n_sims,
                    prior_fn=prior_fn,
                    value_fn=value_fn,
                    expand_fn=expand_fn,
                    c_puct=self._c_puct,
                )
            else:
                batched_eval_fn = self._make_batched_eval_fn(state_cache, eval_cache)
                visits = run_simulations_batched(
                    root,
                    n=n_sims,
                    batch_size=self._batch_size,
                    batched_eval_fn=batched_eval_fn,
                    expand_fn=expand_fn,
                    c_puct=self._c_puct,
                )
        finally:
            self._release_tree_snapshots(root)

        chosen_index = _argmax_visits(visits) if visits else 0
        return legal_actions[chosen_index], MctsVisits(counts=dict(visits))

    def _release_tree_snapshots(self, root: Node) -> None:
        release = getattr(self._engine, "release_snapshot", None)
        if not callable(release):
            return
        stack: list[Node] = [root]
        seen: set[int] = set()
        while stack:
            node = stack.pop()
            node_id = id(node)
            if node_id in seen:
                continue
            seen.add(node_id)
            blob = node.snapshot_blob
            if blob:
                with contextlib.suppress(Exception):
                    release(blob)
                node.snapshot_blob = None
            for child in node.children:
                if child is not None:
                    stack.append(child)

    def _make_expand_fn(
        self,
        state_cache: dict[int, Mapping[str, Any]],
    ) -> ExpandFn:
        counter = itertools.count()
        engine = self._engine

        def expand(parent: Node, child_index: int, hint_blob: bytes | None) -> None:
            if child_index < 0 or child_index >= len(parent.children):
                raise IndexError(f"child_index {child_index} out of range")
            child = parent.children[child_index]
            handle = f"mcts-search-{next(counter)}"

            try:
                if hint_blob is not None:
                    view = engine.restore(hint_blob, new_handle=handle)
                    child.snapshot_blob = hint_blob
                else:
                    if parent.snapshot_blob is None:
                        raise RuntimeError(
                            "MctsPolicy expand_fn requires parent.snapshot_blob "
                            "when no hint_blob is provided",
                        )
                    if child_index >= len(parent.legal_actions):
                        raise IndexError(
                            f"child_index {child_index} out of range of parent.legal_actions",
                        )
                    engine.restore(parent.snapshot_blob, new_handle=handle)
                    action = parent.legal_actions[child_index]
                    view = engine.apply_action(handle, action)
                    child.snapshot_blob = engine.snapshot(handle)

                child.legal_actions = tuple(view.legal_actions)
                if view.terminal is not None:
                    child.is_terminal = True
                    child.terminal_value = self._terminal_value(view, view.terminal)
                child.materialized = True
                state_cache[id(child)] = view.state
            finally:
                self._discard_search_handle(handle)

        return expand

    def _make_prior_fn(
        self,
        state_cache: dict[int, Mapping[str, Any]],
        eval_cache: dict[int, tuple[Sequence[float], float]],
    ) -> PriorFnLike:
        def prior_fn(node: Node) -> Sequence[float]:
            return self._evaluate(node, state_cache, eval_cache)[0]

        return prior_fn

    def _make_value_fn(
        self,
        state_cache: dict[int, Mapping[str, Any]],
        eval_cache: dict[int, tuple[Sequence[float], float]],
    ) -> ValueFnLike:
        def value_fn(node: Node) -> float:
            return self._evaluate(node, state_cache, eval_cache)[1]

        return value_fn

    def _evaluate(
        self,
        node: Node,
        state_cache: dict[int, Mapping[str, Any]],
        eval_cache: dict[int, tuple[Sequence[float], float]],
    ) -> tuple[Sequence[float], float]:
        key = id(node)
        if key in eval_cache:
            return eval_cache[key]

        engine_view = state_cache.get(key)
        if engine_view is None:
            raise RuntimeError("MctsPolicy: node state missing from cache")

        observation = GameState(engine_view=dict(engine_view))
        domain_actions = tuple(action_from_wire(dict(la)) for la in node.legal_actions)

        if not domain_actions:
            eval_cache[key] = ((), 0.0)
            return eval_cache[key]

        encoded = encode(observation, self._network.schema)
        zone_indices, scalars = self._network.encode_observation(encoded, device=self._device)
        action_features = self._network.encode_actions(domain_actions, device=self._device)

        with torch.no_grad():
            logits, values = self._network(zone_indices, scalars, action_features)
            probs = torch.softmax(logits[0], dim=-1)

        priors = tuple(float(p) for p in probs.detach().cpu().tolist())
        value = float(values[0].detach().cpu().item())
        eval_cache[key] = (priors, value)
        return eval_cache[key]

    def _make_batched_eval_fn(
        self,
        state_cache: dict[int, Mapping[str, Any]],
        eval_cache: dict[int, tuple[Sequence[float], float]],
    ) -> Callable[[Sequence[Node]], Sequence[tuple[Sequence[float], float]]]:
        def batched_eval(nodes: Sequence[Node]) -> Sequence[tuple[Sequence[float], float]]:
            return self._evaluate_batched(nodes, state_cache, eval_cache)

        return batched_eval

    def _evaluate_batched(
        self,
        nodes: Sequence[Node],
        state_cache: dict[int, Mapping[str, Any]],
        eval_cache: dict[int, tuple[Sequence[float], float]],
    ) -> list[tuple[Sequence[float], float]]:
        results: list[tuple[Sequence[float], float] | None] = [None] * len(nodes)
        pending_indices: list[int] = []
        pending_zone: list[torch.Tensor] = []
        pending_scalar: list[torch.Tensor] = []
        pending_action_features: list[torch.Tensor] = []
        pending_action_counts: list[int] = []

        for i, node in enumerate(nodes):
            key = id(node)
            cached = eval_cache.get(key)
            if cached is not None:
                results[i] = cached
                continue
            engine_view = state_cache.get(key)
            if engine_view is None:
                raise RuntimeError("MctsPolicy: node state missing from cache")
            observation = GameState(engine_view=dict(engine_view))
            domain_actions = tuple(action_from_wire(dict(la)) for la in node.legal_actions)
            if not domain_actions:
                eval_cache[key] = ((), 0.0)
                results[i] = ((), 0.0)
                continue
            encoded = encode(observation, self._network.schema)
            zone_indices, scalars = self._network.encode_observation(
                encoded,
                device=self._device,
            )
            action_features = self._network.encode_actions(
                domain_actions,
                device=self._device,
            )
            pending_indices.append(i)
            pending_zone.append(zone_indices)
            pending_scalar.append(scalars)
            pending_action_features.append(action_features)
            pending_action_counts.append(action_features.shape[1])

        if pending_indices:
            zone_batch = torch.cat(pending_zone, dim=0)
            scalar_batch = torch.cat(pending_scalar, dim=0)
            max_actions = max(pending_action_counts)
            batch_size = len(pending_indices)
            feature_dim = pending_action_features[0].shape[2]
            action_batch = torch.zeros(
                (batch_size, max_actions, feature_dim),
                dtype=pending_action_features[0].dtype,
                device=self._device,
            )
            mask_batch = torch.zeros(
                (batch_size, max_actions),
                dtype=torch.bool,
                device=self._device,
            )
            for row, (af, count) in enumerate(
                zip(pending_action_features, pending_action_counts, strict=True),
            ):
                action_batch[row, :count, :] = af[0, :count, :]
                mask_batch[row, :count] = True

            with torch.no_grad():
                logits, values = self._network(
                    zone_batch,
                    scalar_batch,
                    action_batch,
                    action_mask=mask_batch,
                )

            probs = torch.softmax(logits, dim=-1).detach().cpu()
            values_cpu = values.detach().cpu()
            for row, (i, count) in enumerate(
                zip(pending_indices, pending_action_counts, strict=True),
            ):
                row_probs = probs[row, :count].tolist()
                priors = tuple(float(p) for p in row_probs)
                value = float(values_cpu[row].item())
                key = id(nodes[i])
                eval_cache[key] = (priors, value)
                results[i] = (priors, value)

        for i, r in enumerate(results):
            if r is None:
                raise RuntimeError(f"batched eval missed node index {i}")
        return list(results)  # type: ignore[arg-type]

    @staticmethod
    def _terminal_value(_view: StateView, terminal: Terminal) -> float:
        return 1.0 if terminal.winner else 0.0

    def _discard_search_handle(self, handle: str) -> None:
        discard = getattr(self._engine, "discard_search_handle", None)
        if callable(discard):
            discard(handle)
        else:
            self._engine.close(handle)


def _argmax_visits(visits: dict[int, int]) -> int:
    best_index = -1
    best_count = -1
    for index, count in visits.items():
        if count > best_count:
            best_count = count
            best_index = index
    return best_index


def _resolve_default_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")
