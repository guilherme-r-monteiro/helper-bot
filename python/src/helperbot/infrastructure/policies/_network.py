from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import torch
from torch import nn

from helperbot.domain.action import ActionKind

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.encoding.observation import Observation
    from helperbot.domain.encoding.schema import EncodingSchema


_ZONE_FIELDS: tuple[str, ...] = (
    "hand_card_indices",
    "deck_card_indices",
    "discard_card_indices",
    "archives_card_indices",
    "in_play_card_indices",
)

_PER_PLAYER_SCALAR_KEYS: tuple[str, ...] = (
    "amber",
    "chains",
    "keys",
    "handSize",
    "deckSize",
    "discardSize",
    "archivesSize",
    "inPlayCount",
)

_GLOBAL_SCALAR_KEYS: tuple[str, ...] = (
    "round",
    "finished",
)

NUM_ZONES_PER_PLAYER = len(_ZONE_FIELDS)
NUM_PLAYERS = 2
TOTAL_ZONES = NUM_ZONES_PER_PLAYER * NUM_PLAYERS
NUM_PER_PLAYER_SCALARS = len(_PER_PLAYER_SCALAR_KEYS)
NUM_GLOBAL_SCALARS = len(_GLOBAL_SCALAR_KEYS)
SCALAR_DIM = NUM_PER_PLAYER_SCALARS * NUM_PLAYERS + NUM_GLOBAL_SCALARS + 1

ACTION_KIND_CLICK_CARD = 0
ACTION_KIND_MENU_BUTTON = 1
ACTION_FEATURE_DIM = 6

_EXPECTED_ZONE_DIM = 3
_EXPECTED_SCALAR_DIM = 2
_EXPECTED_ACTION_DIM = 3


@dataclass(frozen=True)
class NetworkConfig:
    card_dim: int = 64
    hidden_dim: int = 128
    trunk_hidden: int = 256
    trunk_layers: int = 2
    max_zone_size: int = 16
    action_encoder_hidden: int = 128

    def __post_init__(self) -> None:
        for name, value in (
            ("card_dim", self.card_dim),
            ("hidden_dim", self.hidden_dim),
            ("trunk_hidden", self.trunk_hidden),
            ("trunk_layers", self.trunk_layers),
            ("max_zone_size", self.max_zone_size),
            ("action_encoder_hidden", self.action_encoder_hidden),
        ):
            if not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive int, got {value!r}")


