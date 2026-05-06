from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from helperbot.infrastructure.cli.train_cmd import (
    _build_train_config,
    _load_config,
    _parse_minimal_yaml,
    _resolve_data_collector,
    _resolve_deck_pool,
    _resolve_schema,
    run,
)


class TestParseMinimalYaml:
    def test_flat_keys_and_scalars(self) -> None:
        text = "n_games: 10\nlearning_rate: 0.001\nname: smoke\n"
        payload = _parse_minimal_yaml(text)
        assert payload == {"n_games": 10, "learning_rate": 0.001, "name": "smoke"}

    def test_nested_section(self) -> None:
        text = "network:\n  card_dim: 32\n  hidden_dim: 64\nseed: 7\n"
        payload = _parse_minimal_yaml(text)
        assert payload == {"network": {"card_dim": 32, "hidden_dim": 64}, "seed": 7}

    def test_list_values(self) -> None:
        text = "decks: [a, b, c]\n"
        payload = _parse_minimal_yaml(text)
        assert payload == {"decks": ["a", "b", "c"]}

    def test_quoted_string_preserved(self) -> None:
        text = 'name: "phase 5: smoke"\n'
        payload = _parse_minimal_yaml(text)
        assert payload == {"name": "phase 5: smoke"}

    def test_comments_stripped(self) -> None:
        text = "n_games: 10  # smoke run\n# top-level comment\nseed: 0\n"
        payload = _parse_minimal_yaml(text)
        assert payload == {"n_games": 10, "seed": 0}

    def test_missing_colon_rejected(self) -> None:
        with pytest.raises(ValueError, match="missing ':'"):
            _parse_minimal_yaml("garbage_line\n")

    def test_block_list_under_top_level_key(self) -> None:
        text = "decks:\n  - common-deck\n  - other-deck\n"
        payload = _parse_minimal_yaml(text)
        assert payload == {"decks": ["common-deck", "other-deck"]}

    def test_block_list_followed_by_other_top_level_key(self) -> None:
        text = (
            "decks:\n"
            "  - alpha\n"
            "  - beta\n"
            "encoding_cards:\n"
            "  - card-000\n"
            "  - card-001\n"
            "  - card-002\n"
            "runs_dir: runs\n"
        )
        payload = _parse_minimal_yaml(text)
        assert payload == {
            "decks": ["alpha", "beta"],
            "encoding_cards": ["card-000", "card-001", "card-002"],
            "runs_dir": "runs",
        }

    def test_block_list_after_nested_dict(self) -> None:
        text = "network:\n  card_dim: 24\n  hidden_dim: 64\ndecks:\n  - solo\n"
        payload = _parse_minimal_yaml(text)
        assert payload == {
            "network": {"card_dim": 24, "hidden_dim": 64},
            "decks": ["solo"],
        }

    def test_smoke_config_round_trip(self) -> None:
        text = (
            "n_self_play_games: 30\n"
            "train_steps: 80\n"
            "\n"
            "network:\n"
            "  card_dim: 24\n"
            "  hidden_dim: 64\n"
            "\n"
            "decks:\n"
            "  - common-deck\n"
            "\n"
            "encoding_cards:\n"
            "  - card-000\n"
            "  - card-001\n"
            "\n"
            "runs_dir: runs\n"
        )
        payload = _parse_minimal_yaml(text)
        assert payload["decks"] == ["common-deck"]
        assert payload["encoding_cards"] == ["card-000", "card-001"]
        assert payload["network"] == {"card_dim": 24, "hidden_dim": 64}
        assert payload["runs_dir"] == "runs"


class TestBuildTrainConfig:
    def test_defaults_applied_when_keys_missing(self) -> None:
        cfg = _build_train_config({})
        assert cfg.n_self_play_games == 100
        assert cfg.train_steps == 200
        assert cfg.network.card_dim == 64

    def test_overrides_applied(self) -> None:
        cfg = _build_train_config(
            {
                "n_self_play_games": 5,
                "train_steps": 7,
                "batch_size": 8,
                "learning_rate": 0.01,
                "value_loss_weight": 0.25,
                "network": {
                    "card_dim": 8,
                    "hidden_dim": 12,
                    "trunk_hidden": 16,
                    "trunk_layers": 1,
                    "max_zone_size": 4,
                    "action_encoder_hidden": 12,
                },
            }
        )
        assert cfg.n_self_play_games == 5
        assert cfg.network.card_dim == 8
        assert cfg.network.trunk_layers == 1

    def test_non_mapping_network_rejected(self) -> None:
        with pytest.raises(ValueError, match="network"):
            _build_train_config({"network": [1, 2, 3]})


