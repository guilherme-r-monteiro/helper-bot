from __future__ import annotations

import contextlib
import subprocess
import threading
from queue import Empty, Queue
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence


class LineBufferedSubprocess:
    def __init__(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        self._proc: subprocess.Popen[str] = subprocess.Popen(
            list(argv),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=cwd,
            env=env,
        )
        self._stdout_lines: Queue[str | None] = Queue()
        self._stderr_buffer: list[str] = []
        self._stderr_lock = threading.Lock()
        self._closed = False

        if self._proc.stdout is None or self._proc.stderr is None or self._proc.stdin is None:
            raise RuntimeError("subprocess pipes not initialised")

        self._stdout_thread = threading.Thread(
            target=self._pump_stdout, args=(self._proc.stdout,), daemon=True
        )
        self._stderr_thread = threading.Thread(
            target=self._pump_stderr, args=(self._proc.stderr,), daemon=True
        )
        self._stdout_thread.start()
        self._stderr_thread.start()

    def write_line(self, line: str) -> None:
        if self._closed or self._proc.stdin is None:
            raise RuntimeError("subprocess stdin is closed")
        if not line.endswith("\n"):
            line = f"{line}\n"
        self._proc.stdin.write(line)
        self._proc.stdin.flush()

    def read_line(self, timeout: float | None) -> str | None:
        try:
            value = self._stdout_lines.get(timeout=timeout)
        except Empty:
            return None
        return value

    def iter_stderr(self) -> Iterator[str]:
        with self._stderr_lock:
            yield from self._stderr_buffer

    def stderr_snapshot(self) -> str:
        with self._stderr_lock:
            return "".join(self._stderr_buffer)

    def is_alive(self) -> bool:
        return self._proc.poll() is None

    def returncode(self) -> int | None:
        return self._proc.returncode

    def close(self, *, timeout: float = 3.0) -> int:
        if self._closed:
            return self._proc.returncode if self._proc.returncode is not None else 0
        self._closed = True
        if self._proc.stdin is not None:
            with contextlib.suppress(OSError):
                self._proc.stdin.close()
        try:
            return self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            return self._proc.wait(timeout=timeout)

    def _pump_stdout(self, stream: IO[str]) -> None:
        try:
            for raw in stream:
                self._stdout_lines.put(raw.rstrip("\n"))
        finally:
            self._stdout_lines.put(None)

    def _pump_stderr(self, stream: IO[str]) -> None:
        for raw in stream:
            with self._stderr_lock:
                self._stderr_buffer.append(raw)
