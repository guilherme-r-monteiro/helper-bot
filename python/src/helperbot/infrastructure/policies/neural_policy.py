from __future__ import annotations

from typing import TYPE_CHECKING

import torch

from helperbot.domain.encoding.encoder import encode
from helperbot.domain.errors import IllegalActionError

from ._network import PolicyValueNet

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.policy import MctsVisits
    from helperbot.domain.state import GameState


class NeuralPolicy:
    def __init__(
        self,
        network: PolicyValueNet,
        *,
        device: torch.device | str | None = None,
    ) -> None:
        if not isinstance(network, PolicyValueNet):
            raise TypeError("network must be a PolicyValueNet")
        target_device = torch.device(device) if device is not None else _resolve_default_device()
        self._network = network.to(target_device)
        self._network.eval()
        self._device = target_device

    @property
    def device(self) -> torch.device:
        return self._device

    @property
    def network(self) -> PolicyValueNet:
        return self._network

    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        del simulations
        if not legal_actions:
            raise IllegalActionError("NeuralPolicy received an empty legal_actions sequence")

        encoded = encode(observation, self._network.schema)
        zone_indices, scalars = self._network.encode_observation(encoded, device=self._device)
        action_features = self._network.encode_actions(legal_actions, device=self._device)

        with torch.no_grad():
            logits, _ = self._network(zone_indices, scalars, action_features)

        chosen_index = int(torch.argmax(logits[0]).item())
        return legal_actions[chosen_index], None


def _resolve_default_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")
