from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from helperbot.domain.encoding.schema import (
    DEFAULT_CARD_DIM,
    EncodingSchema,
    FeatureLayout,
    deterministic_vocabulary,
)

DEFAULT_PACKS_DIR = (
    Path(__file__).resolve().parents[3].parent / "keyteki" / "keyteki-json-data" / "packs"
)
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "data" / "state-encoder.json"
DEFAULT_FEATURE_KEYS: tuple[str, ...] = (
    "active_player",
    "current_phase",
    "round",
    "amber",
    "chains",
    "keys",
    "hand_size",
    "deck_size",
    "discard_size",
    "archives_size",
    "in_play_count",
)


def collect_card_ids(packs_dir: Path) -> list[str]:
    if not packs_dir.is_dir():
        raise SystemExit(f"packs dir not found: {packs_dir}")

    card_ids: list[str] = []
    for pack_path in sorted(packs_dir.glob("*.json")):
        with pack_path.open(encoding="utf-8") as fh:
            pack = json.load(fh)
        for card in pack.get("cards", ()):
            card_id = card.get("id")
            if isinstance(card_id, str) and card_id:
                card_ids.append(card_id)
    if not card_ids:
        raise SystemExit(f"no card ids loaded from {packs_dir}")
    return card_ids


def build_schema(packs_dir: Path, *, card_dim: int) -> EncodingSchema:
    raw_ids = collect_card_ids(packs_dir)
    vocabulary = deterministic_vocabulary(raw_ids)
    return EncodingSchema(
        card_vocabulary=vocabulary,
        card_dim=card_dim,
        feature_layout=FeatureLayout(keys=DEFAULT_FEATURE_KEYS),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="helperbot.scripts.build_state_encoder",
        description="Build the deterministic encoding schema JSON from keyteki packs.",
    )
    parser.add_argument(
        "--packs-dir",
        type=Path,
        default=DEFAULT_PACKS_DIR,
        help=f"keyteki packs directory (default: {DEFAULT_PACKS_DIR})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"output JSON path (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--card-dim",
        type=int,
        default=DEFAULT_CARD_DIM,
        help=f"embedding dimension per card (default: {DEFAULT_CARD_DIM})",
    )
    args = parser.parse_args(argv)

    schema = build_schema(args.packs_dir, card_dim=args.card_dim)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(schema.to_json_string(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
