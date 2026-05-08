from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
import torch

from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.policies._network import (
    ACTION_FEATURE_DIM,
    SCALAR_DIM,
    TOTAL_ZONES,
    NetworkConfig,
    PolicyValueNet,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
WARM_START_DIR = REPO_ROOT / "python" / "runs" / "warm-start"
MANIFEST_PATH = WARM_START_DIR / "manifest.json"


@pytest.fixture(scope="module")
def manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.exists():
        pytest.skip(f"warm-start manifest not present at {MANIFEST_PATH}")
    payload = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return cast("dict[str, Any]", payload)


def test_manifest_has_required_fields(manifest: dict[str, Any]) -> None:
    required = {
        "run_id",
        "config_path",
        "config_hash",
        "git_commit",
        "seed",
        "network_config",
        "checkpoint_relative_path",
        "date_iso",
    }
    missing = required - set(manifest.keys())
    assert not missing, f"manifest missing required fields: {missing}"


def test_manifest_checkpoint_path_resolves(manifest: dict[str, Any]) -> None:
    rel = manifest["checkpoint_relative_path"]
    assert isinstance(rel, str)
    checkpoint_path = WARM_START_DIR / rel
    assert checkpoint_path.exists(), f"checkpoint not found at {checkpoint_path}"


def test_manifest_eval_meets_strength_bar(manifest: dict[str, Any]) -> None:
    games = manifest.get("games")
    wins_a = manifest.get("wins_a")
    if games is None or wins_a is None:
        pytest.skip("manifest does not include eval results (run with --skip-eval=False)")
    assert isinstance(games, int)
    assert isinstance(wins_a, int)
    assert wins_a >= int(0.6 * games), (
        f"warm-start checkpoint won {wins_a}/{games}; required >= {int(0.6 * games)} (60%)"
    )


def test_loaded_checkpoint_produces_finite_forward_pass(manifest: dict[str, Any]) -> None:
    rel = manifest["checkpoint_relative_path"]
    assert isinstance(rel, str)
    checkpoint_path = (WARM_START_DIR / rel).resolve()
    if not checkpoint_path.exists():
        pytest.skip(f"checkpoint missing at {checkpoint_path}")

    network_payload = manifest["network_config"]
    assert isinstance(network_payload, dict)
    network = _build_network_from_manifest(manifest, network_payload)
    state = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    if isinstance(state, dict) and "model_state_dict" in state:
        network.load_state_dict(state["model_state_dict"])
    elif isinstance(state, dict) and "state_dict" in state:
        network.load_state_dict(state["state_dict"])
    elif isinstance(state, dict):
        network.load_state_dict(state)
    else:
        pytest.fail(f"unexpected checkpoint payload type: {type(state).__name__}")

    network.eval()
    n_actions = 4
    max_zone_size = int(network_payload.get("max_zone_size", 16))
    zone_indices = torch.zeros(
        (1, TOTAL_ZONES, max_zone_size),
        dtype=torch.long,
    )
    scalars = torch.zeros((1, SCALAR_DIM), dtype=torch.float32)
    action_features = torch.zeros((1, n_actions, ACTION_FEATURE_DIM), dtype=torch.float32)

    with torch.no_grad():
        logits, values = network(zone_indices, scalars, action_features)

    assert logits.shape == (1, n_actions)
    assert values.shape == (1,)
    assert torch.isfinite(logits).all().item()
    assert torch.isfinite(values).all().item()


def _build_network_from_manifest(
    manifest: dict[str, Any],
    network_payload: dict[str, Any],
) -> PolicyValueNet:
    config_path = manifest["config_path"]
    assert isinstance(config_path, str)
    full_config_path = REPO_ROOT / "python" / config_path
    config_text = full_config_path.read_text(encoding="utf-8")

    decks: list[list[str]] = []
    in_decks_block = False
    indent_unit: int | None = None
    for raw_line in config_text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if line.startswith("decks:"):
            in_decks_block = True
            continue
        if in_decks_block:
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if indent_unit is None and stripped.startswith("- "):
                indent_unit = indent
            if indent_unit is None or indent < indent_unit:
                in_decks_block = False
                continue
            if stripped.startswith("- "):
                deck_path_str = stripped[2:].strip().strip("\"'")
                deck_path = REPO_ROOT / deck_path_str
                if deck_path.exists():
                    decks.append(
                        [str(c) for c in json.loads(deck_path.read_text(encoding="utf-8"))]
                    )

    if not decks:
        pytest.skip(
            "could not derive deck pool from warm-start config; cannot build encoding schema"
        )

    vocab = sorted({card for deck in decks for card in deck})
    card_dim = int(network_payload.get("card_dim", 64))
    schema = EncodingSchema(
        card_vocabulary=tuple(CardId(c) for c in vocab),
        card_dim=card_dim,
        feature_layout=FeatureLayout(keys=()),
    )
    return PolicyValueNet(
        schema,
        NetworkConfig(
            card_dim=card_dim,
            hidden_dim=int(network_payload.get("hidden_dim", 128)),
            trunk_hidden=int(network_payload.get("trunk_hidden", 256)),
            trunk_layers=int(network_payload.get("trunk_layers", 2)),
            max_zone_size=int(network_payload.get("max_zone_size", 16)),
            action_encoder_hidden=int(network_payload.get("action_encoder_hidden", 128)),
        ),
    )
