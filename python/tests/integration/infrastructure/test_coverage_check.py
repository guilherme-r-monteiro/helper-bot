from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from helperbot.domain.encoding.schema import EncodingSchema
from helperbot.infrastructure.cli.coverage_check import (
    collect_pack_card_ids,
    find_uncovered_cards,
    run,
)
from helperbot.scripts.build_state_encoder import build_schema

from .conftest import REPO_ROOT

if TYPE_CHECKING:
    from pathlib import Path

PACKS_DIR = REPO_ROOT / "keyteki" / "keyteki-json-data" / "packs"


@pytest.fixture(scope="module")
def fresh_schema_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not PACKS_DIR.is_dir():
        pytest.skip(f"keyteki packs dir not found at {PACKS_DIR}")
    schema = build_schema(PACKS_DIR, card_dim=64)
    out = tmp_path_factory.mktemp("schema") / "state-encoder.json"
    out.write_text(schema.to_json_string(), encoding="utf-8")
    return out


@pytest.mark.integration
def test_green_path_freshly_built_schema_covers_every_card(
    fresh_schema_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = run(
        ["--schema-path", str(fresh_schema_path), "--packs-dir", str(PACKS_DIR)],
    )
    captured = capsys.readouterr()
    assert exit_code == 0, captured.out
    assert "OK" in captured.out


@pytest.mark.integration
def test_red_path_missing_card_is_named_and_exits_nonzero(
    fresh_schema_path: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    schema = EncodingSchema.from_json_string(fresh_schema_path.read_text(encoding="utf-8"))
    dropped_card = schema.card_vocabulary[0]
    pruned = EncodingSchema(
        card_vocabulary=tuple(c for c in schema.card_vocabulary if c != dropped_card),
        card_dim=schema.card_dim,
        feature_layout=schema.feature_layout,
    )
    pruned_path = tmp_path / "pruned-encoder.json"
    pruned_path.write_text(pruned.to_json_string(), encoding="utf-8")

    exit_code = run(
        ["--schema-path", str(pruned_path), "--packs-dir", str(PACKS_DIR)],
    )
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "FAIL" in captured.out
    assert dropped_card in captured.out


@pytest.mark.integration
def test_find_uncovered_cards_returns_sorted_unique_list(
    fresh_schema_path: Path,
    tmp_path: Path,
) -> None:
    schema = EncodingSchema.from_json_string(fresh_schema_path.read_text(encoding="utf-8"))
    drop_a, drop_b = schema.card_vocabulary[0], schema.card_vocabulary[5]
    pruned = EncodingSchema(
        card_vocabulary=tuple(c for c in schema.card_vocabulary if c not in {drop_a, drop_b}),
        card_dim=schema.card_dim,
        feature_layout=schema.feature_layout,
    )
    pruned_path = tmp_path / "pruned.json"
    pruned_path.write_text(pruned.to_json_string(), encoding="utf-8")

    uncovered = find_uncovered_cards(schema_path=pruned_path, packs_dir=PACKS_DIR)
    assert set(uncovered) == {drop_a, drop_b}
    assert uncovered == sorted(uncovered)


@pytest.mark.integration
def test_packs_dir_must_exist(tmp_path: Path, fresh_schema_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="packs dir not found"):
        find_uncovered_cards(
            schema_path=fresh_schema_path,
            packs_dir=tmp_path / "does-not-exist",
        )


def test_collect_pack_card_ids_skips_malformed_entries(tmp_path: Path) -> None:
    pack = {
        "name": "Synthetic",
        "cards": [
            {"id": "valid-card"},
            {"id": ""},
            {"id": None},
            {"name": "missing-id-field"},
            {"id": 42},
            {"id": "another-valid-card"},
        ],
    }
    (tmp_path / "synth.json").write_text(json.dumps(pack), encoding="utf-8")

    assert collect_pack_card_ids(tmp_path) == ["valid-card", "another-valid-card"]
