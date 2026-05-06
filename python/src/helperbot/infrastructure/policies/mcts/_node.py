from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any


@dataclass
class Node:
    prior: float = 0.0
    visit_count: int = 0
    total_value: float = 0.0
    materialized: bool = False
    expanded: bool = False
    is_terminal: bool = False
    terminal_value: float | None = None
    legal_actions: tuple[Mapping[str, Any], ...] = ()
    snapshot_blob: bytes | None = None
    children: tuple[Node, ...] = field(default_factory=tuple)

    @property
    def q_value(self) -> float:
        if self.visit_count == 0:
            return 0.0
        return self.total_value / self.visit_count


def materialize_root(
    node: Node,
    *,
    legal_actions: tuple[Mapping[str, Any], ...],
    snapshot_blob: bytes | None,
    is_terminal: bool = False,
    terminal_value: float | None = None,
) -> None:
    node.legal_actions = legal_actions
    node.snapshot_blob = snapshot_blob
    node.is_terminal = is_terminal
    node.terminal_value = terminal_value
    node.materialized = True
