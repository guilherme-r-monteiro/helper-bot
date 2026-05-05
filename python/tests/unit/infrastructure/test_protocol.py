from __future__ import annotations

import json

import pytest

from helperbot.infrastructure.adapters._protocol import (
    MAX_FRAME_BYTES,
    PROTOCOL_VERSION,
    BadFrameError,
    emit_frame,
    parse_frame,
)


def test_protocol_version_is_one() -> None:
    assert PROTOCOL_VERSION == 1


def test_max_frame_bytes_is_ten_megabytes() -> None:
    assert MAX_FRAME_BYTES == 10 * 1024 * 1024


def test_emit_frame_produces_newline_terminated_json_line_with_version_stamped() -> None:
    out = emit_frame({"command": "start_game", "game_id": "g1", "seed": 7})
    assert out.endswith("\n")
    parsed = json.loads(out)
    assert parsed["protocol_version"] == PROTOCOL_VERSION
    assert parsed["command"] == "start_game"
    assert parsed["game_id"] == "g1"
    assert parsed["seed"] == 7


def test_emit_frame_rejects_non_dict_payloads() -> None:
    with pytest.raises(BadFrameError):
        emit_frame(None)  # type: ignore[arg-type]
    with pytest.raises(BadFrameError):
        emit_frame([1, 2])  # type: ignore[arg-type]
    with pytest.raises(BadFrameError):
        emit_frame(42)  # type: ignore[arg-type]


def test_emit_frame_rejects_explicit_version_mismatch() -> None:
    with pytest.raises(BadFrameError):
        emit_frame({"protocol_version": 999, "command": "x"})


def test_emit_frame_rejects_oversized_frames() -> None:
    huge = "a" * (MAX_FRAME_BYTES + 1)
    with pytest.raises(BadFrameError):
        emit_frame({"blob": huge})


def test_parse_frame_round_trips_a_well_formed_frame() -> None:
    obj = {"command": "apply_action", "game_id": "g2", "action": {"kind": "pass"}}
    round_tripped = parse_frame(emit_frame(obj))
    assert round_tripped == {**obj, "protocol_version": PROTOCOL_VERSION}


def test_parse_frame_rejects_non_json_input() -> None:
    with pytest.raises(BadFrameError):
        parse_frame("not json {")


def test_parse_frame_rejects_missing_protocol_version() -> None:
    with pytest.raises(BadFrameError):
        parse_frame(json.dumps({"command": "x"}))


def test_parse_frame_rejects_mismatched_protocol_version() -> None:
    with pytest.raises(BadFrameError):
        parse_frame(json.dumps({"protocol_version": 999, "command": "x"}))


def test_parse_frame_rejects_non_object_json() -> None:
    with pytest.raises(BadFrameError):
        parse_frame(json.dumps([1, 2, 3]))
    with pytest.raises(BadFrameError):
        parse_frame(json.dumps(42))
    with pytest.raises(BadFrameError):
        parse_frame(json.dumps(None))


def test_parse_frame_rejects_non_string_input() -> None:
    with pytest.raises(BadFrameError):
        parse_frame(42)  # type: ignore[arg-type]
    with pytest.raises(BadFrameError):
        parse_frame(None)  # type: ignore[arg-type]


def test_parse_frame_truncates_offending_line_to_200_chars_in_error() -> None:
    huge = "x" * 500
    with pytest.raises(BadFrameError) as exc_info:
        parse_frame(huge)
    assert len(exc_info.value.line) <= 201
    assert len(str(exc_info.value)) < len(huge)


_FIXED_LINES: list[tuple[str, dict[str, object]]] = [
    (
        "start_game",
        {
            "command": "start_game",
            "game_id": "g-1",
            "deck_a": ["card-a-1", "card-a-2"],
            "deck_b": ["card-b-1"],
            "seed": 42,
        },
    ),
    (
        "apply_action",
        {
            "command": "apply_action",
            "game_id": "g-1",
            "action": {"kind": "cardClicked", "payload": {"uuid": "abc"}},
        },
    ),
    ("close_game", {"command": "close_game", "game_id": "g-1"}),
    ("game_started", {"event": "game_started", "game_id": "g-1"}),
    (
        "state",
        {
            "event": "state",
            "game_id": "g-1",
            "state": {"phase": "main", "turn": 3},
            "legal_actions": [{"kind": "pass"}],
        },
    ),
    ("error", {"event": "error", "code": "illegal_action", "message": "no such card"}),
]


@pytest.mark.parametrize(("name", "shape"), _FIXED_LINES, ids=[c[0] for c in _FIXED_LINES])
def test_round_trip_for_every_declared_message_shape(name: str, shape: dict[str, object]) -> None:
    assert name
    round_tripped = parse_frame(emit_frame(shape))
    assert round_tripped == {**shape, "protocol_version": PROTOCOL_VERSION}
