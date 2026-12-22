"""Process supervision: spawn engine subprocesses, capture output, stats.

Design rules:
- One :class:`SupervisedProcess` per spawned process; engines compose them in
  a :class:`CompositeHandle`.
- ffmpeg runs with ``-progress pipe:1 -nostats`` so progress is parsed from
  clean key/value lines on stdout (frame/fps/bitrate), while stderr carries
  only warnings/errors (kept as a tail for hints).
- Stop is graceful: SIGINT first (ffmpeg finalizes muxers), then SIGKILL
  after a grace period. On Windows, terminate() directly.
- Restart policy: none. A dead process surfaces in status()/hints; the CLI
  reports and stops the rest. (Auto-restart is deliberately out of scope.)
"""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import threading
import time
from typing import Any

log = logging.getLogger("camstream.supervise")

SIGINT_GRACE_S = 3.0


def _parse_bitrate(text: str) -> float | None:
    """Parse ffmpeg bitrate strings like ``3145.6kbits/s`` -> kbps float."""
    text = text.strip()
    try:
        if text.endswith("kbits/s"):
            return float(text[: -len("kbits/s")])
        if text.endswith("bits/s"):
            return float(text[: -len("bits/s")]) / 1000.0
        if text.endswith("Mbits/s"):
            return float(text[: -len("Mbits/s")]) * 1000.0
    except ValueError:
        return None
    return None


def parse_progress_line(line: str) -> dict[str, Any]:
    """Parse one ``-progress pipe:1`` key=value line into stats updates."""
    stats: dict[str, Any] = {}
    key, sep, value = line.strip().partition("=")
    if not sep:
        return stats
    key, value = key.strip(), value.strip()
    try:
        if key == "frame":
            stats["frame"] = int(value)
        elif key == "fps":
            stats["fps"] = float(value)
        elif key == "bitrate":
            stats["bitrate_kbps"] = _parse_bitrate(value)
        elif key == "total_size":
            stats["total_size"] = int(value)
        elif key == "drop_frames":
            stats["drop_frames"] = int(value)
        elif key == "progress":
            stats["progress"] = value
    except ValueError:
        pass
    return stats


class SupervisedProcess:
    """One supervised subprocess implementing the Handle shape."""

    def __init__(
        self,
        name: str,
        argv: list[str],
        on_stderr_line: Any = None,
    ):
        self.name = name
        self.argv = list(argv)
        self._on_stderr_line = on_stderr_line
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._stats: dict[str, Any] = {}
        self._exit_code: int | None = None
        self._stderr_tail: list[str] = []
        self._stop_requested = False

    # -- lifecycle -----------------------------------------------------------

    def start(self) -> None:
        self._proc = subprocess.Popen(
            self.argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        threading.Thread(target=self._pump_stdout, daemon=True).start()
        threading.Thread(target=self._pump_stderr, daemon=True).start()

    def stop(self) -> None:
        if self._proc is None or self._stop_requested:
            return
        if self._proc.poll() is not None:
            return  # already exited on its own: keep failed/exited verdict
        self._stop_requested = True
        try:
            if os.name == "nt":
                self._proc.terminate()
            else:
                self._proc.send_signal(signal.SIGINT)
        except ProcessLookupError:
            return
        try:
            self._proc.wait(timeout=SIGINT_GRACE_S)
        except subprocess.TimeoutExpired:
            log.warning("%s: did not exit in %ss; killing", self.name, SIGINT_GRACE_S)
            self._proc.kill()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass

    def wait(self, timeout: float | None = None) -> int | None:
        if self._proc is None:
            return None
        try:
            return self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    # -- pumps ---------------------------------------------------------------

    def _pump_stdout(self) -> None:
        assert self._proc and self._proc.stdout
        for line in self._proc.stdout:
            with self._lock:
                self._stats.update(parse_progress_line(line))

    def _pump_stderr(self) -> None:
        assert self._proc and self._proc.stderr
        for line in self._proc.stderr:
            text = line.rstrip()
            if not text:
                continue
            with self._lock:
                self._stderr_tail.append(text)
                self._stderr_tail = self._stderr_tail[-5:]
            if self._on_stderr_line:
                self._on_stderr_line(self.name, text)
            else:
                log.debug("%s: %s", self.name, text)
        self._exit_code = self._proc.wait()

    # -- introspection ---------------------------------------------------------

    def status(self) -> dict[str, Any]:
        with self._lock:
            stats = dict(self._stats)
            tail = list(self._stderr_tail)
            exit_code = self._exit_code
        running = self._proc is not None and self._proc.poll() is None
        if running:
            state = "stopping" if self._stop_requested else "running"
        elif exit_code is None:
            state = "starting"
        elif self._stop_requested:
            # signal-initiated exit: ffmpeg may report 255 on graceful quit
            state = "exited"
        else:
            state = "exited" if exit_code == 0 else "failed"
        return {
            "name": self.name,
            "state": state,
            "exit_code": exit_code,
            "stats": stats,
            "stderr_tail": tail,
            "argv": self.argv,
        }

    @property
    def last_stderr(self) -> str:
        with self._lock:
            return "\n".join(self._stderr_tail)


class CompositeHandle:
    """A group of supervised processes started/stopped together."""

    def __init__(self, processes: list[SupervisedProcess]):
        self.processes = processes

    def start(self) -> None:
        for proc in self.processes:
            proc.start()

    def stop(self) -> None:
        for proc in self.processes:
            proc.stop()

    def wait(self, timeout: float | None = None) -> int | None:
        for proc in self.processes:
            code = proc.wait(timeout=timeout)
            if code not in (None, 0):
                return code
        return 0

    def status(self) -> dict[str, Any]:
        statuses = [proc.status() for proc in self.processes]
        states = {entry["state"] for entry in statuses}
        if "failed" in states:
            overall = "failed"
        elif all(state in ("exited", "failed") for state in states) and statuses:
            overall = "exited"
        elif "running" in states:
            overall = "running"
        elif "stopping" in states:
            overall = "stopping"
        else:
            overall = "starting"
        return {"state": overall, "processes": statuses}
