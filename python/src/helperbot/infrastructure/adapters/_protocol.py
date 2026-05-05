from __future__ import annotations

import json
from typing import Any, Final

PROTOCOL_VERSION: Final[int] = 1
MAX_FRAME_BYTES: Final[int] = 10 * 1024 * 1024
_TRUNCATE_AT: Final[int] = 200


class BadFrameError(Exception):
    def __init__(self, reason: str, line: str) -> None:
        truncated = _truncate(line)
        super().__init__(f"{reason}: {truncated}")
        self.reason = reason
        self.line = truncated


def _truncate(value: str) -> str:
    if len(value) <= _TRUNCATE_AT:
        return value
    return f"{value[:_TRUNCATE_AT]}…"


def parse_frame(line: str) -> dict[str, Any]:
    if not isinstance(line, str):
        raise BadFrameError("frame is not a string", str(line))
    if len(line.encode("utf-8")) > MAX_FRAME_BYTES:
        raise BadFrameError("frame exceeds maximum size", line)
    try:
        parsed = json.loads(line)
    except json.JSONDecodeError as exc:
        raise BadFrameError(f"invalid JSON ({exc.msg})", line) from exc
    if not isinstance(parsed, dict):
        raise BadFrameError("frame is not a JSON object", line)
    if "protocol_version" not in parsed:
        raise BadFrameError("frame missing protocol_version", line)
    if parsed["protocol_version"] != PROTOCOL_VERSION:
        got = parsed["protocol_version"]
        raise BadFrameError(
            f"protocol_version mismatch (expected {PROTOCOL_VERSION}, got {got})",
            line,
        )
    return parsed


def emit_frame(obj: dict[str, Any]) -> str:
    if not isinstance(obj, dict):
        raise BadFrameError("frame is not a JSON object", repr(obj))
    enriched: dict[str, Any] = {"protocol_version": PROTOCOL_VERSION, **obj}
    if enriched["protocol_version"] != PROTOCOL_VERSION:
        got = enriched["protocol_version"]
        raise BadFrameError(
            f"protocol_version mismatch (expected {PROTOCOL_VERSION}, got {got})",
            json.dumps(obj, default=str),
        )
    line = json.dumps(enriched, separators=(",", ":"), ensure_ascii=False)
    if len(line.encode("utf-8")) > MAX_FRAME_BYTES:
        raise BadFrameError("emitted frame exceeds maximum size", line)
    return f"{line}\n"
