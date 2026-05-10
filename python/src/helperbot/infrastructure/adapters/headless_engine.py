from __future__ import annotations

import contextlib
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from helperbot.application.ports.game_engine import (
    GameHandle,
    StateView,
    Terminal,
)
from helperbot.domain.action import action_from_wire
from helperbot.domain.episode import Episode, EpisodeStep
from helperbot.domain.errors import GameAbortedError
from helperbot.domain.outcome import Outcome
from helperbot.domain.state import GameState

from ._protocol import BadFrameError, emit_frame, parse_frame
from ._subprocess import LineBufferedSubprocess

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import TracebackType

    from helperbot.application.ports.replay_store import IReplayStore

_FRAME_TIMEOUT_SECONDS = 30.0
_MAX_DESYNC_FRAMES = 100
_DEFAULT_RECYCLE_AFTER_GAMES = 200

logger = logging.getLogger(__name__)


@dataclass
class _GameRecord:
    steps: list[EpisodeStep] = field(default_factory=list)
    last_state: GameState | None = None
    terminal: Terminal | None = None

    def initialize(self, state: Mapping[str, Any]) -> None:
        self.last_state = GameState(engine_view=dict(state))

    def record_action(
        self,
        action: Mapping[str, Any],
        next_state: Mapping[str, Any],
        terminal: Terminal | None,
    ) -> None:
        if self.last_state is None:
            return
        self.steps.append(EpisodeStep(state=self.last_state, action=action_from_wire(action)))
        self.last_state = GameState(engine_view=dict(next_state))
        if terminal is not None:
            self.terminal = terminal

    def build_episode(self) -> Episode:
        steps = list(self.steps)
        if self.last_state is not None:
            steps.append(EpisodeStep(state=self.last_state, action=None))
        return Episode(steps=tuple(steps), outcome=_outcome_from_terminal(self.terminal))


