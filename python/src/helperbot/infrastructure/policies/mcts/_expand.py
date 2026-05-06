from __future__ import annotations

import itertools
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from helperbot.application.ports.game_engine import (
    GameHandle,
    StateView,
    Terminal,
)

from ._node import Node

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

STRATEGY = "tree-reuse-with-cached-snapshots"

type ExpandFn = Callable[[Node, int, bytes | None], None]
type TerminalValueFn = Callable[[Terminal], float]


@runtime_checkable
class IExpandEngine(Protocol):
    def restore(
        self,
        blob: bytes,
        *,
        new_handle: GameHandle | None = None,
    ) -> StateView: ...

    def apply_action(
        self,
        handle: GameHandle,
        action: Mapping[str, Any],
    ) -> StateView: ...

    def snapshot(self, handle: GameHandle) -> bytes: ...

    def close(self, handle: GameHandle) -> None: ...


def default_terminal_value(terminal: Terminal) -> float:
    return 1.0 if terminal.winner else 0.0


def make_replay_expand_fn(
    engine: IExpandEngine,
    *,
    handle_prefix: str = "mcts-search",
    terminal_value_fn: TerminalValueFn = default_terminal_value,
) -> ExpandFn:
    counter = itertools.count()

    def expand(parent: Node, child_index: int, hint_blob: bytes | None) -> None:
        if child_index < 0 or child_index >= len(parent.children):
            raise IndexError(f"child_index {child_index} out of range")
        child = parent.children[child_index]
        handle = f"{handle_prefix}-{next(counter)}"

        if hint_blob is not None:
            view = engine.restore(hint_blob, new_handle=handle)
            child.snapshot_blob = hint_blob
        else:
            if parent.snapshot_blob is None:
                raise RuntimeError(
                    "replay expand_fn requires parent.snapshot_blob when no hint_blob is provided",
                )
            if child_index >= len(parent.legal_actions):
                raise IndexError(
                    f"child_index {child_index} out of range of parent.legal_actions",
                )
            engine.restore(parent.snapshot_blob, new_handle=handle)
            action = parent.legal_actions[child_index]
            view = engine.apply_action(handle, action)
            child.snapshot_blob = engine.snapshot(handle)

        _materialize_child_from_view(child, view, terminal_value_fn)
        engine.close(handle)

    return expand


def _materialize_child_from_view(
    child: Node,
    view: StateView,
    terminal_value_fn: TerminalValueFn,
) -> None:
    child.legal_actions = tuple(view.legal_actions)
    if view.terminal is not None:
        child.is_terminal = True
        child.terminal_value = terminal_value_fn(view.terminal)
    child.materialized = True
