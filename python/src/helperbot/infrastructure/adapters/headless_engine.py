from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

from helperbot.application.ports.game_engine import (
    GameHandle,
    StateView,
    Terminal,
)
from helperbot.domain.errors import GameAbortedError

from ._protocol import BadFrameError, emit_frame, parse_frame
from ._subprocess import LineBufferedSubprocess

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import TracebackType

_FRAME_TIMEOUT_SECONDS = 30.0
_MAX_DESYNC_FRAMES = 100
_DEFAULT_RECYCLE_AFTER_GAMES = 200


class HeadlessEngineAdapter:
    def __init__(
        self,
        *,
        node_executable_path: str,
        bridge_script_path: str,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        frame_timeout_seconds: float = _FRAME_TIMEOUT_SECONDS,
        recycle_after_games: int = _DEFAULT_RECYCLE_AFTER_GAMES,
        on_recycle: Callable[[int], None] | None = None,
    ) -> None:
        if recycle_after_games < 1:
            raise ValueError("recycle_after_games must be >= 1")
        self._argv = [node_executable_path, bridge_script_path]
        self._cwd = cwd
        self._env = env
        self._frame_timeout_seconds = frame_timeout_seconds
        self._recycle_after_games = recycle_after_games
        self._on_recycle = on_recycle
        self._proc: LineBufferedSubprocess | None = None
        self._closed = False
        self._games_on_current_proc = 0
        self._recycle_count = 0

    @property
    def recycle_count(self) -> int:
        return self._recycle_count

    @property
    def games_on_current_subprocess(self) -> int:
        return self._games_on_current_proc

    def __enter__(self) -> HeadlessEngineAdapter:
        self._spawn()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.shutdown()

    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView:
        if not isinstance(seed, int):
            raise TypeError("seed must be an int")
        if self._closed:
            raise RuntimeError("HeadlessEngineAdapter is closed")
        if self._proc is not None and not self._proc.is_alive():
            self._recycle()
        proc = self._require_proc()
        handle = game_id if game_id is not None else f"game-{seed}"
        frame = {
            "command": "start_game",
            "game_id": handle,
            "deck_a": list(deck_a),
            "deck_b": list(deck_b),
            "seed": seed,
        }
        proc.write_line(emit_frame(frame).rstrip("\n"))
        response = self._await_event(proc, expected={"game_started"}, game_id=handle)
        return _state_view_from_event(response, terminal=None)

    def observe(self, handle: GameHandle) -> StateView:
        raise NotImplementedError("observe is not yet supported by the headless bridge")

    def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView:
        proc = self._require_proc()
        frame = {
            "command": "apply_action",
            "game_id": handle,
            "action": dict(action),
        }
        proc.write_line(emit_frame(frame).rstrip("\n"))
        response = self._await_event(proc, expected={"state"}, game_id=handle)
        terminal_payload = response.get("terminal")
        terminal = (
            Terminal(
                winner=terminal_payload.get("winner"),
                reason=terminal_payload.get("reason"),
            )
            if isinstance(terminal_payload, dict)
            else None
        )
        return _state_view_from_event(response, terminal=terminal)

    def close(self, handle: GameHandle) -> None:
        if self._closed or self._proc is None:
            return
        frame = {"command": "close_game", "game_id": handle}
        if self._proc.is_alive():
            with contextlib.suppress(RuntimeError, BrokenPipeError):
                self._proc.write_line(emit_frame(frame).rstrip("\n"))
        self._games_on_current_proc += 1
        if self._games_on_current_proc >= self._recycle_after_games:
            self._recycle()

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._proc is None:
            return
        try:
            self._proc.close(timeout=3.0)
        finally:
            self._proc = None

    def _spawn(self) -> None:
        if self._proc is not None:
            return
        self._proc = LineBufferedSubprocess(self._argv, cwd=self._cwd, env=self._env)
        self._games_on_current_proc = 0

    def _recycle(self) -> None:
        if self._proc is not None:
            try:
                self._proc.close(timeout=3.0)
            finally:
                self._proc = None
        self._spawn()
        self._recycle_count += 1
        if self._on_recycle is not None:
            self._on_recycle(self._recycle_count)

    def _require_proc(self) -> LineBufferedSubprocess:
        if self._closed:
            raise RuntimeError("HeadlessEngineAdapter is closed")
        if self._proc is None:
            self._spawn()
        assert self._proc is not None
        if not self._proc.is_alive():
            stderr_tail = self._proc.stderr_snapshot()[-1024:]
            raise GameAbortedError(
                "subprocess-died",
                f"node bridge exited (rc={self._proc.returncode()}); stderr tail: {stderr_tail}",
            )
        return self._proc

    def _await_event(
        self,
        proc: LineBufferedSubprocess,
        *,
        expected: set[str],
        game_id: str,
    ) -> dict[str, Any]:
        deadline_lines: int = 0
        while True:
            line = proc.read_line(timeout=self._frame_timeout_seconds)
            if line is None:
                stderr_tail = proc.stderr_snapshot()[-1024:]
                raise GameAbortedError(
                    "frame-timeout",
                    f"no frame within {self._frame_timeout_seconds}s; stderr tail: {stderr_tail}",
                )
            try:
                frame = parse_frame(line)
            except BadFrameError as exc:
                raise GameAbortedError("bad-frame", str(exc)) from exc

            event = frame.get("event")
            if event == "error":
                raise GameAbortedError(
                    str(frame.get("code", "unknown-error")),
                    str(frame.get("message", "")),
                )
            if event in expected:
                if frame.get("game_id") not in (game_id, None):
                    deadline_lines += 1
                    if deadline_lines > _MAX_DESYNC_FRAMES:
                        raise GameAbortedError(
                            "stream-desync",
                            f"received {deadline_lines} frames for unexpected game_id "
                            f"while waiting for {game_id}",
                        )
                    continue
                return frame
            deadline_lines += 1
            if deadline_lines > _MAX_DESYNC_FRAMES:
                raise GameAbortedError(
                    "stream-desync",
                    f"received {deadline_lines} non-matching frames while waiting for {expected}",
                )


def _state_view_from_event(frame: dict[str, Any], *, terminal: Terminal | None) -> StateView:
    state_payload = frame.get("state")
    if not isinstance(state_payload, dict):
        raise GameAbortedError("malformed-event", "event missing 'state' object")
    legal_actions = frame.get("legal_actions", [])
    if not isinstance(legal_actions, list):
        raise GameAbortedError("malformed-event", "event missing 'legal_actions' array")
    handle = frame.get("game_id")
    if not isinstance(handle, str):
        raise GameAbortedError("malformed-event", "event missing 'game_id'")
    return StateView(
        game_id=handle,
        state=state_payload,
        legal_actions=tuple(legal_actions),
        terminal=terminal,
    )
