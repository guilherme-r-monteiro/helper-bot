from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema


def collect_pack_card_ids(packs_dir: Path) -> list[str]:
    if not packs_dir.is_dir():
        raise FileNotFoundError(f"packs dir not found: {packs_dir}")
    card_ids: list[str] = []
    for pack_path in sorted(packs_dir.glob("*.json")):
        with pack_path.open(encoding="utf-8") as fh:
            pack = json.load(fh)
        for card in pack.get("cards", ()):
            card_id = card.get("id")
            if isinstance(card_id, str) and card_id:
                card_ids.append(card_id)
    return card_ids


def find_uncovered_cards(*, schema_path: Path, packs_dir: Path) -> list[CardId]:
    schema = EncodingSchema.from_json_string(schema_path.read_text(encoding="utf-8"))
    covered = set(schema.card_vocabulary)
    uncovered: list[CardId] = []
    seen: set[str] = set()
    for raw in collect_pack_card_ids(packs_dir):
        if raw in seen:
            continue
        seen.add(raw)
        if CardId(raw) not in covered:
            uncovered.append(CardId(raw))
    uncovered.sort()
    return uncovered


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="helperbot coverage-check",
        description=(
            "Verify that every card id in the keyteki packs has an entry in the "
            "loaded encoding schema. Exits 0 when fully covered; exits 1 with a "
            "newline-separated list of missing card ids otherwise."
        ),
    )
    parser.add_argument(
        "--schema-path",
        type=Path,
        required=True,
        help="path to a state-encoder.json schema file",
    )
    parser.add_argument(
        "--packs-dir",
        type=Path,
        required=True,
        help="path to the keyteki packs directory",
    )
    return parser


def run(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    uncovered = find_uncovered_cards(schema_path=args.schema_path, packs_dir=args.packs_dir)
    if not uncovered:
        sys.stdout.write(
            f"coverage-check: OK — every card in {args.packs_dir} is in {args.schema_path}\n"
        )
        return 0
    sys.stdout.write(
        f"coverage-check: FAIL — {len(uncovered)} card id(s) missing from {args.schema_path}:\n"
    )
    for card_id in uncovered:
        sys.stdout.write(f"  {card_id}\n")
    return 1


if __name__ == "__main__":
    sys.exit(run())
