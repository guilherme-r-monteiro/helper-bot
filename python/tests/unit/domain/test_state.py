from __future__ import annotations

import dataclasses

import pytest

from helperbot.domain.state import GameState


class TestGameState:
    def test_default_construction(self) -> None:
        state = GameState()
        assert dict(state.engine_view) == {}
        assert isinstance(state.content_hash, str)
        assert len(state.content_hash) == 64

    def test_engine_view_is_immutable_view(self) -> None:
        state = GameState(engine_view={"phase": "main"})
        with pytest.raises(TypeError):
            state.engine_view["phase"] = "setup"  # type: ignore[index]

    def test_state_is_frozen(self) -> None:
        state = GameState(engine_view={"phase": "main"})
        with pytest.raises(dataclasses.FrozenInstanceError):
            state.content_hash = "tampered"  # type: ignore[misc]

    def test_content_hash_is_deterministic_for_equivalent_views(self) -> None:
        a = GameState(engine_view={"phase": "main", "round": 1})
        b = GameState(engine_view={"round": 1, "phase": "main"})
        assert a.content_hash == b.content_hash

    def test_content_hash_distinguishes_different_views(self) -> None:
        a = GameState(engine_view={"phase": "main"})
        b = GameState(engine_view={"phase": "setup"})
        assert a.content_hash != b.content_hash

    def test_explicit_content_hash_is_preserved(self) -> None:
        state = GameState(engine_view={"x": 1}, content_hash="precomputed")
        assert state.content_hash == "precomputed"

    def test_invalid_engine_view_rejected(self) -> None:
        with pytest.raises(TypeError, match="engine_view"):
            GameState(engine_view="not-a-mapping")  # type: ignore[arg-type]

    def test_hash_handles_non_jsonable_values(self) -> None:
        class Opaque:
            def __repr__(self) -> str:
                return "<opaque>"

        state = GameState(engine_view={"thing": Opaque()})
        assert isinstance(state.content_hash, str)