class PolicyValueNet(nn.Module):
    def __init__(self, schema: EncodingSchema, config: NetworkConfig | None = None) -> None:
        super().__init__()
        self._schema = schema
        self._config = config or NetworkConfig(card_dim=schema.card_dim)
        self._pad_index = schema.vocabulary_size

        self.card_embedding = nn.Embedding(
            num_embeddings=schema.vocabulary_size + 1,
            embedding_dim=self._config.card_dim,
        )
        self.zone_proj = nn.Linear(
            self._config.card_dim * TOTAL_ZONES,
            self._config.hidden_dim,
        )
        self.scalar_proj = nn.Linear(SCALAR_DIM, self._config.hidden_dim)

        trunk: list[nn.Module] = [
            nn.Linear(self._config.hidden_dim * 2, self._config.trunk_hidden),
            nn.ReLU(),
        ]
        for _ in range(self._config.trunk_layers - 1):
            trunk.append(nn.Linear(self._config.trunk_hidden, self._config.trunk_hidden))
            trunk.append(nn.ReLU())
        trunk.append(nn.Linear(self._config.trunk_hidden, self._config.hidden_dim))
        trunk.append(nn.ReLU())
        self.trunk = nn.Sequential(*trunk)

        self.policy_query = nn.Linear(self._config.hidden_dim, self._config.hidden_dim)
        self.action_encoder = nn.Sequential(
            nn.Linear(ACTION_FEATURE_DIM, self._config.action_encoder_hidden),
            nn.ReLU(),
            nn.Linear(self._config.action_encoder_hidden, self._config.hidden_dim),
        )
        self.value_head = nn.Linear(self._config.hidden_dim, 1)

    @property
    def schema(self) -> EncodingSchema:
        return self._schema

    @property
    def config(self) -> NetworkConfig:
        return self._config

    @property
    def pad_index(self) -> int:
        return self._pad_index

    def forward(
        self,
        zone_indices: torch.Tensor,
        scalars: torch.Tensor,
        action_features: torch.Tensor,
        action_mask: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        if zone_indices.dim() != _EXPECTED_ZONE_DIM or zone_indices.shape[1] != TOTAL_ZONES:
            raise ValueError(
                f"zone_indices must have shape (B, {TOTAL_ZONES}, T); "
                f"got {tuple(zone_indices.shape)}"
            )
        if scalars.dim() != _EXPECTED_SCALAR_DIM or scalars.shape[1] != SCALAR_DIM:
            raise ValueError(
                f"scalars must have shape (B, {SCALAR_DIM}); got {tuple(scalars.shape)}"
            )
        if (
            action_features.dim() != _EXPECTED_ACTION_DIM
            or action_features.shape[2] != ACTION_FEATURE_DIM
        ):
            raise ValueError(
                f"action_features must have shape (B, N, {ACTION_FEATURE_DIM}); "
                f"got {tuple(action_features.shape)}"
            )

        embedded = self.card_embedding(zone_indices)
        non_pad = (zone_indices != self._pad_index).to(embedded.dtype).unsqueeze(-1)
        masked = embedded * non_pad
        zone_sum = masked.sum(dim=2)
        zone_count = non_pad.sum(dim=2).clamp(min=1.0)
        zone_mean = zone_sum / zone_count
        zone_repr = self.zone_proj(zone_mean.flatten(start_dim=1))

        scalar_repr = self.scalar_proj(scalars)
        trunk_in = torch.cat([zone_repr, scalar_repr], dim=-1)
        state_repr = self.trunk(trunk_in)

        query = self.policy_query(state_repr)
        keys = self.action_encoder(action_features)
        logits = torch.einsum("bd,bnd->bn", query, keys)
        if action_mask is not None:
            if action_mask.shape != logits.shape:
                raise ValueError(
                    f"action_mask shape {tuple(action_mask.shape)} does not match logits "
                    f"shape {tuple(logits.shape)}"
                )
            logits = logits.masked_fill(~action_mask.bool(), float("-inf"))

        value = torch.tanh(self.value_head(state_repr)).squeeze(-1)
        return logits, value

    def encode_observation(
        self, observation: Observation, *, device: torch.device | str | None = None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        max_zone = self._config.max_zone_size
        zone_tensor = torch.full((1, TOTAL_ZONES, max_zone), self._pad_index, dtype=torch.long)
        for player_idx in range(NUM_PLAYERS):
            player = (
                observation.players[player_idx] if player_idx < len(observation.players) else None
            )
            for zone_idx, field_name in enumerate(_ZONE_FIELDS):
                slot = player_idx * NUM_ZONES_PER_PLAYER + zone_idx
                if player is None:
                    continue
                indices = getattr(player, field_name)
                truncated = indices[:max_zone]
                if not truncated:
                    continue
                idx_tensor = torch.tensor(truncated, dtype=torch.long)
                zone_tensor[0, slot, : idx_tensor.shape[0]] = idx_tensor

        scalar_values: list[float] = []
        for player_idx in range(NUM_PLAYERS):
            player = (
                observation.players[player_idx] if player_idx < len(observation.players) else None
            )
            features = player.scalar_features if player is not None else {}
            for key in _PER_PLAYER_SCALAR_KEYS:
                scalar_values.append(float(features.get(key, 0.0)))
        for key in _GLOBAL_SCALAR_KEYS:
            scalar_values.append(float(observation.global_features.get(key, 0.0)))

        active_index = -1.0
        if observation.active_player is not None:
            for idx, player in enumerate(observation.players):
                if player.name == observation.active_player:
                    active_index = float(idx)
                    break
        scalar_values.append(active_index)

        scalar_tensor = torch.tensor(scalar_values, dtype=torch.float32).unsqueeze(0)

        if device is not None:
            zone_tensor = zone_tensor.to(device)
            scalar_tensor = scalar_tensor.to(device)
        return zone_tensor, scalar_tensor

    def encode_actions(
        self,
        actions: Sequence[Action],
        *,
        device: torch.device | str | None = None,
    ) -> torch.Tensor:
        if not actions:
            tensor = torch.zeros((1, 0, ACTION_FEATURE_DIM), dtype=torch.float32)
            return tensor.to(device) if device is not None else tensor

        rows: list[list[float]] = []
        for action in actions:
            rows.append(self._action_features(action))
        tensor = torch.tensor(rows, dtype=torch.float32).unsqueeze(0)
        return tensor.to(device) if device is not None else tensor

    def _action_features(self, action: Action) -> list[float]:
        kind_idx = (
            ACTION_KIND_CLICK_CARD
            if action.kind == ActionKind.CARD_CLICKED
            else ACTION_KIND_MENU_BUTTON
        )
        payload = action.payload
        card_id = payload.get("cardId") or payload.get("card_id") or payload.get("id")
        card_index = float(self._pad_index)
        if isinstance(card_id, str):
            try:
                card_index = float(self._schema.index_of(card_id))
            except KeyError:
                card_index = float(self._pad_index)

        text_value = payload.get("text") or payload.get("button") or ""
        text_hash = float(_stable_hash(str(text_value)) % 4096) / 4096.0
        playable = float(bool(payload.get("playable", True)))
        location_keys = ("location", "zone", "controller")
        location_hash = 0.0
        for key in location_keys:
            value = payload.get(key)
            if isinstance(value, str) and value:
                location_hash = float(_stable_hash(value) % 256) / 256.0
                break

        return [
            float(kind_idx),
            card_index / max(1.0, float(self._pad_index)),
            text_hash,
            playable,
            location_hash,
            float(len(payload)),
        ]


def _stable_hash(value: str) -> int:
    h = 1469598103934665603
    for ch in value.encode("utf-8"):
        h ^= ch
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def count_parameters(module: nn.Module) -> int:
    return sum(p.numel() for p in module.parameters())
