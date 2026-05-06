from __future__ import annotations

from typing import TYPE_CHECKING

from helperbot.domain.errors import IllegalActionError

from ._heuristic_rules import score_action

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.policy import MctsVisits
    from helperbot.domain.state import GameState


class HeuristicPolicy:
    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        del simulations
        if not legal_actions:
            raise IllegalActionError("HeuristicPolicy received an empty legal_actions sequence")

        active_house = self._infer_active_house(observation, legal_actions)
        engine_view = observation.engine_view

        best_index = 0
        best_score = score_action(
            legal_actions[0],
            active_house=active_house,
            observation=engine_view,
        )
        for index in range(1, len(legal_actions)):
            score = score_action(
                legal_actions[index],
                active_house=active_house,
                observation=engine_view,
            )
            if score > best_score:
                best_index = index
                best_score = score

        return legal_actions[best_index], None

    @staticmethod
    def _infer_active_house(observation: GameState, legal_actions: Sequence[Action]) -> str | None:
        view = observation.engine_view
        active_player = view.get("activePlayer")
        if isinstance(active_player, str):
            for player in view.get("players", ()) or ():
                if isinstance(player, dict) and player.get("name") == active_player:
                    raw = player.get("activeHouse")
                    if isinstance(raw, str) and raw:
                        return raw
        for action in legal_actions:
            house = action.payload.get("house")
            if isinstance(house, str) and house:
                return house
        return None