class TestResolveDeckPool:
    def test_empty_decks_rejected(self) -> None:
        with pytest.raises(ValueError, match="decks"):
            _resolve_deck_pool({})
        with pytest.raises(ValueError, match="decks"):
            _resolve_deck_pool({"decks": []})

    def test_inline_card_arrays_used_as_decks(self) -> None:
        pool = _resolve_deck_pool({"decks": [["anger", "anger"], ["foggify"]]})
        assert pool == (("anger", "anger"), ("foggify",))

    def test_string_entry_resolved_as_deck_file_path(self, tmp_path: Path) -> None:
        deck_file = tmp_path / "tiny.json"
        deck_file.write_text('["anger", "foggify"]', encoding="utf-8")
        pool = _resolve_deck_pool(
            {"decks": [str(deck_file)]},
            config_dir=tmp_path,
        )
        assert pool == (("anger", "foggify"),)

    def test_string_entry_resolved_relative_to_config_dir(self, tmp_path: Path) -> None:
        deck_file = tmp_path / "tiny.json"
        deck_file.write_text('["anger"]', encoding="utf-8")
        pool = _resolve_deck_pool(
            {"decks": ["tiny.json"]},
            config_dir=tmp_path,
        )
        assert pool == (("anger",),)

    def test_missing_deck_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="deck file not found"):
            _resolve_deck_pool({"decks": ["nope.json"]}, config_dir=tmp_path)

    def test_non_string_non_list_entry_rejected(self) -> None:
        with pytest.raises(ValueError, match="must be a JSON array or string path"):
            _resolve_deck_pool({"decks": [42]})


class TestResolveSchema:
    def test_inline_encoding_cards_used(self) -> None:
        schema = _resolve_schema({"encoding_cards": ["a", "b", "c"]})
        assert schema.vocabulary_size == 3

    def test_no_encoding_information_rejected(self) -> None:
        with pytest.raises(ValueError, match="encoding"):
            _resolve_schema({})

    def test_schema_derived_from_deck_pool_when_encoding_cards_omitted(self) -> None:
        schema = _resolve_schema(
            {},
            deck_pool=(("anger", "foggify"), ("foggify", "ancient-bear")),
        )
        assert schema.vocabulary_size == 3
        assert "anger" in schema.card_vocabulary
        assert "ancient-bear" in schema.card_vocabulary

    def test_explicit_encoding_cards_takes_precedence_over_deck_pool(self) -> None:
        schema = _resolve_schema(
            {"encoding_cards": ["only-this"]},
            deck_pool=(("ignored",),),
        )
        assert schema.vocabulary_size == 1
        assert schema.card_vocabulary == ("only-this",)


class TestResolveDataCollector:
    def test_known_policy_resolved(self) -> None:
        policy = _resolve_data_collector("heuristic", seed=0)
        assert policy is not None

    def test_unknown_policy_rejected(self) -> None:
        with pytest.raises(ValueError, match="unknown"):
            _resolve_data_collector("nonexistent", seed=0)


class TestLoadConfig:
    def test_reads_yaml_file(self, tmp_path: Path) -> None:
        path = tmp_path / "cfg.yaml"
        path.write_text("seed: 7\n", encoding="utf-8")
        assert _load_config(path) == {"seed": 7}

    def test_reads_json_file(self, tmp_path: Path) -> None:
        path = tmp_path / "cfg.json"
        path.write_text('{"seed": 8}', encoding="utf-8")
        assert _load_config(path) == {"seed": 8}


class TestRunMissingConfig:
    def test_missing_config_returns_exit_code_two(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        nonexistent = tmp_path / "nope.yaml"
        exit_code = run(["--config", str(nonexistent), "--seed", "0"])
        assert exit_code == 2
        captured = capsys.readouterr()
        assert "config not found" in captured.err