def _outcome_from_terminal(terminal: Terminal | None) -> Outcome:
    if terminal is None or terminal.winner is None:
        return Outcome.DISCONNECTED
    if terminal.reason and "internal" in terminal.reason.lower():
        return Outcome.INTERNAL_ERROR
    return Outcome.WINNER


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
        replay_store: IReplayStore | None = None,
        snapshot_mode: str = "blob",
    ) -> None:
        if recycle_after_games < 1:
            raise ValueError("recycle_after_games must be >= 1")
        if snapshot_mode not in {"replay", "blob", "handle"}:
            raise ValueError(
                f"snapshot_mode must be 'replay', 'blob', or 'handle', got {snapshot_mode!r}",
            )
        self._argv = [node_executable_path, bridge_script_path]
        self._cwd = cwd
        self._env = env
        self._frame_timeout_seconds = frame_timeout_seconds
        self._recycle_after_games = recycle_after_games
        self._on_recycle = on_recycle
        self._replay_store = replay_store
        self._snapshot_mode = snapshot_mode
        self._proc: LineBufferedSubprocess | None = None
        self._closed = False
        self._games_on_current_proc = 0
        self._recycle_count = 0
        self._records: dict[str, _GameRecord] = {}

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
        view = _state_view_from_event(response, terminal=None)
        if self._replay_store is not None:
            record = _GameRecord()
            record.initialize(view.state)
            self._records[handle] = record
        return view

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
        view = _state_view_from_event(response, terminal=terminal)
        record = self._records.get(handle)
        if record is not None:
            record.record_action(action=action, next_state=view.state, terminal=terminal)
        return view

    def snapshot(self, handle: GameHandle) -> bytes:
        proc = self._require_proc()
        frame: dict[str, Any] = {"command": "snapshot", "game_id": handle}
        frame["mode"] = self._snapshot_mode
        proc.write_line(emit_frame(frame).rstrip("\n"))
        response = self._await_event(proc, expected={"snapshot_taken"}, game_id=handle)
        blob = response.get("blob")
        if not isinstance(blob, dict):
            raise GameAbortedError("malformed-event", "snapshot_taken missing 'blob' object")
        return json.dumps(blob, separators=(",", ":"), sort_keys=True).encode("utf-8")

    def scrub_snapshot(self, blob: bytes, determinization: dict[str, Any]) -> bytes:
        if self._closed:
            raise RuntimeError("HeadlessEngineAdapter is closed")
        proc = self._require_proc()
        try:
            decoded = json.loads(blob.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"snapshot blob is not valid JSON UTF-8: {exc}") from exc
        if not isinstance(decoded, dict):
            raise ValueError("snapshot blob must decode to a JSON object")
        if not isinstance(determinization, dict) or not isinstance(
            determinization.get("players"), list
        ):
            raise ValueError("determinization must be a dict with a 'players' list")

        request_id = f"scrub-{uuid.uuid4().hex[:8]}"
        frame = {
            "command": "scrub_snapshot",
            "game_id": request_id,
            "blob": decoded,
            "determinization": determinization,
        }
        proc.write_line(emit_frame(frame).rstrip("\n"))
        response = self._await_event(
            proc,
            expected={"snapshot_scrubbed"},
            game_id=request_id,
        )
        scrubbed = response.get("blob")
        if not isinstance(scrubbed, dict):
            raise GameAbortedError("malformed-event", "snapshot_scrubbed missing 'blob' object")
        return json.dumps(scrubbed, separators=(",", ":"), sort_keys=True).encode("utf-8")

    def restore(
        self,
        blob: bytes,
        *,
        new_handle: GameHandle | None = None,
    ) -> StateView:
        if self._closed:
            raise RuntimeError("HeadlessEngineAdapter is closed")
        proc = self._require_proc()

        try:
            decoded = json.loads(blob.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"snapshot blob is not valid JSON UTF-8: {exc}") from exc
        if not isinstance(decoded, dict):
            raise ValueError("snapshot blob must decode to a JSON object")
        target_handle = new_handle if new_handle is not None else f"restore-{uuid.uuid4().hex[:8]}"
        frame = {
            "command": "restore",
            "game_id": target_handle,
            "blob": decoded,
        }
        proc.write_line(emit_frame(frame).rstrip("\n"))
        response = self._await_event(
            proc,
            expected={"game_restored"},
            game_id=target_handle,
        )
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
            self._records.pop(handle, None)
            return
        frame = {"command": "close_game", "game_id": handle}
        if self._proc.is_alive():
            with contextlib.suppress(RuntimeError, BrokenPipeError):
                self._proc.write_line(emit_frame(frame).rstrip("\n"))
        self._persist_replay(handle)
        self._games_on_current_proc += 1
        if self._games_on_current_proc >= self._recycle_after_games:
            self._recycle()

    def discard_search_handle(self, handle: GameHandle) -> None:
        if self._closed or self._proc is None:
            return
        frame = {"command": "close_game", "game_id": handle}
        if self._proc.is_alive():
            with contextlib.suppress(RuntimeError, BrokenPipeError):
                self._proc.write_line(emit_frame(frame).rstrip("\n"))

    def release_snapshot(self, blob: bytes) -> None:
        if self._closed or self._proc is None:
            return
        if not blob:
            return
        try:
            decoded = json.loads(blob.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(decoded, dict) or decoded.get("mode") != "ref":
            return
        handle_id = decoded.get("handle_id")
        if not isinstance(handle_id, str):
            return
        frame = {"command": "release_snapshot", "handle_id": handle_id}
        if self._proc.is_alive():
            with contextlib.suppress(RuntimeError, BrokenPipeError):
                self._proc.write_line(emit_frame(frame).rstrip("\n"))

    def _persist_replay(self, handle: GameHandle) -> None:
        record = self._records.pop(handle, None)
        if record is None or self._replay_store is None:
            return
        try:
            episode = record.build_episode()
            self._replay_store.write(episode)
        except Exception:
            logger.warning("failed to persist replay for game_id=%s", handle, exc_info=True)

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
