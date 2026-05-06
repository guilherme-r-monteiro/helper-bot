from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import (
    EncodingSchema,
    FeatureLayout,
    deterministic_vocabulary,
)
from helperbot.scripts import build_state_encoder

if TYPE_CHECKING:
    from pathlib import Path


class TestFeatureLayout:
    def test_round_trip(self) -> None:
        layout = FeatureLayout(keys=("a", "b", "c"))
        recovered = FeatureLayout.from_json(layout.to_json())
        assert recovered == layout

    def test_keys_normalized_to_tuple(self) -> None:
        layout = FeatureLayout(keys=["a", "b"])  # type: ignore[arg-type]
        assert layout.keys == ("a", "b")

    def test_duplicate_keys_rejected(self) -> None:
        with pytest.raises(ValueError, match="duplicate"):
            FeatureLayout(keys=("a", "a"))

    def test_non_string_key_rejected(self) -> None:
        with pytest.raises(TypeError, match="strings"):
            FeatureLayout(keys=("a", 1))  # type: ignore[arg-type]

    def test_from_json_missing_keys_rejected(self) -> None:
        with pytest.raises(ValueError, match="missing 'keys'"):
            FeatureLayout.from_json({})


class TestEncodingSchema:
    def test_construct_minimum(self) -> None:
        schema = EncodingSchema(card_vocabulary=(CardId("anger"),))
        assert schema.vocabulary_size == 1
        assert schema.card_dim == 64

    def test_index_of_known_card(self) -> None:
        schema = EncodingSchema(card_vocabulary=(CardId("anger"), CardId("foggify")))
        assert schema.index_of("anger") == 0
        assert schema.index_of("foggify") == 1

    def test_index_of_unknown_card_raises_keyerror(self) -> None:
        schema = EncodingSchema(card_vocabulary=(CardId("anger"),))
        with pytest.raises(KeyError):
            schema.index_of("not-a-card")

    def test_duplicate_vocabulary_rejected(self) -> None:
        with pytest.raises(ValueError, match="duplicate"):
            EncodingSchema(card_vocabulary=(CardId("anger"), CardId("anger")))

    def test_card_dim_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="card_dim"):
            EncodingSchema(card_vocabulary=(CardId("anger"),), card_dim=0)

    def test_unsupported_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="schema version"):
            EncodingSchema(card_vocabulary=(CardId("anger"),), version=99)

    def test_invalid_feature_layout_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="FeatureLayout"):
            EncodingSchema(
                card_vocabulary=(CardId("anger"),),
                feature_layout={"keys": []},  # type: ignore[arg-type]
            )

    def test_non_string_card_id_rejected(self) -> None:
        with pytest.raises(TypeError, match="CardIds"):
            EncodingSchema(card_vocabulary=[CardId("anger"), 1])  # type: ignore[arg-type]

    def test_to_json_round_trip(self) -> None:
        schema = EncodingSchema(
            card_vocabulary=(CardId("anger"), CardId("foggify")),
            card_dim=128,
            feature_layout=FeatureLayout(keys=("amber", "chains")),
        )
        recovered = EncodingSchema.from_json(schema.to_json())
        assert recovered == schema

    def test_to_json_string_round_trip_is_fixed_point(self) -> None:
        schema = EncodingSchema(
            card_vocabulary=(CardId("anger"), CardId("foggify")),
            feature_layout=FeatureLayout(keys=("amber",)),
        )
        first = schema.to_json_string()
        second = EncodingSchema.from_json_string(first).to_json_string()
        assert first == second

    def test_from_json_missing_field_rejected(self) -> None:
        with pytest.raises(ValueError, match="missing"):
            EncodingSchema.from_json({"version": 1, "card_dim": 64})


class TestDeterministicVocabulary:
    def test_sorted_and_deduplicated(self) -> None:
        result = deterministic_vocabulary(["foggify", "anger", "anger", "ancient-bear"])
        assert result == (CardId("ancient-bear"), CardId("anger"), CardId("foggify"))

    def test_empty_input_returns_empty_tuple(self) -> None:
        assert deterministic_vocabulary([]) == ()

    def test_repeatable(self) -> None:
        a = deterministic_vocabulary(["b", "a", "c"])
        b = deterministic_vocabulary(["b", "a", "c"])
        assert a == b


class TestBuildScriptDeterminism:
    def test_two_runs_produce_byte_identical_output(self, tmp_path: Path) -> None:
        out_a = tmp_path / "schema-a.json"
        out_b = tmp_path / "schema-b.json"
        build_state_encoder.main(["--out", str(out_a)])
        build_state_encoder.main(["--out", str(out_b)])
        assert out_a.read_bytes() == out_b.read_bytes()

    def test_output_is_parseable_and_covers_known_cards(self, tmp_path: Path) -> None:
        out = tmp_path / "schema.json"
        build_state_encoder.main(["--out", str(out)])
        payload = json.loads(out.read_text(encoding="utf-8"))
        schema = EncodingSchema.from_json(payload)
        assert schema.vocabulary_size > 0
        assert "anger" in schema.card_vocabulary
        assert "foggify" in schema.card_vocabulary
